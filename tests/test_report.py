"""Tests for statelens.report — HTML report generation.

Includes regression tests for a bug where the report's own CSS/JS/embedded
JSON were passed through Jinja2's autoescaping unmarked, corrupting them
(HTML entities like &gt; and &quot; inside <style>/<script> tags aren't
decoded by browsers, so the corrupted CSS/JS silently failed to parse).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from statelens.report.generator import generate_report
from statelens.session import record_script


def test_generate_report_creates_file(sample_script: Path, tmp_path: Path) -> None:
    result = record_script(str(sample_script))
    output = tmp_path / "report.html"
    path = generate_report(result.events, result.metadata, str(output))
    assert path.exists()
    assert path == output


def test_report_css_is_not_html_escaped(sample_script: Path, tmp_path: Path) -> None:
    """Regression test: CSS must render unescaped inside <style>, not as &gt;/&quot;."""
    result = record_script(str(sample_script))
    output = tmp_path / "report.html"
    generate_report(result.events, result.metadata, str(output))
    html = output.read_text(encoding="utf-8")

    # A real CSS rule using a child-combinator/quoted font name, verbatim.
    assert ".sl-tab.active { background: var(--sl-accent); color: #fff; }" in html
    # If escaping regressed, this HTML-entity form would appear instead.
    assert "&gt;" not in html.split("<style>")[1].split("</style>")[0]


def test_report_js_is_not_html_escaped(sample_script: Path, tmp_path: Path) -> None:
    """Regression test: JS must render unescaped inside <script>, not HTML-entity-corrupted."""
    result = record_script(str(sample_script))
    output = tmp_path / "report.html"
    generate_report(result.events, result.metadata, str(output))
    html = output.read_text(encoding="utf-8")

    assert "function escapeHtml(str) {" in html
    assert 'document.getElementById("sl-search-input")' in html


def test_report_embedded_json_is_valid_and_parses(sample_script: Path, tmp_path: Path) -> None:
    """Regression test: the embedded session JSON must be valid, parseable JSON,
    not HTML-entity-corrupted (which would break JSON.parse in the browser)."""
    result = record_script(str(sample_script))
    output = tmp_path / "report.html"
    generate_report(result.events, result.metadata, str(output))
    html = output.read_text(encoding="utf-8")

    match = re.search(
        r'<script type="application/json" id="sl-session-data">\n(.*?)\n {2}</script>',
        html,
        re.S,
    )
    assert match is not None, "Could not locate embedded session data script tag"
    payload = json.loads(match.group(1))
    assert payload["stats"]["total_events"] == len(result.events)
    assert len(payload["events"]) == len(result.events)


def test_report_escapes_script_closing_tag_in_variable_values(tmp_path: Path) -> None:
    """A traced variable containing a literal '</script>' must not be able to
    prematurely close the embedded JSON script tag when the report is opened."""
    script = tmp_path / "malicious_value.py"
    script.write_text(
        "def main():\n"
        "    dangerous = '</script><script>alert(1)</script>'\n"
        "    print(dangerous)\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    )
    result = record_script(str(script))
    output = tmp_path / "report.html"
    generate_report(result.events, result.metadata, str(output))
    html = output.read_text(encoding="utf-8")

    # The literal, unescaped sequence must not appear anywhere in the output;
    # it should have been neutralized to \u003cscript instead.
    assert "</script><script>alert(1)" not in html
    assert "\\u003cscript" in html

    # And the JSON must still parse correctly despite containing that value.
    match = re.search(
        r'<script type="application/json" id="sl-session-data">\n(.*?)\n {2}</script>',
        html,
        re.S,
    )
    assert match is not None
    payload = json.loads(match.group(1))
    assert any(
        "</script>" in (v.get("value_repr") or "")
        for e in payload["events"]
        if (v := e.get("variable"))
    )


def test_generate_report_includes_call_tree_and_exceptions(
    crashing_script: Path, tmp_path: Path
) -> None:
    result = record_script(str(crashing_script))
    output = tmp_path / "report.html"
    generate_report(result.events, result.metadata, str(output))
    html = output.read_text(encoding="utf-8")

    match = re.search(
        r'<script type="application/json" id="sl-session-data">\n(.*?)\n {2}</script>',
        html,
        re.S,
    )
    assert match is not None
    payload = json.loads(match.group(1))
    assert len(payload["exceptions"]) > 0
    assert len(payload["call_tree"]) > 0


def test_generate_report_with_custom_plugin_sections(sample_script: Path, tmp_path: Path) -> None:
    from statelens.plugins.base import ReportSection

    class MySection(ReportSection):
        name = "my-section"
        title = "Custom Insights"

        def render(self, events: list, metadata) -> str:  # type: ignore[no-untyped-def]
            return f"<p>Saw {len(events)} events</p>"

    result = record_script(str(sample_script))
    output = tmp_path / "report.html"
    generate_report(result.events, result.metadata, str(output), report_sections=[MySection()])
    html = output.read_text(encoding="utf-8")
    assert "Custom Insights" in html
    assert f"Saw {len(result.events)} events" in html


def test_generate_report_plugin_error_is_contained(sample_script: Path, tmp_path: Path) -> None:
    from statelens.plugins.base import ReportSection

    class BrokenSection(ReportSection):
        name = "broken"
        title = "Broken"

        def render(self, events: list, metadata) -> str:  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

    result = record_script(str(sample_script))
    output = tmp_path / "report.html"
    # Must not raise — plugin failures are caught and surfaced inline.
    generate_report(result.events, result.metadata, str(output), report_sections=[BrokenSection()])
    html = output.read_text(encoding="utf-8")
    assert "failed to render" in html
