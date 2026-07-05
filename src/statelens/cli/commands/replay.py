"""`statelens replay` — step through a recorded session in the terminal."""

from __future__ import annotations

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from statelens.exceptions import StateLensError
from statelens.replay import ReplaySession
from statelens.session import load_session
from statelens.storage import storage_for_path
from statelens.utils import relative_path, truncate

console = Console()

_HELP_TEXT = (
    "[bold]Commands:[/bold] "
    "[cyan]n[/cyan]ext, [cyan]p[/cyan]rev, [cyan]g[/cyan]oto <seq>, "
    "[cyan]s[/cyan]tate, [cyan]q[/cyan]uit, [cyan]h[/cyan]elp"
)


@click.command("replay")
@click.argument("session_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--seq", type=int, default=None, help="Jump directly to a given event seq on start.")
def replay_command(session_path: str, seq: int | None) -> None:
    """Interactively step through SESSION_PATH, one event at a time.

    Example:

        statelens replay session.json
    """
    try:
        storage = storage_for_path(session_path)
        events, metadata = load_session(storage)
        replay = ReplaySession(events)
    except StateLensError as exc:
        console.print(f"[bold red]Failed to load session:[/bold red] {exc}")
        raise SystemExit(1) from exc

    console.print(
        Panel(
            f"Replaying [bold]{relative_path(metadata.entry_point)}[/bold] "
            f"({replay.length} events)\n{_HELP_TEXT}",
            title="StateLens Replay",
        )
    )

    if seq is not None:
        try:
            replay.jump_to_seq(seq)
        except StateLensError as exc:
            console.print(f"[red]{exc}[/red]")

    _print_current(replay)
    _repl(replay)


def _repl(replay: ReplaySession) -> None:
    while True:
        try:
            raw = console.input("[bold cyan]statelens-replay>[/bold cyan] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not raw:
            continue
        parts = raw.split()
        cmd = parts[0].lower()

        if cmd in ("q", "quit", "exit"):
            break
        if cmd in ("h", "help", "?"):
            console.print(_HELP_TEXT)
            continue
        if cmd in ("n", "next"):
            try:
                replay.step_forward()
            except StateLensError as exc:
                console.print(f"[yellow]{exc}[/yellow]")
                continue
            _print_current(replay)
            continue
        if cmd in ("p", "prev", "back"):
            try:
                replay.step_backward()
            except StateLensError as exc:
                console.print(f"[yellow]{exc}[/yellow]")
                continue
            _print_current(replay)
            continue
        if cmd in ("g", "goto") and len(parts) > 1:
            try:
                replay.jump_to_seq(int(parts[1]))
            except (StateLensError, ValueError) as exc:
                console.print(f"[red]{exc}[/red]")
                continue
            _print_current(replay)
            continue
        if cmd in ("s", "state"):
            _print_state(replay)
            continue

        console.print(f"[yellow]Unknown command: {raw!r}[/yellow]. Type 'help' for options.")


def _print_current(replay: ReplaySession) -> None:
    event = replay.current_event()
    location = event.location
    loc_str = (
        f"{relative_path(location.filename)}:{location.lineno} in {location.function_name}"
        if location
        else "<no location>"
    )
    console.print(
        f"[bold]#{event.seq}[/bold] [magenta]{event.event_type.value}[/magenta] "
        f"({replay.position + 1}/{replay.length}) — {loc_str}"
    )


def _print_state(replay: ReplaySession) -> None:
    state = replay.state_at_current_position()
    if not state.call_stack:
        console.print("[dim]No active call frames (top-level scope).[/dim]")
        return
    table = Table(title="Call Stack (innermost last)")
    table.add_column("Frame")
    table.add_column("Variables")
    for frame in state.call_stack:
        var_lines = [
            f"{name} = {truncate(snap.value_repr, 60)}" for name, snap in frame.variables.items()
        ]
        table.add_row(
            f"{frame.location.function_name} ({relative_path(frame.location.filename)}:{frame.location.lineno})",
            "\n".join(var_lines) or "<no locals>",
        )
    console.print(table)
