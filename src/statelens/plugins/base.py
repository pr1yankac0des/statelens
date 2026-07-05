"""Plugin base classes.

StateLens's plugin architecture exists so third parties can extend the tool
without forking it. There are four extension points, mirroring the four
kinds of value StateLens itself provides:

    * `Exporter`       — turn a recorded session into some other format
                          (e.g. Chrome Trace Format, OpenTelemetry spans, CSV).
    * `Visualization`   — contribute a renderable component to the HTML report
                          (e.g. a flame graph, a custom chart).
    * `ReportSection`   — contribute an entire section to the HTML report
                          (e.g. a "security findings" panel).
    * `EventProcessor`  — observe or transform the event stream, either live
                          during tracing or as a post-processing pass over a
                          loaded session (e.g. redacting secrets, computing
                          derived metrics).

All plugin classes are intentionally small ABCs: a `name`/`version` for
identification and a single method to implement. This keeps the barrier to
writing a first plugin low.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from statelens.events import Event
from statelens.storage.base import SessionMetadata


class StateLensPlugin(ABC):  # noqa: B024
    """Common identity contract shared by every plugin type."""

    #: Unique, human-readable plugin name (used in --list-plugins output).
    name: str = "unnamed-plugin"
    #: Plugin version, independent of the StateLens version.
    version: str = "0.1.0"


class Exporter(StateLensPlugin):
    """Converts a recorded session into another file format."""

    #: File extension this exporter produces, e.g. "csv", "trace.json".
    output_extension: str = "out"

    @abstractmethod
    def export(self, events: list[Event], metadata: SessionMetadata) -> bytes:
        """Return the exported representation of the session as bytes."""


class Visualization(StateLensPlugin):
    """Contributes a single renderable component to the HTML report."""

    #: Where in the report this visualization should be inserted.
    slot: str = "custom"

    @abstractmethod
    def render(self, events: list[Event], metadata: SessionMetadata) -> str:
        """Return an HTML fragment (e.g. a <div>...</div>) for this visualization."""


class ReportSection(StateLensPlugin):
    """Contributes an entire top-level section/tab to the HTML report."""

    #: Human-readable label shown as the section/tab title.
    title: str = "Custom Section"

    @abstractmethod
    def render(self, events: list[Event], metadata: SessionMetadata) -> str:
        """Return the full HTML for this section's content."""


class EventProcessor(StateLensPlugin):
    """Observes or transforms events, either live or as post-processing."""

    def on_event(self, event: Event) -> Event | None:
        """Called once per event during live tracing (if registered as live).

        Return the (possibly modified) event, or `None` to drop it entirely.
        Default implementation passes events through unchanged.
        """
        return event

    def process_session(
        self, events: list[Event], metadata: SessionMetadata
    ) -> tuple[list[Event], dict[str, Any]]:
        """Post-process a complete, already-recorded session.

        Returns the (possibly modified) event list plus an arbitrary dict of
        derived data the plugin wants to expose to report generation (e.g.
        computed metrics). Default implementation is a no-op passthrough.
        """
        return events, {}
