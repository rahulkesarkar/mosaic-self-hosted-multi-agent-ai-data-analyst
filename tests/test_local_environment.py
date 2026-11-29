"""Tests for safe creation of local database credentials."""

from __future__ import annotations

import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "create_local_env.py"


def test_local_env_creation_is_private_and_hides_password(
    tmp_path: Path,
) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    env_path = tmp_path / ".env"
    assert env_path.is_file()
    lines = env_path.read_text(encoding="utf-8").splitlines()
    values = dict(line.split("=", 1) for line in lines)
    assert values["POSTGRES_DB"] == "analyst_db"
    assert values["POSTGRES_USER"] == "analyst_admin"
    assert len(values["POSTGRES_PASSWORD"]) >= 40
    assert values["POSTGRES_PASSWORD"] not in result.stdout
    assert len(values["ANALYTICS_READER_PASSWORD"]) >= 40
    assert values["ANALYTICS_READER_PASSWORD"] != values["POSTGRES_PASSWORD"]
    assert values["ANALYTICS_READER_PASSWORD"] not in result.stdout
    assert stat.S_IMODE(env_path.stat().st_mode) == 0o600


def test_local_env_creation_refuses_to_overwrite_existing_file(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("KEEP_ME=1\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert env_path.read_text(encoding="utf-8") == "KEEP_ME=1\n"
