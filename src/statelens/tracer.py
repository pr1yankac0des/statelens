"""Core tracing engine.

StateLens hooks into CPython's frame evaluation via `sys.settrace`, which
delivers `call`, `line`, `return`, and `exception` events for every frame
executed while tracing is active. This module turns those low-level frame
events into the structured `Event` objects defined in `statelens.events`.

Design decisions:
    * We trace by default only frames belonging to the user's own code (the
      entry-point module and anything under its package), controlled by
      `TraceConfig.include_paths` / `exclude_stdlib`. Tracing the whole
      standard library and every installed dependency would be enormously
      slow and would bury the developer in irrelevant noise.
    * Variable tracking is diff-based: on every `line` event we compare the
      current frame's locals against the last snapshot taken for that call,
      and only emit `VariableChangeEvent`s for names whose repr actually
      changed. This keeps event volume proportional to how much a program's
      state actually changes, not to how many lines execute.
    * A monotonically increasing `call_id` is assigned per function
      invocation (not per function definition), so recursive calls and
      repeated calls to the same function each get their own identity in the
      timeline and call tree.
    * Line tracing, memory sampling, and variable tracking are each
      independently toggleable, because full line-level tracing has real
      overhead and some users will want function-level tracing only.
"""

from __future__ import annotations

import linecache
import sys
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType, TracebackType
from typing import Literal

from statelens.events import (
    CallEvent,
    Event,
    EventType,
    ExceptionEvent,
    FrameLocation,
    LineEvent,
    MemorySampleEvent,
    ReturnEvent,
    VariableChangeEvent,
    VariableSnapshot,
    safe_repr,
    safe_type_name,
)
from statelens.memory import MemoryProfiler


@dataclass(slots=True)
class TraceConfig:
    """Controls what the tracer records and how aggressively."""

    trace_lines: bool = True
    trace_variables: bool = True
    trace_memory: bool = True
    memory_sample_interval: int = 50  # sample memory every N line events
    include_paths: tuple[str, ...] = ()  # if set, only trace files under these paths
    exclude_stdlib: bool = True
    max_repr_length: int = 200
    max_events: int | None = 200_000  # safety valve against runaway recording


@dataclass(slots=True)
class _CallFrame:
    """Internal bookkeeping for one active function invocation."""

    call_id: int
    parent_call_id: int | None
    depth: int
    start_time: float
    last_locals: dict[str, str] = field(default_factory=dict)


class Tracer:
    """Records the execution of a Python program as a sequence of Events.

    Usage:
        tracer = Tracer(config=TraceConfig())
        with tracer.trace():
            run_user_program()
        events = tracer.events
    """

    def __init__(self, config: TraceConfig | None = None) -> None:
        self.config = config or TraceConfig()
        self._events: list[Event] = []
        self._seq = 0
        self._next_call_id = 0
        self._call_stack: dict[int, list[_CallFrame]] = {}  # thread_id -> stack
        self._memory = MemoryProfiler()
        self._line_events_since_sample = 0
        self._stdlib_dir = str(Path(sys.prefix) / "lib")
        self._active = False
        self._old_trace: object | None = None
        self._old_thread_trace: object | None = None
        # Per-instance cache: whether to trace a given filename is a function
        # of this tracer's config, so the cache must not be shared across
        # Tracer instances (which may have different include_paths/etc).
        self._file_trace_cache: dict[str, bool] = {}

    @property
    def events(self) -> list[Event]:
        return self._events

    # -- lifecycle -----------------------------------------------------

    def trace(self) -> _TraceContext:
        """Return a context manager that activates tracing for its duration."""
        return _TraceContext(self)

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        if self.config.trace_memory:
            self._memory.start()
        self._old_trace = sys.gettrace()
        sys.settrace(self._trace_dispatch)  # type: ignore[arg-type]
        threading.settrace(self._trace_dispatch)  # type: ignore[arg-type]

    def stop(self) -> None:
        if not self._active:
            return
        sys.settrace(self._old_trace)  # type: ignore[arg-type]
        threading.settrace(None)
        if self.config.trace_memory:
            self._memory.stop()
        self._active = False

    # -- event emission --------------------------------------------------

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _should_stop_recording(self) -> bool:
        max_events = self.config.max_events
        return max_events is not None and len(self._events) >= max_events

    def _emit(self, event: Event) -> None:
        if self._should_stop_recording():
            return
        self._events.append(event)

    def _should_trace_file(self, filename: str) -> bool:
        if self.config.exclude_stdlib and filename.startswith(self._stdlib_dir):
            return False
        if "site-packages" in filename or "dist-packages" in filename:
            return False
        if filename.startswith("<"):  # e.g. <frozen importlib>, <string>
            return False
        if self.config.include_paths:
            return any(filename.startswith(p) for p in self.config.include_paths)
        return True

    def _make_location(self, frame: FrameType) -> FrameLocation:
        code = frame.f_code
        module_name = frame.f_globals.get("__name__", "")
        return FrameLocation(
            filename=code.co_filename,
            function_name=code.co_qualname if hasattr(code, "co_qualname") else code.co_name,
            lineno=frame.f_lineno,
            module_name=module_name,
        )

    def _capture_args(self, frame: FrameType) -> tuple[VariableSnapshot, ...]:
        code = frame.f_code
        arg_names = code.co_varnames[: code.co_argcount]
        snapshots = []
        for name in arg_names:
            if name in frame.f_locals:
                snapshots.append(VariableSnapshot.capture(name, frame.f_locals[name]))
        return tuple(snapshots)

    def _diff_variables(
        self, call_frame: _CallFrame, frame: FrameType, location: FrameLocation, thread_id: int
    ) -> None:
        current_locals = frame.f_locals
        for name, value in current_locals.items():
            if name.startswith("__") and name.endswith("__"):
                continue
            new_repr = safe_repr(value)
            old_repr = call_frame.last_locals.get(name)
            if old_repr == new_repr:
                continue
            call_frame.last_locals[name] = new_repr
            snapshot = VariableSnapshot(
                name=name, value_repr=new_repr, type_name=safe_type_name(value)
            )
            self._emit(
                VariableChangeEvent(
                    seq=self._next_seq(),
                    timestamp=time.perf_counter(),
                    event_type=EventType.VARIABLE_CHANGE,
                    thread_id=thread_id,
                    call_id=call_frame.call_id,
                    parent_call_id=call_frame.parent_call_id,
                    location=location,
                    depth=call_frame.depth,
                    variable=snapshot,
                    previous_value_repr=old_repr,
                )
            )

    def _maybe_sample_memory(
        self, call_frame: _CallFrame, location: FrameLocation, thread_id: int
    ) -> None:
        if not self.config.trace_memory:
            return
        self._line_events_since_sample += 1
        if self._line_events_since_sample < self.config.memory_sample_interval:
            return
        self._line_events_since_sample = 0
        sample = self._memory.sample()
        self._emit(
            MemorySampleEvent(
                seq=self._next_seq(),
                timestamp=time.perf_counter(),
                event_type=EventType.MEMORY_SAMPLE,
                thread_id=thread_id,
                call_id=call_frame.call_id,
                parent_call_id=call_frame.parent_call_id,
                location=location,
                depth=call_frame.depth,
                current_bytes=sample.current_bytes,
                peak_bytes=sample.peak_bytes,
                object_count=sample.object_count,
            )
        )

    # -- sys.settrace dispatch -------------------------------------------

    def _trace_dispatch(
        self, frame: FrameType, event: str, arg: object
    ) -> Callable[[FrameType, str, object], object] | None:
        filename = frame.f_code.co_filename
        if not self._should_should_trace_cached(filename):
            return None

        thread_id = threading.get_ident()
        stack = self._call_stack.setdefault(thread_id, [])

        if event == "call":
            self._on_call(frame, thread_id, stack)
            return self._trace_dispatch
        if event == "line":
            self._on_line(frame, thread_id, stack)
            return self._trace_dispatch
        if event == "return":
            self._on_return(frame, arg, thread_id, stack)
            return self._trace_dispatch
        if event == "exception":
            self._on_exception(frame, arg, thread_id, stack)
            return self._trace_dispatch
        return self._trace_dispatch

    def _should_should_trace_cached(self, filename: str) -> bool:
        cached = self._file_trace_cache.get(filename)
        if cached is None:
            cached = self._should_trace_file(filename)
            self._file_trace_cache[filename] = cached
        return cached

    def _on_call(self, frame: FrameType, thread_id: int, stack: list[_CallFrame]) -> None:
        parent_call_id = stack[-1].call_id if stack else None
        depth = stack[-1].depth + 1 if stack else 0
        call_id = self._next_call_id
        self._next_call_id += 1

        call_frame = _CallFrame(
            call_id=call_id,
            parent_call_id=parent_call_id,
            depth=depth,
            start_time=time.perf_counter(),
        )
        stack.append(call_frame)

        location = self._make_location(frame)
        args = self._capture_args(frame)
        self._emit(
            CallEvent(
                seq=self._next_seq(),
                timestamp=call_frame.start_time,
                event_type=EventType.CALL,
                thread_id=thread_id,
                call_id=call_id,
                parent_call_id=parent_call_id,
                location=location,
                depth=depth,
                args=args,
            )
        )
        if self.config.trace_variables:
            for arg_snap in args:
                call_frame.last_locals[arg_snap.name] = arg_snap.value_repr

    def _on_line(self, frame: FrameType, thread_id: int, stack: list[_CallFrame]) -> None:
        if not stack:
            return
        call_frame = stack[-1]
        location = self._make_location(frame)

        if self.config.trace_lines:
            source_line = linecache.getline(location.filename, location.lineno).strip()
            self._emit(
                LineEvent(
                    seq=self._next_seq(),
                    timestamp=time.perf_counter(),
                    event_type=EventType.LINE,
                    thread_id=thread_id,
                    call_id=call_frame.call_id,
                    parent_call_id=call_frame.parent_call_id,
                    location=location,
                    depth=call_frame.depth,
                    source_line=source_line,
                )
            )

        if self.config.trace_variables:
            self._diff_variables(call_frame, frame, location, thread_id)

        self._maybe_sample_memory(call_frame, location, thread_id)

    def _on_return(
        self, frame: FrameType, arg: object, thread_id: int, stack: list[_CallFrame]
    ) -> None:
        if not stack:
            return
        call_frame = stack.pop()
        location = self._make_location(frame)
        duration = time.perf_counter() - call_frame.start_time
        self._emit(
            ReturnEvent(
                seq=self._next_seq(),
                timestamp=time.perf_counter(),
                event_type=EventType.RETURN,
                thread_id=thread_id,
                call_id=call_frame.call_id,
                parent_call_id=call_frame.parent_call_id,
                location=location,
                depth=call_frame.depth,
                return_value_repr=safe_repr(arg),
                return_type_name=safe_type_name(arg),
                duration_seconds=duration,
            )
        )

    def _on_exception(
        self, frame: FrameType, arg: object, thread_id: int, stack: list[_CallFrame]
    ) -> None:
        if not stack:
            return
        call_frame = stack[-1]
        location = self._make_location(frame)
        exc_type: type[BaseException]
        exc_value: BaseException | None
        exc_tb: TracebackType | None
        exc_type, exc_value, exc_tb = arg  # type: ignore[misc]
        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb, limit=20))
        self._emit(
            ExceptionEvent(
                seq=self._next_seq(),
                timestamp=time.perf_counter(),
                event_type=EventType.EXCEPTION,
                thread_id=thread_id,
                call_id=call_frame.call_id,
                parent_call_id=call_frame.parent_call_id,
                location=location,
                depth=call_frame.depth,
                exception_type=(
                    safe_type_name(exc_value) if exc_value is not None else str(exc_type)
                ),
                exception_message=str(exc_value) if exc_value is not None else "",
                traceback_text=tb_text,
                handled=False,
            )
        )


class _TraceContext:
    """Context manager returned by `Tracer.trace()`."""

    def __init__(self, tracer: Tracer) -> None:
        self._tracer = tracer

    def __enter__(self) -> Tracer:
        self._tracer.start()
        return self._tracer

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> Literal[False]:
        self._tracer.stop()
        return False  # never suppress exceptions
