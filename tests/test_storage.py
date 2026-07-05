"""Tests for statelens.storage — JSON and SQLite backends."""

from __future__ import annotations

from pathlib import Path

import pytest

from statelens.exceptions import SessionFormatError, StorageError
from statelens.session import record_script
from statelens.storage import JSONSessionStorage, SQLiteSessionStorage, storage_for_path
from statelens.storage.base import SessionMetadata


@pytest.mark.parametrize("storage_cls", [JSONSessionStorage, SQLiteSessionStorage])
def test_save_and_load_roundtrip(sample_script: Path, tmp_path: Path, storage_cls: type) -> None:
    result = record_script(str(sample_script))
    ext = ".json" if storage_cls is JSONSessionStorage else ".db"
    path = tmp_path / f"session{ext}"
    storage = storage_cls(str(path))

    storage.save(result.events, result.metadata)
    loaded_events, loaded_metadata = storage.load()

    assert len(loaded_events) == len(result.events)
    assert loaded_metadata.entry_point == result.metadata.entry_point
    assert loaded_metadata.total_events == result.metadata.total_events
    assert loaded_metadata.exit_status == result.metadata.exit_status

    for original, loaded in zip(result.events, loaded_events, strict=True):
        assert original.seq == loaded.seq
        assert original.event_type == loaded.event_type


@pytest.mark.parametrize("storage_cls", [JSONSessionStorage, SQLiteSessionStorage])
def test_exists_reflects_file_presence(tmp_path: Path, storage_cls: type) -> None:
    ext = ".json" if storage_cls is JSONSessionStorage else ".db"
    path = tmp_path / f"session{ext}"
    storage = storage_cls(str(path))
    assert not storage.exists()

    storage.save([], SessionMetadata())
    assert storage.exists()


def test_json_load_missing_file_raises(tmp_path: Path) -> None:
    storage = JSONSessionStorage(str(tmp_path / "missing.json"))
    with pytest.raises(StorageError):
        storage.load()


def test_json_load_malformed_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{ not valid json")
    storage = JSONSessionStorage(str(path))
    with pytest.raises(SessionFormatError):
        storage.load()


def test_json_load_missing_required_keys_raises(tmp_path: Path) -> None:
    path = tmp_path / "incomplete.json"
    path.write_text('{"metadata": {}}')
    storage = JSONSessionStorage(str(path))
    with pytest.raises(SessionFormatError):
        storage.load()


def test_json_rejects_future_schema_version(tmp_path: Path) -> None:
    import json

    path = tmp_path / "future.json"
    payload = {"metadata": {"schema_version": 999}, "events": []}
    path.write_text(json.dumps(payload))
    storage = JSONSessionStorage(str(path))
    with pytest.raises(SessionFormatError):
        storage.load()


def test_sqlite_load_missing_file_raises(tmp_path: Path) -> None:
    storage = SQLiteSessionStorage(str(tmp_path / "missing.db"))
    with pytest.raises(StorageError):
        storage.load()


def test_sqlite_append_event_streaming(tmp_path: Path, sample_script: Path) -> None:
    result = record_script(str(sample_script))
    path = tmp_path / "streamed.db"
    storage = SQLiteSessionStorage(str(path))
    storage.touch_metadata(result.metadata)
    for event in result.events:
        storage.append_event(event)

    loaded_events, loaded_metadata = storage.load()
    assert len(loaded_events) == len(result.events)
    assert loaded_metadata.entry_point == result.metadata.entry_point


def test_storage_for_path_picks_json() -> None:
    storage = storage_for_path("session.json")
    assert isinstance(storage, JSONSessionStorage)


@pytest.mark.parametrize("ext", [".db", ".sqlite", ".sqlite3"])
def test_storage_for_path_picks_sqlite(ext: str) -> None:
    storage = storage_for_path(f"session{ext}")
    assert isinstance(storage, SQLiteSessionStorage)


def test_storage_for_path_defaults_to_json_for_unknown_extension() -> None:
    storage = storage_for_path("session.unknown")
    assert isinstance(storage, JSONSessionStorage)
