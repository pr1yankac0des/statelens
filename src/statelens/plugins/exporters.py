"""Built-in exporter plugins shipped with StateLens.

These serve two purposes: they're immediately useful, and they act as a
reference implementation for anyone writing their own `Exporter` plugin.
"""

from __future__ import annotations

import csv
import io
import json

from statelens.events import Event
from statelens.plugins.base import Exporter
from statelens.storage.base import SessionMetadata


class CSVExporter(Exporter):
    """Exports the flat event list as CSV — convenient for spreadsheet analysis."""

    name = "csv"
    version = "0.1.0"
    output_extension = "csv"

    def export(self, events: list[Event], metadata: SessionMetadata) -> bytes:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["seq", "timestamp", "event_type", "call_id", "depth", "function_name", "detail"]
        )
        for event in events:
            location = event.location
            function_name = location.function_name if location else ""
            detail = _summarize(event)
            writer.writerow(
                [
                    event.seq,
                    f"{event.timestamp:.6f}",
                    event.event_type.value,
                    event.call_id,
                    event.depth,
                    function_name,
                    detail,
                ]
            )
        return buffer.getvalue().encode("utf-8")


class ChromeTraceExporter(Exporter):
    """Exports call/return events in Chrome's Trace Event Format.

    This lets recorded sessions be opened directly in `chrome://tracing` or
    Perfetto UI (ui.perfetto.dev) for a flame-graph style view, for free,
    without StateLens needing to implement its own flame graph renderer.
    """

    name = "chrome-trace"
    version = "0.1.0"
    output_extension = "trace.json"

    def export(self, events: list[Event], metadata: SessionMetadata) -> bytes:
        from statelens.events import CallEvent, EventType, ReturnEvent

        trace_events = []
        for event in events:
            if event.event_type == EventType.CALL and isinstance(event, CallEvent):
                trace_events.append(
                    {
                        "name": event.location.function_name if event.location else "?",
                        "cat": "function",
                        "ph": "B",  # begin
                        "ts": event.timestamp * 1_000_000,
                        "pid": 1,
                        "tid": event.thread_id,
                    }
                )
            elif event.event_type == EventType.RETURN and isinstance(event, ReturnEvent):
                trace_events.append(
                    {
                        "name": event.location.function_name if event.location else "?",
                        "cat": "function",
                        "ph": "E",  # end
                        "ts": event.timestamp * 1_000_000,
                        "pid": 1,
                        "tid": event.thread_id,
                    }
                )
        return json.dumps({"traceEvents": trace_events}, indent=2).encode("utf-8")


def _summarize(event: Event) -> str:
    """Best-effort single-line human summary of an event, for CSV output."""
    from statelens.events import (
        CallEvent,
        ExceptionEvent,
        LineEvent,
        ReturnEvent,
        VariableChangeEvent,
    )

    if isinstance(event, CallEvent):
        arg_str = ", ".join(f"{a.name}={a.value_repr}" for a in event.args)
        return f"call({arg_str})"
    if isinstance(event, ReturnEvent):
        return f"-> {event.return_value_repr}"
    if isinstance(event, LineEvent):
        return event.source_line
    if isinstance(event, VariableChangeEvent) and event.variable:
        return f"{event.variable.name} = {event.variable.value_repr}"
    if isinstance(event, ExceptionEvent):
        return f"{event.exception_type}: {event.exception_message}"
    return ""
