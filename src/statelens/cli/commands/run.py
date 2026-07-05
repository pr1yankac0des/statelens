"""`statelens run` — execute a script under StateLens tracing and record a session."""

from __future__ import annotations

import sys

import click
from rich.console import Console

from statelens.exceptions import StateLensError
from statelens.session import record_script, save_session
from statelens.storage import storage_for_path
from statelens.tracer import TraceConfig
from statelens.utils import human_duration

console = Console()


@click.command("run")
@click.argument("script", type=click.Path(exists=True, dir_okay=False))
@click.argument("script_args", nargs=-1, type=click.UNPROCESSED)
@click.option(
    "-o",
    "--output",
    "output_path",
    default="session.json",
    show_default=True,
    help="Where to save the recorded session (.json or .db/.sqlite).",
)
@click.option("--no-lines", is_flag=True, help="Disable line-level tracing (faster, less detail).")
@click.option("--no-variables", is_flag=True, help="Disable variable change tracking.")
@click.option("--no-memory", is_flag=True, help="Disable memory sampling.")
@click.option(
    "--max-events",
    type=int,
    default=200_000,
    show_default=True,
    help="Safety limit on total recorded events. Use 0 for unlimited.",
)
def run_command(
    script: str,
    script_args: tuple[str, ...],
    output_path: str,
    no_lines: bool,
    no_variables: bool,
    no_memory: bool,
    max_events: int,
) -> None:
    """Run SCRIPT under StateLens tracing and save the recorded session.

    Example:

        statelens run app.py --output session.json
    """
    config = TraceConfig(
        trace_lines=not no_lines,
        trace_variables=not no_variables,
        trace_memory=not no_memory,
        max_events=None if max_events == 0 else max_events,
    )

    console.print(f"[bold cyan]StateLens[/bold cyan] recording [white]{script}[/white]...")
    try:
        result = record_script(script, argv=list(script_args), config=config)
    except FileNotFoundError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        raise SystemExit(1) from exc
    except StateLensError as exc:
        console.print(f"[bold red]StateLens error:[/bold red] {exc}")
        raise SystemExit(1) from exc

    try:
        storage = storage_for_path(output_path)
        save_session(result, storage)
    except StateLensError as exc:
        console.print(f"[bold red]Failed to save session:[/bold red] {exc}")
        raise SystemExit(1) from exc

    status_color = "green" if result.succeeded else "red"
    status_text = "completed" if result.succeeded else "raised an exception"
    console.print(
        f"[bold {status_color}]Program {status_text}[/bold {status_color}] "
        f"in {human_duration(result.metadata.duration_seconds)} "
        f"({result.metadata.total_events} events recorded)"
    )
    console.print(f"Session saved to [bold]{output_path}[/bold]")
    console.print(
        f"Run [bold cyan]statelens report {output_path}[/bold cyan] to generate an HTML report, "
        f"or [bold cyan]statelens replay {output_path}[/bold cyan] to step through it."
    )

    if not result.succeeded:
        # Re-surface the original exception's exit behavior, mirroring
        # `python script.py` — the CLI exits non-zero on an uncaught exception,
        # but only after the session is safely persisted.
        console.print(
            f"[bold red]Uncaught exception:[/bold red] "
            f"{type(result.exception).__name__}: {result.exception}"
        )
        sys.exit(1)
