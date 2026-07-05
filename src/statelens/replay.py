"""Replay engine.

`ReplaySession` lets a developer move through a recorded session step by
step (forward, backward, or jump to an arbitrary sequence number) and, at
every point, ask "what did the program's state look like right now?" This is
the "time machine" half of StateLens's value proposition — the tracer
records history, the replay engine lets you travel through it.

Design decision: rather than re-executing anything, replay works purely by
scanning the already-recorded event list and reconstructing a `ProgramState`
snapshot at the requested position. This keeps replay deterministic, fast,
and safe (no risk of side effects from re-running arbitrary code).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from statelens.events import (
    CallEvent,
    Event,
    EventType,
    ExceptionEvent,
    FrameLocation,
    ReturnEvent,
    VariableChangeEvent,
    VariableSnapshot,
)
from statelens.exceptions import ReplayError


@dataclass(slots=True)
class FrameState:
    """The reconstructed state of one active call frame at a point in time."""

    call_id: int
    location: FrameLocation
    variables: dict[str, VariableSnapshot] = field(default_factory=dict)


@dataclass(slots=True)
class ProgramState:
    """A full reconstruction of the program's state at one point in its execution."""

    seq: int
    current_event: Event
    call_stack: list[FrameState]
    last_exception: ExceptionEvent | None = None

    @property
    def current_location(self) -> FrameLocation | None:
        return self.call_stack[-1].location if self.call_stack else None

    def variables_in_scope(self) -> dict[str, VariableSnapshot]:
        """All variables visible at this point, innermost frame's values winning."""
        merged: dict[str, VariableSnapshot] = {}
        for frame in self.call_stack:
            merged.update(frame.variables)
        return merged


class ReplaySession:
    """Step through a recorded session's events, one position at a time."""

    def __init__(self, events: list[Event]) -> None:
        if not events:
            raise ReplayError("Cannot replay an empty session (no events recorded).")
        self._events = sorted(events, key=lambda e: e.seq)
        self._position = 0  # index into self._events

    @property
    def length(self) -> int:
        return len(self._events)

    @property
    def position(self) -> int:
        return self._position

    @property
    def at_start(self) -> bool:
        return self._position == 0

    @property
    def at_end(self) -> bool:
        return self._position >= len(self._events) - 1

    def current_event(self) -> Event:
        return self._events[self._position]

    def step_forward(self) -> Event:
        if self.at_end:
            raise ReplayError("Already at the end of the recorded session.")
        self._position += 1
        return self.current_event()

    def step_backward(self) -> Event:
        if self.at_start:
            raise ReplayError("Already at the start of the recorded session.")
        self._position -= 1
        return self.current_event()

    def jump_to_seq(self, seq: int) -> Event:
        for i, event in enumerate(self._events):
            if event.seq == seq:
                self._position = i
                return event
        raise ReplayError(f"No event found with seq={seq}")

    def jump_to_call(self, call_id: int) -> Event:
        for i, event in enumerate(self._events):
            if event.event_type == EventType.CALL and event.call_id == call_id:
                self._position = i
                return event
        raise ReplayError(f"No call event found with call_id={call_id}")

    def state_at_current_position(self) -> ProgramState:
        """Reconstruct full program state as of the current replay position.

        Scans from the beginning up to (and including) the current position,
        maintaining a per-frame variable table as CALL/RETURN/VARIABLE_CHANGE
        events are replayed. This is O(position) per call; for very large
        sessions where this becomes a bottleneck, a future optimization could
        cache snapshots at fixed intervals (similar to video keyframes).
        """
        stack: list[FrameState] = []
        last_exception: ExceptionEvent | None = None

        for event in self._events[: self._position + 1]:
            if event.event_type == EventType.CALL and isinstance(event, CallEvent):
                assert event.call_id is not None and event.location is not None
                frame = FrameState(call_id=event.call_id, location=event.location)
                for arg in event.args:
                    frame.variables[arg.name] = arg
                stack.append(frame)
            elif event.event_type == EventType.RETURN and isinstance(event, ReturnEvent):
                if stack:
                    stack.pop()
            elif event.event_type == EventType.VARIABLE_CHANGE and isinstance(
                event, VariableChangeEvent
            ):
                if stack and event.variable is not None:
                    stack[-1].variables[event.variable.name] = event.variable
            elif event.event_type == EventType.EXCEPTION and isinstance(event, ExceptionEvent):
                last_exception = event

        return ProgramState(
            seq=self.current_event().seq,
            current_event=self.current_event(),
            call_stack=stack,
            last_exception=last_exception,
        )

    def all_events(self) -> list[Event]:
        return list(self._events)
