"""Unit tests for configuration loading and language mapping."""

import json
from pathlib import Path

import pytest

from src.config import extension_for_language, load_config, parse_dotenv


def test_parse_dotenv_handles_comments_quotes_and_export(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        "LEETCODE_SESSION='abc123'\n"
        'export LEETCODE_CSRF_TOKEN="csrf_xyz"\n'
        "EMPTY=\n",
        encoding="utf-8",
    )
    parsed = parse_dotenv(env_file)
    assert parsed == {
        "LEETCODE_SESSION": "abc123",
        "LEETCODE_CSRF_TOKEN": "csrf_xyz",
        "EMPTY": "",
    }


def test_load_config_prefers_process_env_over_dotenv(tmp_path: Path) -> None:
    (tmp_path / "sync_config.json").write_text(
        json.dumps(
            {
                "leetcode_username": "6XrM6J7Xkk",
                "github_username": "Gokul-v007",
                "author_name": "Gokul V",
                "layout": "flat",
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text(
        "LEETCODE_SESSION=from_dotenv\nLEETCODE_CSRF_TOKEN=csrf_dotenv\n",
        encoding="utf-8",
    )
    cfg = load_config(
        tmp_path,
        env={"LEETCODE_SESSION": "from_ci_secret"},
    )
    assert cfg.leetcode_session == "from_ci_secret"
    assert cfg.csrf_token == "csrf_dotenv"
    assert cfg.leetcode_username == "6XrM6J7Xkk"
    assert cfg.github_username == "Gokul-v007"


def test_load_config_rejects_unknown_layout(tmp_path: Path) -> None:
    (tmp_path / "sync_config.json").write_text(
        json.dumps({"layout": "invalid"}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unsupported layout"):
        load_config(tmp_path, env={})


def test_extension_for_language() -> None:
    assert extension_for_language("python3") == "py"
    assert extension_for_language("cpp") == "cpp"
    assert extension_for_language("postgresql") == "sql"
    assert extension_for_language("unknown_lang") == "txt"
