"""Sync orchestrator for writing LeetCode solutions and updating repo docs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.config import SyncConfig, extension_for_language
from src.html_to_md import html_to_markdown
from src.leetcode_client import LeetCodeClient, SubmissionDetail

STATS_START_MARKER = "<!-- LEETCODE-STATS:START -->"
STATS_END_MARKER = "<!-- LEETCODE-STATS:END -->"
MAX_STORED_SUBMISSION_IDS = 50000


@dataclass(frozen=True)
class SyncReport:
    """Summary of what a sync invocation examined and wrote."""

    verified_username: str
    pages_fetched: int
    accepted_examined: int
    solutions_written: int
    skipped_older: int
    full_backfill_done: bool
    dry_run: bool


def _sanitize_slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", (value or "").strip()).strip(".-")
    return cleaned or "unknown-problem"


def format_problem_folder(frontend_id: str, title_slug: str) -> str:
    """Build sortable folder name such as '0001-two-sum'."""
    safe_slug = _sanitize_slug(title_slug)
    raw_id = (frontend_id or "").strip()
    if raw_id.isdigit():
        return f"{int(raw_id):04d}-{safe_slug}"
    if raw_id:
        return f"{_sanitize_slug(raw_id)}-{safe_slug}"
    return safe_slug


def _format_timestamp_utc(ts: int) -> str:
    if ts <= 0:
        return "Unknown"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _format_date_utc(ts: int) -> str:
    if ts <= 0:
        return "-"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _load_state(path: Path, leetcode_username: str) -> dict[str, Any]:
    if not path.is_file():
        return {
            "version": 1,
            "leetcode_username": leetcode_username,
            "full_backfill_done": False,
            "synced_submission_ids": [],
            "problems": {},
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("version", 1)
    data.setdefault("leetcode_username", leetcode_username)
    data.setdefault("full_backfill_done", False)
    data.setdefault("synced_submission_ids", [])
    data.setdefault("problems", {})
    return data


def _save_state(path: Path, state: dict[str, Any]) -> None:
    ids = state.get("synced_submission_ids", [])
    if len(ids) > MAX_STORED_SUBMISSION_IDS:
        state["synced_submission_ids"] = ids[-MAX_STORED_SUBMISSION_IDS:]
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _problem_directory(config: SyncConfig, detail: SubmissionDetail) -> Path:
    folder = format_problem_folder(detail.frontend_id, detail.title_slug)
    if config.layout == "difficulty":
        difficulty = _sanitize_slug(detail.difficulty or "Unknown")
        return config.solutions_path / difficulty / folder
    return config.solutions_path / folder


def _solution_filename(lang_slug: str, existing_solutions: dict[str, Any]) -> str:
    existing_entry = existing_solutions.get(lang_slug)
    if isinstance(existing_entry, dict) and existing_entry.get("file_path"):
        return Path(str(existing_entry["file_path"])).name

    ext = extension_for_language(lang_slug)
    default_name = f"solution.{ext}"
    for other_lang, meta in existing_solutions.items():
        if other_lang == lang_slug:
            continue
        other_path = Path(str(meta.get("file_path", "")))
        if other_path.name == default_name:
            return f"solution_{_sanitize_slug(lang_slug)}.{ext}"
    return default_name


def _render_problem_readme(
    base_url: str,
    problem_entry: dict[str, Any],
    description_md: str,
) -> str:
    frontend_id = problem_entry.get("frontend_id") or problem_entry.get("question_id") or "?"
    title = problem_entry.get("title") or problem_entry.get("title_slug") or "Problem"
    slug = problem_entry.get("title_slug") or ""
    difficulty = problem_entry.get("difficulty") or "Unknown"
    topics = problem_entry.get("topic_tags") or []
    problem_url = f"{base_url}/problems/{slug}/"

    lines = [
        f"# {frontend_id}. {title}",
        "",
        f"- **Difficulty:** {difficulty}",
        f"- **LeetCode Link:** [{problem_url}]({problem_url})",
    ]
    if topics:
        lines.append(f"- **Topics:** {', '.join(f'`{t}`' for t in topics)}")

    lines.extend(["", "## Submissions", ""])
    lines.append("| Language | File | Runtime | Memory | Accepted (UTC) |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")

    solutions: dict[str, dict[str, Any]] = problem_entry.get("solutions", {})
    for lang_slug in sorted(solutions):
        sol = solutions[lang_slug]
        file_name = Path(str(sol.get("file_path", ""))).name
        lang_label = sol.get("lang_name") or lang_slug
        runtime = sol.get("runtime") or "N/A"
        if sol.get("runtime_percentile") is not None:
            runtime = f"{runtime} ({sol['runtime_percentile']:.1f}%)"
        memory = sol.get("memory") or "N/A"
        if sol.get("memory_percentile") is not None:
            memory = f"{memory} ({sol['memory_percentile']:.1f}%)"
        accepted_at = _format_timestamp_utc(int(sol.get("timestamp") or 0))
        lines.append(
            f"| {lang_label} | [{file_name}](./{file_name}) | {runtime} | {memory} | {accepted_at} |"
        )

    if description_md:
        lines.extend(["", "## Problem Description", "", description_md])

    return "\n".join(lines).rstrip() + "\n"


def render_stats_markdown(
    state: dict[str, Any],
    config: SyncConfig,
    *,
    synced_at: datetime | None = None,
) -> str:
    """Render the auto-generated summary and solved-problems table for README.md."""
    problems: dict[str, dict[str, Any]] = state.get("problems", {})
    counts = {"Easy": 0, "Medium": 0, "Hard": 0, "Unknown": 0}
    languages: set[str] = set()

    for entry in problems.values():
        diff = str(entry.get("difficulty") or "Unknown")
        counts[diff if diff in counts else "Unknown"] += 1
        for sol in entry.get("solutions", {}).values():
            languages.add(str(sol.get("lang_name") or sol.get("lang_slug") or ""))

    languages.discard("")
    total = len(problems)
    now_str = (synced_at or datetime.now(tz=timezone.utc)).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        f"**Profile:** [{config.leetcode_username}]({config.base_url}/u/{config.leetcode_username}/) · "
        f"**GitHub:** [{config.github_username}](https://github.com/{config.github_username})",
        "",
        "| Total Solved | Easy | Medium | Hard | Languages | Last Synced |",
        "| :---: | :---: | :---: | :---: | :---: | :---: |",
        (
            f"| **{total}** | {counts['Easy']} | {counts['Medium']} | {counts['Hard']} | "
            f"{', '.join(sorted(languages)) if languages else '-'} | {now_str} |"
        ),
        "",
    ]

    if not problems:
        lines.append("_No accepted submissions synced yet. Configure secrets and run the sync workflow._")
        return "\n".join(lines)

    lines.extend(
        [
            "### Solved Problems",
            "",
            "| # | Problem | Difficulty | Topics | Solutions | Updated |",
            "| ---: | :--- | :---: | :--- | :--- | :---: |",
        ]
    )

    def sort_key(item: dict[str, Any]) -> tuple[int, int, str]:
        fid = str(item.get("frontend_id") or "")
        if fid.isdigit():
            return (0, int(fid), str(item.get("title_slug") or ""))
        return (1, 0, f"{fid}-{item.get('title_slug', '')}")

    for entry in sorted(problems.values(), key=sort_key):
        fid = str(entry.get("frontend_id") or "?")
        title = str(entry.get("title") or entry.get("title_slug") or "")
        slug = str(entry.get("title_slug") or "")
        diff = str(entry.get("difficulty") or "Unknown")
        topics = ", ".join(entry.get("topic_tags") or []) or "-"
        solutions = entry.get("solutions", {})

        sol_links: list[str] = []
        latest_ts = 0
        folder_rel = ""
        for lang_slug in sorted(solutions):
            sol = solutions[lang_slug]
            rel_path = str(sol.get("file_path") or "").replace("\\", "/")
            if not folder_rel and rel_path:
                folder_rel = str(Path(rel_path).parent).replace("\\", "/")
            label = str(sol.get("lang_name") or lang_slug)
            sol_links.append(f"[{label}]({rel_path})")
            latest_ts = max(latest_ts, int(sol.get("timestamp") or 0))

        problem_cell = f"[{title}]({folder_rel}/)" if folder_rel else f"[{title}]({config.base_url}/problems/{slug}/)"
        lines.append(
            f"| {fid} | {problem_cell} | {diff} | {topics} | {' · '.join(sol_links)} | {_format_date_utc(latest_ts)} |"
        )

    return "\n".join(lines)


def update_root_readme(
    readme_path: Path,
    stats_markdown: str,
) -> None:
    """Replace the marked stats block inside README.md (or create it if missing)."""
    replacement = f"{STATS_START_MARKER}\n{stats_markdown.strip()}\n{STATS_END_MARKER}"
    if not readme_path.is_file():
        readme_path.write_text(f"# LeetCode Solutions\n\n{replacement}\n", encoding="utf-8")
        return

    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(STATS_START_MARKER)}.*?{re.escape(STATS_END_MARKER)}",
        re.DOTALL,
    )
    if pattern.search(content):
        updated = pattern.sub(lambda _: replacement, content, count=1)
    else:
        updated = content.rstrip() + "\n\n" + replacement + "\n"
    readme_path.write_text(updated, encoding="utf-8")


def sync_submissions(
    client: LeetCodeClient,
    config: SyncConfig,
    *,
    full_sync: bool = False,
    max_pages: int | None = None,
    dry_run: bool = False,
    log_fn: Callable[[str], None] = print,
    now_fn: Callable[[], datetime] | None = None,
) -> SyncReport:
    """Fetch accepted LeetCode submissions and sync them into the local Git repository."""
    verified_username = client.verify_session()
    if (
        config.leetcode_username
        and verified_username
        and verified_username.lower() != config.leetcode_username.lower()
    ):
        log_fn(
            f"Note: Authenticated LeetCode username '{verified_username}' differs from "
            f"configured '{config.leetcode_username}'."
        )

    state = _load_state(config.state_file_path, config.leetcode_username or verified_username)
    synced_ids: set[int] = {int(sid) for sid in state.get("synced_submission_ids", [])}
    problems: dict[str, dict[str, Any]] = state["problems"]

    incremental_stop_allowed = bool(state.get("full_backfill_done")) and not full_sync
    offset = 0
    last_key: str | None = None
    pages_fetched = 0
    accepted_examined = 0
    solutions_written = 0
    skipped_older = 0
    reached_end = False
    stopped_on_known = False

    while True:
        if max_pages is not None and pages_fetched >= max_pages:
            break

        page = client.fetch_submission_page(
            offset=offset,
            limit=config.page_size,
            last_key=last_key,
        )
        pages_fetched += 1

        if not page.submissions:
            reached_end = True
            break

        for summary in page.submissions:
            if summary.id in synced_ids:
                if incremental_stop_allowed:
                    stopped_on_known = True
                    break
                continue

            if not summary.is_accepted:
                if not dry_run:
                    synced_ids.add(summary.id)
                continue

            accepted_examined += 1
            detail = client.fetch_submission_details(
                summary.id,
                fallback_timestamp=summary.timestamp,
            )

            problem_entry = problems.setdefault(
                detail.title_slug,
                {
                    "question_id": detail.question_id,
                    "frontend_id": detail.frontend_id,
                    "title": detail.title,
                    "title_slug": detail.title_slug,
                    "difficulty": detail.difficulty,
                    "topic_tags": detail.topic_tags,
                    "solutions": {},
                },
            )
            problem_entry["question_id"] = detail.question_id or problem_entry.get("question_id", "")
            problem_entry["frontend_id"] = detail.frontend_id or problem_entry.get("frontend_id", "")
            problem_entry["title"] = detail.title or problem_entry.get("title", "")
            problem_entry["difficulty"] = detail.difficulty or problem_entry.get("difficulty", "Unknown")
            if detail.topic_tags:
                problem_entry["topic_tags"] = detail.topic_tags

            solutions_map: dict[str, dict[str, Any]] = problem_entry.setdefault("solutions", {})
            existing = solutions_map.get(detail.lang_slug)
            if existing is not None:
                existing_ts = int(existing.get("timestamp") or 0)
                existing_id = int(existing.get("submission_id") or 0)
                if (detail.timestamp, detail.id) <= (existing_ts, existing_id):
                    skipped_older += 1
                    if not dry_run:
                        synced_ids.add(detail.id)
                    continue

            problem_dir = _problem_directory(config, detail)
            filename = _solution_filename(detail.lang_slug, solutions_map)
            rel_file_path = (problem_dir / filename).relative_to(config.repo_root).as_posix()

            solutions_written += 1
            log_fn(
                f"{'[dry-run] Would sync' if dry_run else 'Synced'} "
                f"{detail.frontend_id}. {detail.title} [{detail.lang_name}] -> {rel_file_path}"
            )

            if not dry_run:
                problem_dir.mkdir(parents=True, exist_ok=True)
                solution_path = problem_dir / filename
                code_text = detail.code.rstrip() + "\n" if detail.code else ""
                solution_path.write_text(code_text, encoding="utf-8")

                solutions_map[detail.lang_slug] = {
                    "submission_id": detail.id,
                    "lang_slug": detail.lang_slug,
                    "lang_name": detail.lang_name,
                    "runtime": detail.runtime,
                    "memory": detail.memory,
                    "runtime_percentile": detail.runtime_percentile,
                    "memory_percentile": detail.memory_percentile,
                    "timestamp": detail.timestamp,
                    "file_path": rel_file_path,
                }

                description_md = html_to_markdown(detail.content_html)
                (problem_dir / "README.md").write_text(
                    _render_problem_readme(config.base_url, problem_entry, description_md),
                    encoding="utf-8",
                )
                synced_ids.add(detail.id)

        if stopped_on_known:
            break

        if not page.has_next:
            reached_end = True
            break

        offset += len(page.submissions)
        last_key = page.last_key

    full_backfill_done = bool(state.get("full_backfill_done")) or reached_end
    if not dry_run:
        state["leetcode_username"] = config.leetcode_username or verified_username
        state["full_backfill_done"] = full_backfill_done
        state["synced_submission_ids"] = sorted(synced_ids)
        _save_state(config.state_file_path, state)

        current_time = now_fn() if now_fn is not None else datetime.now(tz=timezone.utc)
        stats_md = render_stats_markdown(state, config, synced_at=current_time)
        update_root_readme(config.readme_path, stats_md)

    return SyncReport(
        verified_username=verified_username,
        pages_fetched=pages_fetched,
        accepted_examined=accepted_examined,
        solutions_written=solutions_written,
        skipped_older=skipped_older,
        full_backfill_done=full_backfill_done,
        dry_run=dry_run,
    )
