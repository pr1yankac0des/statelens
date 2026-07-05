"""Tests for statelens.tracer — the core tracing engine."""

from __future__ import annotations

from pathlib import Path

from statelens.events import (
    CallEvent,
    EventType,
    ExceptionEvent,
    ReturnEvent,
    VariableChangeEvent,
)
from statelens.session import record_script
from statelens.tracer import TraceConfig, Tracer


def test_tracer_records_function_calls(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    assert result.succeeded

    call_events = [e for e in result.events if isinstance(e, CallEvent)]
    function_names = {e.location.function_name for e in call_events if e.location}
    assert "main" in function_names
    assert "compute" in function_names
    assert "add" in function_names


def test_tracer_records_returns_matching_calls(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    calls = [e for e in result.events if isinstance(e, CallEvent)]
    returns = [e for e in result.events if isinstance(e, ReturnEvent)]
    assert len(calls) == len(returns)

    call_ids = {e.call_id for e in calls}
    return_ids = {e.call_id for e in returns}
    assert call_ids == return_ids


def test_tracer_records_add_called_three_times(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    add_calls = [
        e
        for e in result.events
        if isinstance(e, CallEvent) and e.location and e.location.function_name == "add"
    ]
    assert len(add_calls) == 3


def test_tracer_captures_call_arguments(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    add_calls = [
        e
        for e in result.events
        if isinstance(e, CallEvent) and e.location and e.location.function_name == "add"
    ]
    first_call = add_calls[0]
    arg_names = {a.name for a in first_call.args}
    assert arg_names == {"a", "b"}


def test_tracer_captures_return_values(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    add_returns = [
        e
        for e in result.events
        if isinstance(e, ReturnEvent) and e.location and e.location.function_name == "add"
    ]
    assert len(add_returns) == 3
    return_values = {r.return_value_repr for r in add_returns}
    assert return_values == {"0", "2", "4"}


def test_tracer_tracks_variable_changes(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    var_changes = [e for e in result.events if isinstance(e, VariableChangeEvent)]
    names = {v.variable.name for v in var_changes if v.variable}
    assert "result" in names
    assert "values" in names


def test_tracer_can_disable_line_tracing(sample_script: Path) -> None:
    config = TraceConfig(trace_lines=False, include_paths=(str(sample_script.parent),))
    result = record_script(str(sample_script), config=config)
    line_events = [e for e in result.events if e.event_type == EventType.LINE]
    assert len(line_events) == 0
    # Calls should still be recorded even with line tracing off.
    call_events = [e for e in result.events if e.event_type == EventType.CALL]
    assert len(call_events) > 0


def test_tracer_can_disable_variable_tracking(sample_script: Path) -> None:
    config = TraceConfig(trace_variables=False, include_paths=(str(sample_script.parent),))
    result = record_script(str(sample_script), config=config)
    var_changes = [e for e in result.events if e.event_type == EventType.VARIABLE_CHANGE]
    assert len(var_changes) == 0


def test_tracer_records_exceptions(crashing_script: Path) -> None:
    result = record_script(str(crashing_script))
    assert not result.succeeded
    assert isinstance(result.exception, ZeroDivisionError)

    exception_events = [e for e in result.events if isinstance(e, ExceptionEvent)]
    assert len(exception_events) > 0
    assert any("ZeroDivisionError" in e.exception_type for e in exception_events)


def test_tracer_respects_max_events(sample_script: Path) -> None:
    config = TraceConfig(max_events=5, include_paths=(str(sample_script.parent),))
    result = record_script(str(sample_script), config=config)
    # The cap bounds events emitted *during* tracing; SessionEndEvent is
    # appended afterward regardless, so the total may be one event over.
    assert len(result.events) <= 6


def test_tracer_events_are_sequential(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    seqs = [e.seq for e in result.events]
    assert seqs == sorted(seqs)
    assert seqs == list(range(1, len(seqs) + 1))


def test_tracer_excludes_stdlib_by_default(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    for event in result.events:
        if event.location:
            assert "site-packages" not in event.location.filename


def test_tracer_direct_usage_as_context_manager() -> None:
    tracer = Tracer(config=TraceConfig(include_paths=(__file__,)))

    def local_fn(x: int) -> int:
        y = x * 2
        return y

    with tracer.trace():
        local_fn(5)

    call_events = [e for e in tracer.events if isinstance(e, CallEvent)]
    assert any(e.location and e.location.function_name.endswith("local_fn") for e in call_events)
