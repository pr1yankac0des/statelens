"""Structured event model for StateLens.

Every observation StateLens makes about a running program — a function call,
a line execution, a variable mutation, an exception, a memory sample — is
normalized into an `Event` subclass defined here. Keeping a single, strongly
typed event hierarchy (rather than loosely-typed dicts) is what makes the
storage layer, replay engine, and report generator able to share one contract
instead of re-parsing ad-hoc structures everywhere.

Design decisions:
    * Events are immutable (frozen dataclasses) — once recorded, a historical
      fact about program execution should never be mutated in place.
    * Every event carries a monotonically increasing `seq` (sequence number)
      and a `timestamp` (wall-clock, perf_counter based) so events can be
      ordered exactly as they occurred, even across threads.
    * `EventType` is a str Enum so events serialize cleanly to JSON without
      custom encoders, while still being type-checked in Python code.
    * Variable values are captured through `safe_repr`, never raw objects,
      because captured state must be serializable and must never keep large
      or unpicklable objects alive for the lifetime of a session.
"""

from __future__ import annotations

import reprlib
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

_SAFE_REPR = reprlib.Repr()
_SAFE_REPR.maxstring = 200
_SAFE_REPR.maxother = 200
_SAFE_REPR.maxlist = 20
_SAFE_REPR.maxdict = 20
_SAFE_REPR.maxlevel = 3


def safe_repr(value: object) -> str:
    """Produce a bounded, crash-proof repr of an arbitrary Python object.

    Arbitrary objects can raise inside `__repr__`, be arbitrarily large, or
    be unpicklable. Since captured variable state must survive being written
    to JSON/SQLite long after the object itself is gone, we never store the
    object — only a defensively bounded string representation of it.
    """
    try:
        return _SAFE_REPR.repr(value)
    except Exception as exc:
        return f"<unrepresentable: {type(value).__name__}: {exc}>"


def safe_type_name(value: object) -> str:
    """Return the fully qualified type name of a value, defensively."""
    try:
        cls = type(value)
        module = getattr(cls, "__module__", "")
        qualname = getattr(cls, "__qualname__", cls.__name__)
        if module and module not in ("builtins", "__main__"):
            return f"{module}.{qualname}"
        return qualname
    except Exception:
        return "unknown"


class EventType(StrEnum):
    """The complete taxonomy of events StateLens can record."""

    SESSION_START = "session_start"
    SESSION_END = "session_end"
    CALL = "call"
    RETURN = "return"
    LINE = "line"
    VARIABLE_CHANGE = "variable_change"
    EXCEPTION = "exception"
    MEMORY_SAMPLE = "memory_sample"


@dataclass(frozen=True, slots=True)
class VariableSnapshot:
    """A single variable's captured state at a point in time."""

    name: str
    value_repr: str
    type_name: str
    scope: str = "local"  # "local", "global", or "nonlocal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value_repr": self.value_repr,
            "type_name": self.type_name,
            "scope": self.scope,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VariableSnapshot:
        return cls(
            name=data["name"],
            value_repr=data["value_repr"],
            type_name=data["type_name"],
            scope=data.get("scope", "local"),
        )

    @classmethod
    def capture(cls, name: str, value: object, scope: str = "local") -> VariableSnapshot:
        return cls(
            name=name,
            value_repr=safe_repr(value),
            type_name=safe_type_name(value),
            scope=scope,
        )


@dataclass(frozen=True, slots=True)
class FrameLocation:
    """Where in the source code an event occurred."""

    filename: str
    function_name: str
    lineno: int
    module_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "function_name": self.function_name,
            "lineno": self.lineno,
            "module_name": self.module_name,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FrameLocation:
        return cls(
            filename=data["filename"],
            function_name=data["function_name"],
            lineno=data["lineno"],
            module_name=data.get("module_name", ""),
        )


@dataclass(frozen=True, slots=True)
class Event:
    """Base class for every recorded event.

    `seq` is the authoritative ordering key. `call_id` links CALL/RETURN/LINE/
    VARIABLE_CHANGE events to the specific invocation of a function they
    belong to, which is what lets the replay engine reconstruct a call tree
    and the report generator group variable changes under the right frame.
    """

    seq: int
    timestamp: float
    event_type: EventType
    thread_id: int
    call_id: int | None = None
    parent_call_id: int | None = None
    location: FrameLocation | None = None
    depth: int = 0

    def base_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "timestamp": self.timestamp,
            "event_type": self.event_type.value,
            "thread_id": self.thread_id,
            "call_id": self.call_id,
            "parent_call_id": self.parent_call_id,
            "location": self.location.to_dict() if self.location else None,
            "depth": self.depth,
        }

    def to_dict(self) -> dict[str, Any]:
        return self.base_dict()


@dataclass(frozen=True, slots=True)
class SessionStartEvent(Event):
    entry_point: str = ""
    python_version: str = ""
    argv: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update(
            entry_point=self.entry_point,
            python_version=self.python_version,
            argv=list(self.argv),
        )
        return data


@dataclass(frozen=True, slots=True)
class SessionEndEvent(Event):
    duration_seconds: float = 0.0
    total_events: int = 0
    exit_status: str = "ok"  # "ok" or "error"

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update(
            duration_seconds=self.duration_seconds,
            total_events=self.total_events,
            exit_status=self.exit_status,
        )
        return data


@dataclass(frozen=True, slots=True)
class CallEvent(Event):
    args: tuple[VariableSnapshot, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data["args"] = [a.to_dict() for a in self.args]
        return data


@dataclass(frozen=True, slots=True)
class ReturnEvent(Event):
    return_value_repr: str = ""
    return_type_name: str = ""
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update(
            return_value_repr=self.return_value_repr,
            return_type_name=self.return_type_name,
            duration_seconds=self.duration_seconds,
        )
        return data


@dataclass(frozen=True, slots=True)
class LineEvent(Event):
    source_line: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data["source_line"] = self.source_line
        return data


@dataclass(frozen=True, slots=True)
class VariableChangeEvent(Event):
    variable: VariableSnapshot | None = None
    previous_value_repr: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update(
            variable=self.variable.to_dict() if self.variable else None,
            previous_value_repr=self.previous_value_repr,
        )
        return data


@dataclass(frozen=True, slots=True)
class ExceptionEvent(Event):
    exception_type: str = ""
    exception_message: str = ""
    traceback_text: str = ""
    handled: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update(
            exception_type=self.exception_type,
            exception_message=self.exception_message,
            traceback_text=self.traceback_text,
            handled=self.handled,
        )
        return data


@dataclass(frozen=True, slots=True)
class MemorySampleEvent(Event):
    current_bytes: int = 0
    peak_bytes: int = 0
    object_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update(
            current_bytes=self.current_bytes,
            peak_bytes=self.peak_bytes,
            object_count=self.object_count,
        )
        return data


_EVENT_TYPE_MAP: dict[str, type[Event]] = {
    EventType.SESSION_START.value: SessionStartEvent,
    EventType.SESSION_END.value: SessionEndEvent,
    EventType.CALL.value: CallEvent,
    EventType.RETURN.value: ReturnEvent,
    EventType.LINE.value: LineEvent,
    EventType.VARIABLE_CHANGE.value: VariableChangeEvent,
    EventType.EXCEPTION.value: ExceptionEvent,
    EventType.MEMORY_SAMPLE.value: MemorySampleEvent,
}


def event_from_dict(data: dict[str, Any]) -> Event:
    """Reconstruct a concrete Event subclass from its serialized dict form.

    This is the single deserialization entry point used by both the JSON and
    SQLite storage backends, so adding a new event type only requires
    updating `_EVENT_TYPE_MAP` once.
    """
    event_type = data["event_type"]
    cls = _EVENT_TYPE_MAP.get(event_type)
    if cls is None:
        raise ValueError(f"Unknown event_type: {event_type!r}")

    location_data = data.get("location")
    location = FrameLocation.from_dict(location_data) if location_data else None

    common = {
        "seq": data["seq"],
        "timestamp": data["timestamp"],
        "event_type": EventType(event_type),
        "thread_id": data["thread_id"],
        "call_id": data.get("call_id"),
        "parent_call_id": data.get("parent_call_id"),
        "location": location,
        "depth": data.get("depth", 0),
    }

    if cls is SessionStartEvent:
        return SessionStartEvent(
            **common,
            entry_point=data.get("entry_point", ""),
            python_version=data.get("python_version", ""),
            argv=tuple(data.get("argv", [])),
        )
    if cls is SessionEndEvent:
        return SessionEndEvent(
            **common,
            duration_seconds=data.get("duration_seconds", 0.0),
            total_events=data.get("total_events", 0),
            exit_status=data.get("exit_status", "ok"),
        )
    if cls is CallEvent:
        args = tuple(VariableSnapshot.from_dict(a) for a in data.get("args", []))
        return CallEvent(**common, args=args)
    if cls is ReturnEvent:
        return ReturnEvent(
            **common,
            return_value_repr=data.get("return_value_repr", ""),
            return_type_name=data.get("return_type_name", ""),
            duration_seconds=data.get("duration_seconds", 0.0),
        )
    if cls is LineEvent:
        return LineEvent(**common, source_line=data.get("source_line", ""))
    if cls is VariableChangeEvent:
        var_data = data.get("variable")
        variable = VariableSnapshot.from_dict(var_data) if var_data else None
        return VariableChangeEvent(
            **common,
            variable=variable,
            previous_value_repr=data.get("previous_value_repr"),
        )
    if cls is ExceptionEvent:
        return ExceptionEvent(
            **common,
            exception_type=data.get("exception_type", ""),
            exception_message=data.get("exception_message", ""),
            traceback_text=data.get("traceback_text", ""),
            handled=data.get("handled", False),
        )
    if cls is MemorySampleEvent:
        return MemorySampleEvent(
            **common,
            current_bytes=data.get("current_bytes", 0),
            peak_bytes=data.get("peak_bytes", 0),
            object_count=data.get("object_count", 0),
        )

    raise ValueError(f"Unhandled event class: {cls}")  # pragma: no cover - defensive
