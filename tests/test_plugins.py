"""Tests for statelens.plugins — plugin base classes and registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from statelens.exceptions import PluginError
from statelens.plugins.base import EventProcessor, Exporter
from statelens.plugins.exporters import ChromeTraceExporter, CSVExporter
from statelens.plugins.registry import PluginRegistry
from statelens.session import record_script


class DummyExporter(Exporter):
    name = "dummy"
    output_extension = "dummy"

    def export(self, events: list, metadata) -> bytes:  # type: ignore[no-untyped-def]
        return f"{len(events)} events".encode()


class DummyProcessor(EventProcessor):
    name = "dummy-processor"

    def process_session(self, events: list, metadata):  # type: ignore[no-untyped-def]
        return events, {"count": len(events)}


class NotAPlugin:
    """Doesn't inherit from any recognized plugin base class."""

    name = "invalid"


def test_registry_register_exporter() -> None:
    registry = PluginRegistry()
    registry.register(DummyExporter())
    assert "dummy" in registry.exporters


def test_registry_register_event_processor() -> None:
    registry = PluginRegistry()
    registry.register(DummyProcessor())
    assert "dummy-processor" in registry.event_processors


def test_registry_register_invalid_plugin_raises() -> None:
    registry = PluginRegistry()
    with pytest.raises(PluginError):
        registry.register(NotAPlugin())  # type: ignore[arg-type]


def test_registry_all_plugins_combines_all_types() -> None:
    registry = PluginRegistry()
    registry.register(DummyExporter())
    registry.register(DummyProcessor())
    all_plugins = registry.all_plugins()
    assert len(all_plugins) == 2


def test_csv_exporter_produces_valid_csv(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    exporter = CSVExporter()
    output = exporter.export(result.events, result.metadata)
    assert isinstance(output, bytes)
    text = output.decode("utf-8")
    lines = text.strip().split("\n")
    assert lines[0].startswith("seq,timestamp,event_type")
    assert len(lines) == len(result.events) + 1  # +1 for header


def test_chrome_trace_exporter_produces_valid_json(sample_script: Path) -> None:
    import json

    result = record_script(str(sample_script))
    exporter = ChromeTraceExporter()
    output = exporter.export(result.events, result.metadata)
    payload = json.loads(output)
    assert "traceEvents" in payload
    assert len(payload["traceEvents"]) > 0
    # Every begin event should have a matching end (call/return balanced).
    begins = [e for e in payload["traceEvents"] if e["ph"] == "B"]
    ends = [e for e in payload["traceEvents"] if e["ph"] == "E"]
    assert len(begins) == len(ends)


def test_dummy_processor_process_session(sample_script: Path) -> None:
    result = record_script(str(sample_script))
    processor = DummyProcessor()
    _events, extra = processor.process_session(result.events, result.metadata)
    assert extra["count"] == len(result.events)


def test_event_processor_default_on_event_passthrough() -> None:
    processor = DummyProcessor()
    from statelens.events import EventType, LineEvent

    event = LineEvent(
        seq=1, timestamp=0.0, event_type=EventType.LINE, thread_id=1, source_line="x = 1"
    )
    assert processor.on_event(event) is event
