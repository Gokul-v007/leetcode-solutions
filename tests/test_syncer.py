"""Unit tests for syncing accepted submissions, layout modes, and incremental runs."""

import json
from datetime import datetime, timezone
from pathlib import Path

from src.cli import main as cli_main
from src.config import load_config
from src.leetcode_client import SubmissionDetail, SubmissionPage, SubmissionSummary
from src.syncer import STATS_END_MARKER, STATS_START_MARKER, sync_submissions


class FakeLeetCodeClient:
    """In-memory mock client implementing the methods used by sync_submissions."""

    def __init__(
        self,
        *,
        username: str = "6XrM6J7Xkk",
        pages: list[SubmissionPage],
        details: dict[int, SubmissionDetail],
    ) -> None:
        self.username = username
        self.pages = pages
        self.details = details
        self.pages_requested: list[int] = []
        self.details_requested: list[int] = []

    def verify_session(self) -> str:
        return self.username

    def fetch_submission_page(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
        last_key: str | None = None,
    ) -> SubmissionPage:
        page_index = len(self.pages_requested)
        self.pages_requested.append(offset)
        if page_index < len(self.pages):
            return self.pages[page_index]
        return SubmissionPage(submissions=[], has_next=False, last_key=None)

    def fetch_submission_details(self, submission_id: int, *, fallback_timestamp: int = 0) -> SubmissionDetail:
        self.details_requested.append(submission_id)
        return self.details[submission_id]


def _setup_repo(tmp_path: Path, layout: str = "flat") -> Path:
    (tmp_path / "sync_config.json").write_text(
        json.dumps(
            {
                "leetcode_username": "6XrM6J7Xkk",
                "github_username": "Gokul-v007",
                "author_name": "Gokul V",
                "layout": layout,
                "page_size": 2,
                "request_delay_seconds": 0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        f"# LeetCode\n\n{STATS_START_MARKER}\nold\n{STATS_END_MARKER}\n",
        encoding="utf-8",
    )
    return tmp_path


def _detail(
    sid: int,
    *,
    fid: str = "1",
    slug: str = "two-sum",
    title: str = "Two Sum",
    diff: str = "Easy",
    lang_slug: str = "python3",
    lang_name: str = "Python3",
    code: str = "class Solution:\n    def twoSum(self): pass",
    ts: int = 1733568000,
) -> SubmissionDetail:
    return SubmissionDetail(
        id=sid,
        code=code,
        timestamp=ts,
        runtime="3 ms",
        memory="17.2 MB",
        runtime_percentile=95.0,
        memory_percentile=80.0,
        lang_slug=lang_slug,
        lang_name=lang_name,
        question_id=fid,
        frontend_id=fid,
        title=title,
        title_slug=slug,
        difficulty=diff,
        content_html="<p>Problem body</p>",
        topic_tags=["Array", "Hash Table"],
    )


def test_full_sync_writes_solutions_keeps_newest_and_updates_readme(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    config = load_config(repo, env={"LEETCODE_SESSION": "sess"})

    pages = [
        SubmissionPage(
            submissions=[
                SubmissionSummary(201, "Wrong Answer", "python3", "N/A", "N/A", 1733569000, "/s/201"),
                SubmissionSummary(200, "Accepted", "python3", "3 ms", "17.2 MB", 1733568500, "/s/200"),
            ],
            has_next=True,
            last_key="k1",
        ),
        SubmissionPage(
            submissions=[
                SubmissionSummary(199, "Accepted", "python3", "10 ms", "18.0 MB", 1733568000, "/s/199"),
                SubmissionSummary(198, "Accepted", "cpp", "0 ms", "12.0 MB", 1733567000, "/s/198"),
            ],
            has_next=False,
            last_key=None,
        ),
    ]
    details = {
        200: _detail(200, code="# newest python3", ts=1733568500),
        199: _detail(199, code="# older python3 should not overwrite", ts=1733568000),
        198: _detail(198, lang_slug="cpp", lang_name="C++", code="class Solution {};", ts=1733567000),
    }

    client = FakeLeetCodeClient(pages=pages, details=details)
    fixed_now = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
    report = sync_submissions(client, config, now_fn=lambda: fixed_now)

    assert report.pages_fetched == 2
    assert report.accepted_examined == 3
    assert report.solutions_written == 2
    assert report.skipped_older == 1
    assert report.full_backfill_done is True

    py_file = repo / "solutions" / "0001-two-sum" / "solution.py"
    cpp_file = repo / "solutions" / "0001-two-sum" / "solution.cpp"
    prob_readme = repo / "solutions" / "0001-two-sum" / "README.md"
    assert py_file.read_text(encoding="utf-8") == "# newest python3\n"
    assert cpp_file.read_text(encoding="utf-8") == "class Solution {};\n"
    assert "| Python3 | [solution.py](./solution.py) |" in prob_readme.read_text(encoding="utf-8")
    assert "| C++ | [solution.cpp](./solution.cpp) |" in prob_readme.read_text(encoding="utf-8")

    root_readme = (repo / "README.md").read_text(encoding="utf-8")
    assert "| **1** | 1 | 0 | 0 | C++, Python3 | 2026-12-07 09:00 UTC |" in root_readme
    assert "| 1 | [Two Sum](solutions/0001-two-sum/) | Easy |" in root_readme


def test_same_extension_languages_do_not_collide(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path, layout="difficulty")
    config = load_config(repo, env={"LEETCODE_SESSION": "sess"})

    pages = [
        SubmissionPage(
            submissions=[
                SubmissionSummary(301, "Accepted", "python", "5 ms", "14 MB", 1733568100, "/s/301"),
                SubmissionSummary(300, "Accepted", "python3", "4 ms", "16 MB", 1733568000, "/s/300"),
            ],
            has_next=False,
            last_key=None,
        )
    ]
    details = {
        301: _detail(301, fid="20", slug="valid-parentheses", title="Valid Parentheses", lang_slug="python", lang_name="Python", code="# py2", ts=1733568100),
        300: _detail(300, fid="20", slug="valid-parentheses", title="Valid Parentheses", lang_slug="python3", lang_name="Python3", code="# py3", ts=1733568000),
    }

    client = FakeLeetCodeClient(pages=pages, details=details)
    sync_submissions(client, config)

    prob_dir = repo / "solutions" / "Easy" / "0020-valid-parentheses"
    assert (prob_dir / "solution.py").read_text(encoding="utf-8") == "# py2\n"
    assert (prob_dir / "solution_python3.py").read_text(encoding="utf-8") == "# py3\n"


def test_incremental_sync_stops_on_known_submission_and_full_rescans(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    config = load_config(repo, env={"LEETCODE_SESSION": "sess"})

    # Initial backfill
    first_client = FakeLeetCodeClient(
        pages=[
            SubmissionPage(
                submissions=[SubmissionSummary(100, "Accepted", "python3", "3 ms", "17 MB", 1733568000, "/s/100")],
                has_next=False,
                last_key=None,
            )
        ],
        details={100: _detail(100, code="# v1", ts=1733568000)},
    )
    sync_submissions(first_client, config)

    # Incremental run sees new submission 105 then known 100 on page 1, so it does not fetch page 2
    second_client = FakeLeetCodeClient(
        pages=[
            SubmissionPage(
                submissions=[
                    SubmissionSummary(105, "Accepted", "python3", "2 ms", "17 MB", 1733569000, "/s/105"),
                    SubmissionSummary(100, "Accepted", "python3", "3 ms", "17 MB", 1733568000, "/s/100"),
                ],
                has_next=True,
                last_key="next",
            ),
            SubmissionPage(
                submissions=[SubmissionSummary(90, "Accepted", "python3", "9 ms", "17 MB", 1733560000, "/s/90")],
                has_next=False,
                last_key=None,
            ),
        ],
        details={
            105: _detail(105, code="# v2", ts=1733569000),
            90: _detail(90, fid="2", slug="add-two-numbers", title="Add Two Numbers", diff="Medium", code="# old missed", ts=1733560000),
        },
    )
    inc_report = sync_submissions(second_client, config, full_sync=False)
    assert inc_report.pages_fetched == 1
    assert inc_report.solutions_written == 1
    assert second_client.details_requested == [105]
    assert (repo / "solutions" / "0001-two-sum" / "solution.py").read_text(encoding="utf-8") == "# v2\n"

    # Explicit full_sync scans past known 100 to page 2
    third_client = FakeLeetCodeClient(
        pages=second_client.pages,
        details=second_client.details,
    )
    full_report = sync_submissions(third_client, config, full_sync=True)
    assert full_report.pages_fetched == 2
    assert third_client.details_requested == [90]
    assert (repo / "solutions" / "0002-add-two-numbers" / "solution.py").is_file()


def test_dry_run_makes_no_writes(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    config = load_config(repo, env={"LEETCODE_SESSION": "sess"})
    client = FakeLeetCodeClient(
        pages=[
            SubmissionPage(
                submissions=[SubmissionSummary(500, "Accepted", "python3", "1 ms", "16 MB", 1733568000, "/s/500")],
                has_next=False,
                last_key=None,
            )
        ],
        details={500: _detail(500)},
    )
    report = sync_submissions(client, config, dry_run=True)
    assert report.dry_run is True
    assert report.solutions_written == 1
    assert not (repo / "solutions").exists()
    assert not (repo / ".leetcode-sync-state.json").exists()


def test_cli_returns_nonzero_when_session_missing(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.delenv("LEETCODE_SESSION", raising=False)
    repo = _setup_repo(tmp_path)
    exit_code = cli_main(["--repo-root", str(repo)])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "LEETCODE_SESSION is missing" in captured.err
