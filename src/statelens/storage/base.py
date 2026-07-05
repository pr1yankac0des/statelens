"""Abstract storage contract for StateLens sessions."""

from __future__ import annotations

import platform
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from statelens.events import Event

SCHEMA_VERSION = 1


@dataclass(slots=True)
class SessionMetadata:
    """Metadata describing a recorded session, stored alongside its events."""

    schema_version: int = SCHEMA_VERSION
    entry_point: str = ""
    python_version: str = field(default_factory=lambda: sys.version)
    platform_name: str = field(default_factory=platform.platform)
    created_at: float = 0.0
    duration_seconds: float = 0.0
    total_events: int = 0
    exit_status: str = "ok"
    statelens_version: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "entry_point": self.entry_point,
            "python_version": self.python_version,
            "platform_name": self.platform_name,
            "created_at": self.created_at,
            "duration_seconds": self.duration_seconds,
            "total_events": self.total_events,
            "exit_status": self.exit_status,
            "statelens_version": self.statelens_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SessionMetadata:
        return cls(
            schema_version=data.get("schema_version", SCHEMA_VERSION),
            entry_point=data.get("entry_point", ""),
            python_version=data.get("python_version", ""),
            platform_name=data.get("platform_name", ""),
            created_at=data.get("created_at", 0.0),
            duration_seconds=data.get("duration_seconds", 0.0),
            total_events=data.get("total_events", 0),
            exit_status=data.get("exit_status", "ok"),
            statelens_version=data.get("statelens_version", ""),
        )


class SessionStorage(ABC):
    """Abstract read/write interface for a recorded session.

    Implementations must support both a one-shot "write everything at once"
    workflow (used by `statelens run`) and reading it all back (used by
    `statelens report` / `statelens replay`). Backends that support streaming
    writes may implement `append_event` for lower peak memory usage, but
    callers should not assume it's available on every backend.
    """

    def __init__(self, path: str) -> None:
        self.path = path

    @abstractmethod
    def save(self, events: list[Event], metadata: SessionMetadata) -> None:
        """Persist a complete session (all events + metadata) to storage."""

    @abstractmethod
    def load(self) -> tuple[list[Event], SessionMetadata]:
        """Load a complete session (all events + metadata) from storage."""

    @abstractmethod
    def exists(self) -> bool:
        """Whether a session already exists at this storage's path."""
