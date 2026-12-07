"""Unit tests for the LeetCode GraphQL/REST API client."""

import json
from typing import Any

import pytest

from src.leetcode_client import (
    LeetCodeAuthError,
    LeetCodeBlockedError,
    LeetCodeClient,
)


def _make_transport(responses: list[tuple[int, str]]):
    calls: list[tuple[str, str, dict[str, str], dict[str, Any] | None]] = []
    queue = list(responses)

    def transport(
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: float,
    ) -> tuple[int, str]:
        parsed_body = json.loads(body.decode("utf-8")) if body else None
        calls.append((method, url, headers, parsed_body))
        return queue.pop(0)

    return transport, calls


def test_missing_session_raises_auth_error() -> None:
    with pytest.raises(LeetCodeAuthError, match="LEETCODE_SESSION is missing"):
        LeetCodeClient(leetcode_session="")


def test_verify_session_success_and_signed_out() -> None:
    transport, _ = _make_transport(
        [(200, json.dumps({"data": {"userStatus": {"username": "6XrM6J7Xkk", "isSignedIn": True}}}))]
    )
    client = LeetCodeClient(
        leetcode_session="sess",
        csrf_token="csrf",
        request_delay_seconds=0,
        transport=transport,
        sleep_fn=lambda _: None,
    )
    assert client.verify_session() == "6XrM6J7Xkk"

    transport_out, _ = _make_transport(
        [(200, json.dumps({"data": {"userStatus": {"username": "", "isSignedIn": False}}}))]
    )
    client_out = LeetCodeClient(
        leetcode_session="expired",
        request_delay_seconds=0,
        transport=transport_out,
        sleep_fn=lambda _: None,
    )
    with pytest.raises(LeetCodeAuthError, match="not signed in"):
        client_out.verify_session()


def test_cloudflare_html_or_403_raises_blocked_error() -> None:
    transport, _ = _make_transport(
        [(403, "<!DOCTYPE html><html><title>Just a moment...</title></html>")]
    )
    client = LeetCodeClient(
        leetcode_session="sess",
        request_delay_seconds=0,
        transport=transport,
        sleep_fn=lambda _: None,
    )
    with pytest.raises(LeetCodeBlockedError, match="Cloudflare"):
        client.verify_session()


def test_retries_on_429_then_succeeds() -> None:
    sleeps: list[float] = []
    transport, calls = _make_transport(
        [
            (429, "rate limited"),
            (200, json.dumps({"data": {"userStatus": {"username": "6XrM6J7Xkk", "isSignedIn": True}}})),
        ]
    )
    client = LeetCodeClient(
        leetcode_session="sess",
        request_delay_seconds=0,
        max_retries=3,
        transport=transport,
        sleep_fn=sleeps.append,
    )
    assert client.verify_session() == "6XrM6J7Xkk"
    assert len(calls) == 2
    assert len(sleeps) == 1


def test_fetch_submission_page_falls_back_to_rest_when_graphql_null() -> None:
    transport, calls = _make_transport(
        [
            (200, json.dumps({"data": {"submissionList": None}})),
            (
                200,
                json.dumps(
                    {
                        "has_next": True,
                        "last_key": "cursor-2",
                        "submissions_dump": [
                            {
                                "id": 1001,
                                "status_display": "Accepted",
                                "lang": "python3",
                                "runtime": "3 ms",
                                "memory": "17.4 MB",
                                "timestamp": 1733568000,
                                "url": "/submissions/detail/1001/",
                                "title": "Two Sum",
                                "title_slug": "two-sum",
                            }
                        ],
                    }
                ),
            ),
        ]
    )
    client = LeetCodeClient(
        leetcode_session="sess",
        csrf_token="csrf",
        request_delay_seconds=0,
        transport=transport,
        sleep_fn=lambda _: None,
    )
    page = client.fetch_submission_page(offset=0, limit=20)
    assert len(calls) == 2
    assert calls[1][0] == "GET"
    assert "/api/submissions/?offset=0&limit=20" in calls[1][1]
    assert page.has_next is True
    assert page.last_key == "cursor-2"
    assert page.submissions[0].id == 1001
    assert page.submissions[0].is_accepted is True


def test_fetch_submission_details_parses_metadata() -> None:
    transport, _ = _make_transport(
        [
            (
                200,
                json.dumps(
                    {
                        "data": {
                            "submissionDetails": {
                                "code": "class Solution:\n    pass",
                                "timestamp": None,
                                "runtime": "0 ms",
                                "memory": "16.8 MB",
                                "runtimePercentile": 100.0,
                                "memoryPercentile": 85.2,
                                "lang": {"name": "python3", "verboseName": "Python3"},
                                "question": {
                                    "questionId": "1",
                                    "questionFrontendId": "1",
                                    "title": "Two Sum",
                                    "titleSlug": "two-sum",
                                    "content": "<p>Find two numbers.</p>",
                                    "difficulty": "Easy",
                                    "topicTags": [{"name": "Array", "slug": "array"}],
                                },
                            }
                        }
                    }
                ),
            )
        ]
    )
    client = LeetCodeClient(
        leetcode_session="sess",
        request_delay_seconds=0,
        transport=transport,
        sleep_fn=lambda _: None,
    )
    detail = client.fetch_submission_details(999, fallback_timestamp=1733568000)
    assert detail.frontend_id == "1"
    assert detail.title_slug == "two-sum"
    assert detail.timestamp == 1733568000
    assert detail.topic_tags == ["Array"]
