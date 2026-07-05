"""Memory profiling utilities.

StateLens samples process memory using `tracemalloc`, Python's built-in
memory tracker, rather than shelling out to OS-level tools. This keeps
StateLens dependency-free and portable across platforms, at the cost of only
tracking memory allocated through Python's allocator (which is the vast
majority of memory used by typical Python programs).
"""

from __future__ import annotations

import gc
import tracemalloc
from dataclasses import dataclass


@dataclass(slots=True)
class MemorySample:
    """A single point-in-time memory measurement."""

    current_bytes: int
    peak_bytes: int
    object_count: int


class MemoryProfiler:
    """Thin wrapper around `tracemalloc` with lazy start/stop semantics.

    Multiple StateLens components (the tracer, potentially plugins) may want
    memory sampling active at once. Rather than each one calling
    `tracemalloc.start()`/`stop()` directly and stepping on each other, this
    class reference-counts activations so tracemalloc is only stopped once
    every consumer is done with it.
    """

    _active_count: int = 0

    def __init__(self) -> None:
        self._started_by_us = False

    def start(self) -> None:
        if not tracemalloc.is_tracing():
            tracemalloc.start()
            self._started_by_us = True
        MemoryProfiler._active_count += 1

    def stop(self) -> None:
        MemoryProfiler._active_count = max(0, MemoryProfiler._active_count - 1)
        if MemoryProfiler._active_count == 0 and self._started_by_us:
            tracemalloc.stop()
            self._started_by_us = False

    def sample(self) -> MemorySample:
        """Take a memory snapshot. Safe to call even if tracing isn't active."""
        if not tracemalloc.is_tracing():
            return MemorySample(current_bytes=0, peak_bytes=0, object_count=0)
        current, peak = tracemalloc.get_traced_memory()
        object_count = len(gc.get_objects())
        return MemorySample(current_bytes=current, peak_bytes=peak, object_count=object_count)
