"""Tests for statelens.events — the core event data model."""

from __future__ import annotations

from statelens.events import (
    CallEvent,
    EventType,
    ExceptionEvent,
    FrameLocation,
    LineEvent,
    MemorySampleEvent,
    ReturnEvent,
    SessionEndEvent,
    SessionStartEvent,
    VariableChangeEvent,
    VariableSnapshot,
    event_from_dict,
    safe_repr,
    safe_type_name,
)


class Unrepresentable:
    def __repr__(self) -> str:
        raise RuntimeError("boom")


def test_safe_repr_handles_normal_values() -> None:
    assert safe_repr(42) == "42"
    assert safe_repr("hello") == "'hello'"
    assert safe_repr([1, 2, 3]) == "[1, 2, 3]"


def test_safe_repr_handles_raising_repr() -> None:
    # reprlib.Repr itself has a fallback for objects whose __repr__ raises
    # (it produces "<ClassName instance at 0x...>"), so safe_repr never
    # crashes even though our own except clause is a secondary safety net.
    result = safe_repr(Unrepresentable())
    assert "Unrepresentable" in result
    assert "instance at" in result


def test_safe_repr_truncates_long_strings() -> None:
    long_string = "x" * 10_000
    result = safe_repr(long_string)
    assert len(result) < 1000


def test_safe_type_name_builtin() -> None:
    assert safe_type_name(42) == "int"
    assert safe_type_name("hi") == "str"


def test_safe_type_name_custom_class() -> None:
    class MyClass:
        pass

    name = safe_type_name(MyClass())
    assert "MyClass" in name


def test_variable_snapshot_capture_and_roundtrip() -> None:
    snap = VariableSnapshot.capture("x", 42)
    assert snap.name == "x"
    assert snap.value_repr == "42"
    assert snap.type_name == "int"

    data = snap.to_dict()
    restored = VariableSnapshot.from_dict(data)
    assert restored == snap


def test_frame_location_roundtrip() -> None:
    loc = FrameLocation(filename="app.py", function_name="main", lineno=10, module_name="app")
    data = loc.to_dict()
    restored = FrameLocation.from_dict(data)
    assert restored == loc


def test_call_event_roundtrip() -> None:
    loc = FrameLocation(filename="app.py", function_name="add", lineno=2)
    args = (VariableSnapshot.capture("a", 1), VariableSnapshot.capture("b", 2))
    event = CallEvent(
        seq=1,
        timestamp=0.123,
        event_type=EventType.CALL,
        thread_id=1,
        call_id=0,
        parent_call_id=None,
        location=loc,
        depth=1,
        args=args,
    )
    restored = event_from_dict(event.to_dict())
    assert isinstance(restored, CallEvent)
    assert restored.args[0].name == "a"
    assert restored.location == loc


def test_return_event_roundtrip() -> None:
    event = ReturnEvent(
        seq=2,
        timestamp=0.2,
        event_type=EventType.RETURN,
        thread_id=1,
        call_id=0,
        return_value_repr="3",
        return_type_name="int",
        duration_seconds=0.001,
    )
    restored = event_from_dict(event.to_dict())
    assert isinstance(restored, ReturnEvent)
    assert restored.return_value_repr == "3"
    assert restored.duration_seconds == 0.001


def test_line_event_roundtrip() -> None:
    event = LineEvent(
        seq=3, timestamp=0.3, event_type=EventType.LINE, thread_id=1, source_line="x = 1"
    )
    restored = event_from_dict(event.to_dict())
    assert isinstance(restored, LineEvent)
    assert restored.source_line == "x = 1"


def test_variable_change_event_roundtrip() -> None:
    snap = VariableSnapshot.capture("x", 5)
    event = VariableChangeEvent(
        seq=4,
        timestamp=0.4,
        event_type=EventType.VARIABLE_CHANGE,
        thread_id=1,
        variable=snap,
        previous_value_repr="4",
    )
    restored = event_from_dict(event.to_dict())
    assert isinstance(restored, VariableChangeEvent)
    assert restored.variable is not None
    assert restored.variable.name == "x"
    assert restored.previous_value_repr == "4"


def test_exception_event_roundtrip() -> None:
    event = ExceptionEvent(
        seq=5,
        timestamp=0.5,
        event_type=EventType.EXCEPTION,
        thread_id=1,
        exception_type="ValueError",
        exception_message="bad value",
        traceback_text="Traceback...",
    )
    restored = event_from_dict(event.to_dict())
    assert isinstance(restored, ExceptionEvent)
    assert restored.exception_type == "ValueError"


def test_memory_sample_event_roundtrip() -> None:
    event = MemorySampleEvent(
        seq=6,
        timestamp=0.6,
        event_type=EventType.MEMORY_SAMPLE,
        thread_id=1,
        current_bytes=1000,
        peak_bytes=2000,
        object_count=50,
    )
    restored = event_from_dict(event.to_dict())
    assert isinstance(restored, MemorySampleEvent)
    assert restored.current_bytes == 1000
    assert restored.peak_bytes == 2000


def test_session_start_and_end_roundtrip() -> None:
    start = SessionStartEvent(
        seq=0,
        timestamp=0.0,
        event_type=EventType.SESSION_START,
        thread_id=0,
        entry_point="app.py",
        python_version="3.12.0",
        argv=("app.py", "--flag"),
    )
    restored_start = event_from_dict(start.to_dict())
    assert isinstance(restored_start, SessionStartEvent)
    assert restored_start.argv == ("app.py", "--flag")

    end = SessionEndEvent(
        seq=99,
        timestamp=1.0,
        event_type=EventType.SESSION_END,
        thread_id=0,
        duration_seconds=1.0,
        total_events=99,
        exit_status="ok",
    )
    restored_end = event_from_dict(end.to_dict())
    assert isinstance(restored_end, SessionEndEvent)
    assert restored_end.exit_status == "ok"


def test_event_from_dict_unknown_type_raises() -> None:
    import pytest

    with pytest.raises(ValueError, match="Unknown event_type"):
        event_from_dict({"event_type": "not_a_real_type", "seq": 1})


def test_events_are_frozen() -> None:
    import dataclasses

    import pytest

    event = LineEvent(
        seq=1, timestamp=0.0, event_type=EventType.LINE, thread_id=1, source_line="x = 1"
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        event.seq = 2  # type: ignore[misc]
