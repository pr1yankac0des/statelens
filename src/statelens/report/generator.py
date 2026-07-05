"""Generates a self-contained, interactive HTML report from a recorded session.

Design decision: the report is a single HTML file with all CSS/JS inlined and
all session data embedded as a JSON blob in a `<script type="application/json">`
tag. This means a report can be opened by double-clicking it, emailed as an
attachment, or dropped into a CI artifact store, with zero server and zero
external network dependency — a deliberate trade-off against a fancier build
pipeline, in favor of maximum portability.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from statelens.events import Event, EventType
from statelens.exceptions import ReportGenerationError
from statelens.plugins.base import ReportSection, Visualization
from statelens.storage.base import SessionMetadata
from statelens.timeline import build_call_tree

_TEMPLATE_DIR = Path(__file__).parent / "templates"


def generate_report(
    events: list[Event],
    metadata: SessionMetadata,
    output_path: str,
    *,
    report_sections: list[ReportSection] | None = None,
    visualizations: list[Visualization] | None = None,
) -> Path:
    """Render `events`/`metadata` into a single interactive HTML file.

    Returns the path the report was written to. Third-party `ReportSection`
    and `Visualization` plugins are rendered into extension slots in the
    template, so a plugin's HTML fragment ends up alongside the built-in
    timeline/tree/inspector views without the core template needing to know
    anything about the plugin beforehand.
    """
    if not _TEMPLATE_DIR.exists():
        raise ReportGenerationError(f"Template directory missing: {_TEMPLATE_DIR}")

    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape=select_autoescape(["html"]),
    )

    timeline = build_call_tree(events)
    session_data = _build_session_payload(events, metadata, timeline)

    custom_sections_html = ""
    for section in report_sections or []:
        try:
            custom_sections_html += (
                f'<section class="sl-custom-section" data-plugin="{section.name}">'
                f"<h2>{section.title}</h2>{section.render(events, metadata)}</section>"
            )
        except Exception as exc:
            custom_sections_html += (
                f'<section class="sl-custom-section sl-plugin-error">'
                f"Plugin '{section.name}' failed to render: {exc}</section>"
            )

    custom_visualizations_html = ""
    for viz in visualizations or []:
        try:
            custom_visualizations_html += (
                f'<div class="sl-custom-viz" data-plugin="{viz.name}" data-slot="{viz.slot}">'
                f"{viz.render(events, metadata)}</div>"
            )
        except Exception as exc:
            custom_visualizations_html += (
                f'<div class="sl-custom-viz sl-plugin-error">'
                f"Plugin '{viz.name}' failed to render: {exc}</div>"
            )

    try:
        template = env.get_template("report.html")
        css = (_TEMPLATE_DIR / "report.css").read_text(encoding="utf-8")
        js = (_TEMPLATE_DIR / "report.js").read_text(encoding="utf-8")
    except Exception as exc:
        raise ReportGenerationError(f"Failed to load report templates: {exc}") from exc

    html = template.render(
        session_json=_html_safe_json(session_data),
        inline_css=css,
        inline_js=js,
        entry_point=metadata.entry_point,
        custom_sections_html=custom_sections_html,
        custom_visualizations_html=custom_visualizations_html,
        statelens_version=metadata.statelens_version,
    )

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        out_path.write_text(html, encoding="utf-8")
    except OSError as exc:
        raise ReportGenerationError(f"Failed to write report to {output_path!r}: {exc}") from exc

    return out_path


def _html_safe_json(data: dict[str, Any]) -> str:
    """Serialize `data` to JSON, safe for direct embedding inside a <script> tag.

    A traced program's variables can hold arbitrary strings — including,
    in principle, the literal text "</script>" (e.g. captured user input,
    file contents, or environment variables). Because HTML parsing looks for
    that byte sequence regardless of JS/JSON string quoting, embedding raw
    `json.dumps()` output could let such a value prematurely close the
    script tag when the report is opened, corrupting the page or in the
    worst case allowing injected markup to run. Escaping "<" as "\\u003c"
    neutralizes that without affecting `JSON.parse()`, which resolves the
    escape back to a literal "<" like any other \\uXXXX escape.
    """
    return json.dumps(data).replace("<", "\\u003c")


def _build_session_payload(
    events: list[Event], metadata: SessionMetadata, timeline: Any
) -> dict[str, Any]:
    """Build the JSON-serializable payload embedded into the report HTML.

    This is intentionally a plain dict (not reusing `Event.to_dict()` output
    verbatim everywhere) so the report's JavaScript gets a purpose-built,
    denormalized shape optimized for rendering rather than round-tripping.
    """
    exceptions = [e.to_dict() for e in events if e.event_type == EventType.EXCEPTION]
    memory_samples = [e.to_dict() for e in events if e.event_type == EventType.MEMORY_SAMPLE]

    return {
        "metadata": metadata.to_dict(),
        "events": [e.to_dict() for e in events],
        "call_tree": [node.to_dict() for node in timeline.roots],
        "exceptions": exceptions,
        "memory_samples": memory_samples,
        "stats": {
            "total_events": len(events),
            "total_calls": sum(1 for e in events if e.event_type == EventType.CALL),
            "total_exceptions": len(exceptions),
            "total_duration": timeline.total_duration(),
        },
    }
