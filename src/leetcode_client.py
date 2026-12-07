"""LeetCode GraphQL and REST API client for fetching user submissions."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable


class LeetCodeError(Exception):
    """Base error raised by the LeetCode client."""


class LeetCodeAuthError(LeetCodeError):
    """Raised when session cookies are missing, invalid, or expired."""


class LeetCodeBlockedError(LeetCodeError):
    """Raised when Cloudflare or anti-bot protections block API requests."""


@dataclass(frozen=True)
class SubmissionSummary:
    """Lightweight submission entry returned by paginated submission listings."""

    id: int
    status_display: str
    lang: str
    runtime: str
    memory: str
    timestamp: int
    url: str
    is_pending: str = ""
    title: str = ""
    title_slug: str = ""

    @property
    def is_accepted(self) -> bool:
        return self.status_display.strip().lower() == "accepted"


@dataclass(frozen=True)
class SubmissionDetail:
    """Detailed submission payload including source code and problem metadata."""

    id: int
    code: str
    timestamp: int
    runtime: str
    memory: str
    runtime_percentile: float | None
    memory_percentile: float | None
    lang_slug: str
    lang_name: str
    question_id: str
    frontend_id: str
    title: str
    title_slug: str
    difficulty: str
    content_html: str
    topic_tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SubmissionPage:
    """One page of submissions plus pagination cursors."""

    submissions: list[SubmissionSummary]
    has_next: bool
    last_key: str | None


TransportFn = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, str]]


def _default_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: float,
) -> tuple[int, str]:
    request = urllib.request.Request(url=url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            text = response.read().decode("utf-8", errors="replace")
            return status, text
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return exc.code, text
    except urllib.error.URLError as exc:
        raise LeetCodeError(f"Network error contacting {url}: {exc.reason}") from exc


_USER_STATUS_QUERY = """
query globalData {
  userStatus {
    username
    isSignedIn
  }
}
""".strip()

_SUBMISSION_LIST_QUERY = """
query Submissions($offset: Int!, $limit: Int!, $lastKey: String, $questionSlug: String!) {
  submissionList(
    offset: $offset
    limit: $limit
    lastKey: $lastKey
    questionSlug: $questionSlug
  ) {
    lastKey
    hasNext
    submissions {
      id
      statusDisplay
      lang
      runtime
      timestamp
      url
      isPending
      memory
    }
  }
}
""".strip()

_SUBMISSION_DETAILS_QUERY = """
query submissionDetails($submissionId: Int!) {
  submissionDetails(submissionId: $submissionId) {
    code
    timestamp
    runtime
    memory
    runtimePercentile
    memoryPercentile
    statusCode
    lang {
      name
      verboseName
    }
    question {
      questionId
      questionFrontendId
      title
      titleSlug
      content
      difficulty
      topicTags {
        name
        slug
      }
    }
  }
}
""".strip()


def _looks_like_cloudflare_html(status: int, body: str) -> bool:
    if status == 403:
        return True
    snippet = body.lstrip()[:512].lower()
    if snippet.startswith("<!doctype html") or snippet.startswith("<html"):
        markers = ("just a moment", "cloudflare", "cf-browser-verification", "attention required")
        return any(marker in body.lower() for marker in markers) or True
    return False


class LeetCodeClient:
    """Client for querying authenticated LeetCode submission history and source code."""

    def __init__(
        self,
        *,
        base_url: str = "https://leetcode.com",
        leetcode_session: str,
        csrf_token: str = "",
        timeout: float = 30.0,
        request_delay_seconds: float = 0.5,
        max_retries: int = 3,
        transport: TransportFn | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if not leetcode_session:
            raise LeetCodeAuthError(
                "LEETCODE_SESSION is missing. Add your LeetCode session cookie to "
                "GitHub Secrets (LEETCODE_SESSION) or a local .env file."
            )
        self.base_url = base_url.rstrip("/")
        self.leetcode_session = leetcode_session
        self.csrf_token = csrf_token
        self.timeout = timeout
        self.request_delay_seconds = max(0.0, request_delay_seconds)
        self.max_retries = max(1, max_retries)
        self._transport = transport or _default_transport
        self._sleep = sleep_fn
        self._request_count = 0

    def _build_headers(self, *, referer: str | None = None) -> dict[str, str]:
        cookie_parts = [f"LEETCODE_SESSION={self.leetcode_session}"]
        if self.csrf_token:
            cookie_parts.append(f"csrftoken={self.csrf_token}")

        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": self.base_url,
            "Referer": referer or f"{self.base_url}/submissions/",
            "Cookie": "; ".join(cookie_parts),
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        }
        if self.csrf_token:
            headers["x-csrftoken"] = self.csrf_token
        return headers

    def _request_json(
        self,
        method: str,
        url: str,
        payload: dict[str, Any] | None = None,
        *,
        referer: str | None = None,
    ) -> dict[str, Any]:
        if self._request_count > 0 and self.request_delay_seconds > 0:
            self._sleep(self.request_delay_seconds)
        self._request_count += 1

        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = self._build_headers(referer=referer)

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            status, text = self._transport(method, url, headers, body, self.timeout)

            if status == 401:
                raise LeetCodeAuthError(
                    "LeetCode rejected the session (HTTP 401). Refresh LEETCODE_SESSION "
                    "and LEETCODE_CSRF_TOKEN from an active browser login."
                )

            if _looks_like_cloudflare_html(status, text):
                raise LeetCodeBlockedError(
                    f"LeetCode returned HTTP {status} / HTML challenge at {url}. "
                    "This usually means Cloudflare blocked the runner IP or cookies expired. "
                    "Refresh LEETCODE_SESSION/LEETCODE_CSRF_TOKEN or run locally via `python sync.py`."
                )

            if status in {429, 500, 502, 503, 504}:
                last_error = LeetCodeError(f"HTTP {status} from {url}: {text[:200]}")
                if attempt + 1 < self.max_retries:
                    self._sleep(max(1.0, (attempt + 1) * 1.5))
                    continue
                raise last_error

            if status >= 400:
                raise LeetCodeError(f"HTTP {status} from {url}: {text[:300]}")

            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise LeetCodeError(
                    f"Expected JSON from {url} (status {status}), got: {text[:200]}"
                ) from exc

            if not isinstance(parsed, dict):
                raise LeetCodeError(f"Unexpected JSON payload type from {url}: {type(parsed).__name__}")
            return parsed

        raise last_error or LeetCodeError(f"Failed requesting {url}")

    def _graphql(self, operation_name: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/graphql"
        payload = {
            "operationName": operation_name,
            "variables": variables,
            "query": query,
        }
        response = self._request_json("POST", url, payload)
        if response.get("errors"):
            messages = "; ".join(str(err.get("message", err)) for err in response["errors"])
            raise LeetCodeError(f"GraphQL errors in {operation_name}: {messages}")
        data = response.get("data")
        if not isinstance(data, dict):
            raise LeetCodeError(f"Missing 'data' object in GraphQL response for {operation_name}.")
        return data

    def verify_session(self) -> str:
        """Verify that LEETCODE_SESSION is signed in and return the active username."""
        data = self._graphql("globalData", _USER_STATUS_QUERY, {})
        user_status = data.get("userStatus") or {}
        if not user_status.get("isSignedIn"):
            raise LeetCodeAuthError(
                "LeetCode session is not signed in. Please refresh LEETCODE_SESSION and "
                "LEETCODE_CSRF_TOKEN from your browser cookies."
            )
        return str(user_status.get("username") or "")

    def fetch_submission_page(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
        last_key: str | None = None,
    ) -> SubmissionPage:
        """Fetch one page of authenticated submissions via GraphQL with REST fallback."""
        try:
            data = self._graphql(
                "Submissions",
                _SUBMISSION_LIST_QUERY,
                {
                    "offset": offset,
                    "limit": limit,
                    "lastKey": last_key,
                    "questionSlug": "",
                },
            )
            listing = data.get("submissionList")
            if isinstance(listing, dict) and isinstance(listing.get("submissions"), list):
                items = [
                    SubmissionSummary(
                        id=int(item["id"]),
                        status_display=str(item.get("statusDisplay") or ""),
                        lang=str(item.get("lang") or ""),
                        runtime=str(item.get("runtime") or ""),
                        memory=str(item.get("memory") or ""),
                        timestamp=int(item.get("timestamp") or 0),
                        url=str(item.get("url") or ""),
                        is_pending=str(item.get("isPending") or ""),
                    )
                    for item in listing["submissions"]
                ]
                return SubmissionPage(
                    submissions=items,
                    has_next=bool(listing.get("hasNext")),
                    last_key=listing.get("lastKey"),
                )
        except LeetCodeError as exc:
            if isinstance(exc, (LeetCodeAuthError, LeetCodeBlockedError)):
                raise

        return self._fetch_submission_page_rest(offset=offset, limit=limit, last_key=last_key)

    def _fetch_submission_page_rest(
        self,
        *,
        offset: int,
        limit: int,
        last_key: str | None = None,
    ) -> SubmissionPage:
        url = f"{self.base_url}/api/submissions/?offset={offset}&limit={limit}"
        if last_key:
            url += f"&lastkey={last_key}"

        payload = self._request_json("GET", url)
        raw_items = payload.get("submissions_dump")
        if not isinstance(raw_items, list):
            raise LeetCodeError(
                "Both GraphQL submissionList and /api/submissions/ failed to return submissions. "
                "Your LEETCODE_SESSION cookie may be expired."
            )

        items = [
            SubmissionSummary(
                id=int(item["id"]),
                status_display=str(item.get("status_display") or ""),
                lang=str(item.get("lang") or ""),
                runtime=str(item.get("runtime") or ""),
                memory=str(item.get("memory") or ""),
                timestamp=int(item.get("timestamp") or 0),
                url=str(item.get("url") or ""),
                title=str(item.get("title") or ""),
                title_slug=str(item.get("title_slug") or ""),
            )
            for item in raw_items
        ]
        next_key = payload.get("last_key") or payload.get("lastkey")
        return SubmissionPage(
            submissions=items,
            has_next=bool(payload.get("has_next")),
            last_key=str(next_key) if next_key else None,
        )

    def fetch_submission_details(self, submission_id: int, *, fallback_timestamp: int = 0) -> SubmissionDetail:
        """Fetch full source code and question metadata for an accepted submission."""
        data = self._graphql(
            "submissionDetails",
            _SUBMISSION_DETAILS_QUERY,
            {"submissionId": int(submission_id)},
        )
        detail = data.get("submissionDetails")
        if not isinstance(detail, dict):
            raise LeetCodeError(
                f"submissionDetails returned empty payload for submission {submission_id}."
            )

        question = detail.get("question") or {}
        lang_obj = detail.get("lang") or {}
        raw_tags = question.get("topicTags") or []
        topic_tags = [str(tag.get("name")) for tag in raw_tags if isinstance(tag, dict) and tag.get("name")]

        raw_ts = detail.get("timestamp")
        timestamp = int(raw_ts) if raw_ts is not None else int(fallback_timestamp)

        return SubmissionDetail(
            id=int(submission_id),
            code=str(detail.get("code") or ""),
            timestamp=timestamp,
            runtime=str(detail.get("runtime") or "N/A"),
            memory=str(detail.get("memory") or "N/A"),
            runtime_percentile=_optional_float(detail.get("runtimePercentile")),
            memory_percentile=_optional_float(detail.get("memoryPercentile")),
            lang_slug=str(lang_obj.get("name") or ""),
            lang_name=str(lang_obj.get("verboseName") or lang_obj.get("name") or ""),
            question_id=str(question.get("questionId") or ""),
            frontend_id=str(question.get("questionFrontendId") or question.get("questionId") or ""),
            title=str(question.get("title") or ""),
            title_slug=str(question.get("titleSlug") or ""),
            difficulty=str(question.get("difficulty") or "Unknown"),
            content_html=str(question.get("content") or ""),
            topic_tags=topic_tags,
        )


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
