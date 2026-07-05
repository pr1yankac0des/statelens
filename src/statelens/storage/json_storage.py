"""JSON-based session storage backend.

JSON is the default format because it is human-inspectable, diffable with
standard tools, and trivially consumed by non-Python tooling (the HTML
report's JavaScript reads a JSON payload directly). For very large sessions,
`SQLiteSessionStorage` is the better choice — see `sqlite_storage.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from statelens.events import Event, event_from_dict
from statelens.exceptions import SessionFormatError, StorageError
from statelens.storage.base import SessionMetadata, SessionStorage


class JSONSessionStorage(SessionStorage):
    """Reads and writes sessions as a single JSON document.

    File layout:
        {
          "metadata": {...},
          "events": [{...}, {...}, ...]
        }
    """

    def save(self, events: list[Event], metadata: SessionMetadata) -> None:
        payload: dict[str, Any] = {
            "metadata": metadata.to_dict(),
            "events": [e.to_dict() for e in events],
        }
        path = Path(self.path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, default=str)
        except OSError as exc:
            raise StorageError(f"Failed to write session to {self.path!r}: {exc}") from exc

    def load(self) -> tuple[list[Event], SessionMetadata]:
        path = Path(self.path)
        if not path.exists():
            raise StorageError(f"Session file not found: {self.path!r}")
        try:
            with path.open("r", encoding="utf-8") as f:
                payload = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            raise SessionFormatError(f"Failed to parse session {self.path!r}: {exc}") from exc

        if "metadata" not in payload or "events" not in payload:
            raise SessionFormatError(
                f"Session file {self.path!r} is missing required 'metadata' or 'events' keys."
            )

        metadata = SessionMetadata.from_dict(payload["metadata"])
        if metadata.schema_version > SessionMetadata().schema_version:
            raise SessionFormatError(
                f"Session {self.path!r} uses schema version {metadata.schema_version}, "
                f"which is newer than this version of StateLens supports."
            )

        events = [event_from_dict(e) for e in payload["events"]]
        return events, metadata

    def exists(self) -> bool:
        return Path(self.path).exists()
