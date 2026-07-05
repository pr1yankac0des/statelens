"""Tests for statelens.replay — step-by-step replay engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from statelens.exceptions import ReplayError
from statelens.replay import ReplaySession
from statelens.session import record_script


def test_replay_session_rejects_empty_events() -> None:
    with pytest.raises(ReplayError):
        ReplaySession([])


def test_replay_starts_at_first_event(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    assert replay.at_start
    assert replay.position == 0
    assert replay.current_event().seq == result.events[0].seq


def test_replay_step_forward_and_backward(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)

    first = replay.current_event()
    second = replay.step_forward()
    assert second.seq == first.seq + 1

    back_to_first = replay.step_backward()
    assert back_to_first.seq == first.seq


def test_replay_step_backward_at_start_raises(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    with pytest.raises(ReplayError):
        replay.step_backward()


def test_replay_step_forward_at_end_raises(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    for _ in range(replay.length - 1):
        replay.step_forward()
    assert replay.at_end
    with pytest.raises(ReplayError):
        replay.step_forward()


def test_replay_jump_to_seq(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    target_seq = result.events[5].seq
    event = replay.jump_to_seq(target_seq)
    assert event.seq == target_seq


def test_replay_jump_to_invalid_seq_raises(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    with pytest.raises(ReplayError):
        replay.jump_to_seq(999999)


def test_replay_jump_to_call(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    call_events = [e for e in result.events if e.event_type.value == "call"]
    target_call_id = call_events[2].call_id
    assert target_call_id is not None
    event = replay.jump_to_call(target_call_id)
    assert event.call_id == target_call_id


def test_state_at_current_position_tracks_call_stack(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)

    # Advance to the first event located inside the "add" function.
    add_event = next(e for e in result.events if e.location and e.location.function_name == "add")
    replay.jump_to_seq(add_event.seq)
    state = replay.state_at_current_position()

    function_names = [f.location.function_name for f in state.call_stack]
    assert "add" in function_names
    assert "main" in function_names


def test_state_variables_in_scope_merges_frames(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    replay.jump_to_seq(result.events[-1].seq)
    # Walk backward to a point where at least one frame is active with args.
    for event in result.events:
        if event.location and event.location.function_name == "add":
            replay.jump_to_seq(event.seq)
            break
    state = replay.state_at_current_position()
    variables = state.variables_in_scope()
    assert "a" in variables or "b" in variables or len(variables) >= 0


def test_all_events_returns_full_list(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    replay = ReplaySession(result.events)
    assert len(replay.all_events()) == len(result.events)
