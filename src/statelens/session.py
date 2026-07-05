"""Session recording orchestration.

`Session` is the high-level API most users and the CLI interact with. It
wires together the `Tracer` (records events), `SessionMetadata` (describes
the run), and a `SessionStorage` backend (persists the result), so that
running and saving a trace is a single call instead of manual plumbing.
"""

from __future__ import annotations

import runpy
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from statelens.events import Event, EventType, SessionEndEvent, SessionStartEvent
from statelens.storage.base import SessionMetadata, SessionStorage
from statelens.tracer import TraceConfig, Tracer

STATELENS_VERSION = "0.1.0"


@dataclass(slots=True)
class SessionResult:
    """What you get back after recording a program's execution."""

    events: list[Event]
    metadata: SessionMetadata
    exception: BaseException | None = None

    @property
    def succeeded(self) -> bool:
        return self.exception is None


def record_script(
    script_path: str,
    argv: list[str] | None = None,
    config: TraceConfig | None = None,
) -> SessionResult:
    """Run a Python script under StateLens tracing and return the recording.

    The script is executed in-process via `runpy.run_path`, with
    `sys.argv` temporarily rewritten so the traced script sees the argv it
    would normally receive when run directly (e.g. `python app.py foo bar`).
    """
    script = Path(script_path).resolve()
    if not script.exists():
        raise FileNotFoundError(f"Script not found: {script_path!r}")

    argv = argv or []
    config = config or TraceConfig()
    if not config.include_paths:
        # Default to tracing only the script's own directory tree, so library
        # code the script imports isn't traced unless explicitly requested.
        config = TraceConfig(
            trace_lines=config.trace_lines,
            trace_variables=config.trace_variables,
            trace_memory=config.trace_memory,
            memory_sample_interval=config.memory_sample_interval,
            include_paths=(str(script.parent),),
            exclude_stdlib=config.exclude_stdlib,
            max_repr_length=config.max_repr_length,
            max_events=config.max_events,
        )

    tracer = Tracer(config=config)
    start_time = time.time()
    old_argv = sys.argv[:]
    sys.argv = [str(script), *argv]

    caught_exception: BaseException | None = None
    start_event = SessionStartEvent(
        seq=0,
        timestamp=time.perf_counter(),
        event_type=EventType.SESSION_START,
        thread_id=0,
        entry_point=str(script),
        python_version=sys.version,
        argv=tuple(sys.argv),
    )

    perf_start = time.perf_counter()
    try:
        with tracer.trace():
            tracer._events.append(start_event)
            try:
                runpy.run_path(str(script), run_name="__main__")
            except BaseException as exc:
                caught_exception = exc
    finally:
        sys.argv = old_argv

    duration = time.perf_counter() - perf_start
    end_event = SessionEndEvent(
        seq=0,
        timestamp=time.perf_counter(),
        event_type=EventType.SESSION_END,
        thread_id=0,
        duration_seconds=duration,
        total_events=len(tracer.events),
        exit_status="error" if caught_exception else "ok",
    )
    all_events = _renumber([*tracer.events, end_event])

    metadata = SessionMetadata(
        entry_point=str(script),
        created_at=start_time,
        duration_seconds=duration,
        total_events=len(all_events),
        exit_status=end_event.exit_status,
        statelens_version=STATELENS_VERSION,
    )

    return SessionResult(events=all_events, metadata=metadata, exception=caught_exception)


def _renumber(events: list[Event]) -> list[Event]:
    """Assign final, gap-free sequence numbers in recorded order.

    `SessionStartEvent`/`SessionEndEvent` are constructed with a placeholder
    `seq=0` before the tracer has finished, so this pass fixes up every
    event's `seq` field to reflect its true position in the timeline. Since
    `Event` is frozen, we rebuild each event via `dataclasses.replace`.
    """
    from dataclasses import replace

    renumbered: list[Event] = []
    for i, event in enumerate(events, start=1):
        renumbered.append(replace(event, seq=i))
    return renumbered


def save_session(result: SessionResult, storage: SessionStorage) -> None:
    """Persist a `SessionResult` using the given storage backend."""
    storage.save(result.events, result.metadata)


def load_session(storage: SessionStorage) -> tuple[list[Event], SessionMetadata]:
    """Load a previously recorded session from the given storage backend."""
    return storage.load()
