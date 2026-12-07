"""Configuration loading and language metadata for LeetCode-GitHub sync."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

LANGUAGE_EXTENSIONS: dict[str, str] = {
    "bash": "sh",
    "c": "c",
    "cpp": "cpp",
    "csharp": "cs",
    "dart": "dart",
    "elixir": "ex",
    "erlang": "erl",
    "golang": "go",
    "java": "java",
    "javascript": "js",
    "kotlin": "kt",
    "mssql": "sql",
    "mysql": "sql",
    "oraclesql": "sql",
    "php": "php",
    "postgresql": "sql",
    "python": "py",
    "python3": "py",
    "pythondata": "py",
    "racket": "rkt",
    "ruby": "rb",
    "rust": "rs",
    "scala": "scala",
    "swift": "swift",
    "typescript": "ts",
}

COMMENT_PREFIXES: dict[str, str] = {
    "c": "//",
    "cpp": "//",
    "cs": "//",
    "dart": "//",
    "erl": "%",
    "ex": "#",
    "go": "//",
    "java": "//",
    "js": "//",
    "kt": "//",
    "php": "//",
    "py": "#",
    "rb": "#",
    "rkt": ";",
    "rs": "//",
    "scala": "//",
    "sh": "#",
    "sql": "--",
    "swift": "//",
    "ts": "//",
}


@dataclass(frozen=True)
class SyncConfig:
    """Runtime configuration for syncing LeetCode submissions to a Git repo."""

    repo_root: Path
    leetcode_username: str
    github_username: str
    author_name: str
    base_url: str
    solutions_dir: str
    layout: str
    page_size: int
    request_delay_seconds: float
    leetcode_session: str
    csrf_token: str

    @property
    def solutions_path(self) -> Path:
        return self.repo_root / self.solutions_dir

    @property
    def state_file_path(self) -> Path:
        return self.repo_root / ".leetcode-sync-state.json"

    @property
    def readme_path(self) -> Path:
        return self.repo_root / "README.md"


def parse_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Parse a simple .env file without external dependencies."""
    if not dotenv_path.is_file():
        return {}

    values: dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, raw_value = line.split("=", 1)
        key = key.strip()
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def extension_for_language(lang_slug: str) -> str:
    """Return file extension (without dot) for a LeetCode language slug."""
    normalized = (lang_slug or "").strip().lower()
    return LANGUAGE_EXTENSIONS.get(normalized, "txt")


def comment_prefix_for_extension(ext: str) -> str:
    """Return line comment prefix for a file extension."""
    return COMMENT_PREFIXES.get(ext.lstrip(".").lower(), "//")


def load_config(
    repo_root: Path,
    env: Mapping[str, str] | None = None,
) -> SyncConfig:
    """Load configuration from sync_config.json, .env, and environment variables."""
    file_config: dict[str, object] = {}
    config_file = repo_root / "sync_config.json"
    if config_file.is_file():
        file_config = json.loads(config_file.read_text(encoding="utf-8"))

    dotenv_values = parse_dotenv(repo_root / ".env")
    active_env: dict[str, str] = {**dotenv_values, **(dict(env) if env is not None else dict(os.environ))}

    layout = str(file_config.get("layout", "flat")).strip().lower()
    if layout not in {"flat", "difficulty"}:
        raise ValueError(f"Unsupported layout '{layout}'. Expected 'flat' or 'difficulty'.")

    base_url = active_env.get("LEETCODE_BASE_URL") or str(
        file_config.get("base_url", "https://leetcode.com")
    )
    base_url = base_url.rstrip("/")

    return SyncConfig(
        repo_root=repo_root,
        leetcode_username=active_env.get("LEETCODE_USERNAME")
        or str(file_config.get("leetcode_username", "")),
        github_username=active_env.get("GITHUB_USERNAME")
        or str(file_config.get("github_username", "")),
        author_name=str(file_config.get("author_name", "")),
        base_url=base_url,
        solutions_dir=str(file_config.get("solutions_dir", "solutions")),
        layout=layout,
        page_size=int(file_config.get("page_size", 20)),
        request_delay_seconds=float(file_config.get("request_delay_seconds", 0.5)),
        leetcode_session=active_env.get("LEETCODE_SESSION", "").strip(),
        csrf_token=active_env.get("LEETCODE_CSRF_TOKEN", "").strip()
        or active_env.get("CSRF_TOKEN", "").strip(),
    )
