"""`statelens report` — generate an interactive HTML report from a recorded session."""

from __future__ import annotations

import webbrowser

import click
from rich.console import Console

from statelens.exceptions import StateLensError
from statelens.plugins.registry import PluginRegistry
from statelens.report.generator import generate_report
from statelens.session import load_session
from statelens.storage import storage_for_path

console = Console()


@click.command("report")
@click.argument("session_path", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "-o",
    "--output",
    "output_path",
    default=None,
    help="Output HTML file path. Defaults to <session_path>.html.",
)
@click.option(
    "--open", "open_browser", is_flag=True, help="Open the report in your browser once generated."
)
@click.option("--no-plugins", is_flag=True, help="Skip loading third-party report plugins.")
def report_command(
    session_path: str, output_path: str | None, open_browser: bool, no_plugins: bool
) -> None:
    """Generate an interactive HTML report from SESSION_PATH.

    Example:

        statelens report session.json --open
    """
    if output_path is None:
        output_path = _default_html_path(session_path)

    try:
        storage = storage_for_path(session_path)
        events, metadata = load_session(storage)
    except StateLensError as exc:
        console.print(f"[bold red]Failed to load session:[/bold red] {exc}")
        raise SystemExit(1) from exc

    report_sections = []
    visualizations = []
    if not no_plugins:
        registry = PluginRegistry()
        try:
            registry.discover()
            report_sections = list(registry.report_sections.values())
            visualizations = list(registry.visualizations.values())
        except StateLensError as exc:
            console.print(f"[yellow]Warning:[/yellow] {exc}")

    try:
        out_path = generate_report(
            events,
            metadata,
            output_path,
            report_sections=report_sections,
            visualizations=visualizations,
        )
    except StateLensError as exc:
        console.print(f"[bold red]Failed to generate report:[/bold red] {exc}")
        raise SystemExit(1) from exc

    console.print(f"[bold green]Report generated:[/bold green] {out_path}")
    if open_browser:
        webbrowser.open(f"file://{out_path.resolve()}")


def _default_html_path(session_path: str) -> str:
    if session_path.endswith(".json"):
        return session_path[: -len(".json")] + ".html"
    for ext in (".db", ".sqlite", ".sqlite3"):
        if session_path.endswith(ext):
            return session_path[: -len(ext)] + ".html"
    return session_path + ".html"
