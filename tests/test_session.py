"""Tests for statelens.session — recording orchestration."""

from __future__ import annotations

from pathlib import Path

import pytest

from statelens.session import load_session, record_script, save_session
from statelens.storage import JSONSessionStorage


def test_record_script_missing_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        record_script("/nonexistent/path/to/script.py")


def test_record_script_captures_argv(tmp_path: Path) -> None:
    script = tmp_path / "argv_app.py"
    script.write_text(
        "import sys\n"
        "def main():\n"
        "    return sys.argv[1:]\n"
        "if __name__ == '__main__':\n"
        "    print(main())\n"
    )
    result = record_script(str(script), argv=["--flag", "value"])
    assert result.succeeded
    start_events = [e for e in result.events if e.event_type.value == "session_start"]
    assert len(start_events) == 1
    assert "--flag" in start_events[0].argv  # type: ignore[attr-defined]


def test_record_script_produces_session_start_and_end(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    event_types = [e.event_type.value for e in result.events]
    assert event_types[0] == "session_start"
    assert event_types[-1] == "session_end"


def test_record_script_metadata_reflects_outcome(
    sample_script: Path, crashing_script: Path
) -> None:
    good_result = record_script(str(sample_script))
    assert good_result.metadata.exit_status == "ok"

    bad_result = record_script(str(crashing_script))
    assert bad_result.metadata.exit_status == "error"


def test_save_and_load_session_end_to_end(sample_script: Path, tmp_path: Path) -> None:
    result = record_script(str(sample_script))
    storage = JSONSessionStorage(str(tmp_path / "session.json"))
    save_session(result, storage)

    events, metadata = load_session(storage)
    assert len(events) == len(result.events)
    assert metadata.total_events == result.metadata.total_events


def test_record_script_restores_sys_argv(sample_script: Path) -> None:
    import sys

    original_argv = sys.argv[:]
    record_script(str(sample_script), argv=["extra"])
    assert sys.argv == original_argv
