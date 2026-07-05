"""SQLite-based session storage backend.

Intended for large sessions (long-running programs, heavy line tracing)
where holding the entire event list as JSON in memory and on disk becomes
wasteful. Events are stored one row per event with their type-specific
payload serialized as a JSON blob in a single `data` column — this keeps the
schema stable even as new event types are added, while still allowing basic
SQL filtering on the common columns (`seq`, `event_type`, `call_id`,
`thread_id`) that the CLI and future tooling may want to query directly.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from statelens.events import Event, event_from_dict
from statelens.exceptions import SessionFormatError, StorageError
from statelens.storage.base import SessionMetadata, SessionStorage

_SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    seq          INTEGER PRIMARY KEY,
    event_type   TEXT NOT NULL,
    call_id      INTEGER,
    parent_call_id INTEGER,
    thread_id    INTEGER NOT NULL,
    timestamp    REAL NOT NULL,
    data         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_call_id ON events(call_id);
CREATE INDEX IF NOT EXISTS idx_events_event_type ON events(event_type);
"""


class SQLiteSessionStorage(SessionStorage):
    """Reads and writes sessions using a SQLite database file."""

    def _connect(self) -> sqlite3.Connection:
        path = Path(self.path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(path))
        except sqlite3.Error as exc:
            raise StorageError(f"Failed to open SQLite session {self.path!r}: {exc}") from exc
        conn.executescript(_SCHEMA)
        return conn

    def save(self, events: list[Event], metadata: SessionMetadata) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute("DELETE FROM metadata")
                conn.execute("DELETE FROM events")
                for key, value in metadata.to_dict().items():
                    conn.execute(
                        "INSERT INTO metadata (key, value) VALUES (?, ?)",
                        (key, json.dumps(value)),
                    )
                conn.executemany(
                    """
                    INSERT INTO events
                        (seq, event_type, call_id, parent_call_id, thread_id, timestamp, data)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        (
                            e.seq,
                            e.event_type.value,
                            e.call_id,
                            e.parent_call_id,
                            e.thread_id,
                            e.timestamp,
                            json.dumps(e.to_dict(), default=str),
                        )
                        for e in events
                    ),
                )
        except sqlite3.Error as exc:
            raise StorageError(f"Failed to write session to {self.path!r}: {exc}") from exc
        finally:
            conn.close()

    def load(self) -> tuple[list[Event], SessionMetadata]:
        if not self.exists():
            raise StorageError(f"Session file not found: {self.path!r}")
        conn = self._connect()
        try:
            metadata_rows = conn.execute("SELECT key, value FROM metadata").fetchall()
            if not metadata_rows:
                raise SessionFormatError(f"Session {self.path!r} has no metadata table rows.")
            metadata_dict = {key: json.loads(value) for key, value in metadata_rows}
            metadata = SessionMetadata.from_dict(metadata_dict)

            if metadata.schema_version > SessionMetadata().schema_version:
                raise SessionFormatError(
                    f"Session {self.path!r} uses schema version {metadata.schema_version}, "
                    f"which is newer than this version of StateLens supports."
                )

            rows = conn.execute("SELECT data FROM events ORDER BY seq ASC").fetchall()
            events = [event_from_dict(json.loads(row[0])) for row in rows]
            return events, metadata
        except sqlite3.Error as exc:
            raise StorageError(f"Failed to read session {self.path!r}: {exc}") from exc
        finally:
            conn.close()

    def exists(self) -> bool:
        return Path(self.path).exists()

    def append_event(self, event: Event) -> None:
        """Stream a single event into storage without loading the whole file.

        Useful for very long-running traced programs where holding every
        event in memory before a final `save()` call isn't desirable.
        """
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO events
                        (seq, event_type, call_id, parent_call_id, thread_id, timestamp, data)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.seq,
                        event.event_type.value,
                        event.call_id,
                        event.parent_call_id,
                        event.thread_id,
                        event.timestamp,
                        json.dumps(event.to_dict(), default=str),
                    ),
                )
        finally:
            conn.close()

    def touch_metadata(self, metadata: SessionMetadata) -> None:
        """Write/update metadata independently of events (used with streaming writes)."""
        conn = self._connect()
        try:
            with conn:
                conn.execute("DELETE FROM metadata")
                for key, value in metadata.to_dict().items():
                    conn.execute(
                        "INSERT INTO metadata (key, value) VALUES (?, ?)",
                        (key, json.dumps(value)),
                    )
        finally:
            conn.close()


def now() -> float:
    return time.time()
