"""`statelens doctor` — diagnose the environment for common StateLens problems."""

from __future__ import annotations

import platform
import sys
import sysconfig
import tracemalloc

import click
from rich.console import Console
from rich.table import Table

from statelens.__version__ import __version__
from statelens.plugins.registry import PluginRegistry

console = Console()


@click.command("doctor")
def doctor_command() -> None:
    """Check your environment for common issues that could affect StateLens.

    Verifies the Python version, tracing support, tracemalloc availability,
    and reports any discoverable third-party plugins.
    """
    console.print(f"[bold cyan]StateLens Doctor[/bold cyan] (v{__version__})\n")

    checks: list[tuple[str, bool, str]] = []

    py_version_ok = sys.version_info >= (3, 11)
    checks.append(
        (
            "Python version >= 3.11",
            py_version_ok,
            platform.python_version(),
        )
    )

    settrace_ok = hasattr(sys, "settrace")
    checks.append(("sys.settrace available", settrace_ok, "required for function/line tracing"))

    tracemalloc_ok = hasattr(tracemalloc, "start")
    checks.append(("tracemalloc available", tracemalloc_ok, "required for memory profiling"))

    is_cpython = platform.python_implementation() == "CPython"
    checks.append(
        (
            "Running on CPython",
            is_cpython,
            f"detected: {platform.python_implementation()} (other implementations may work but are untested)",
        )
    )

    gil_enabled = sysconfig.get_config_var("Py_GIL_DISABLED") != 1
    checks.append(
        (
            "GIL enabled",
            True,  # informational only, both modes are supported
            "enabled" if gil_enabled else "disabled (free-threaded build detected)",
        )
    )

    table = Table(show_header=True, header_style="bold")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Detail")
    all_ok = True
    for name, ok, detail in checks:
        status = "[green]OK[/green]" if ok else "[red]FAIL[/red]"
        if not ok:
            all_ok = False
        table.add_row(name, status, detail)
    console.print(table)

    console.print("\n[bold]Discoverable plugins:[/bold]")
    registry = PluginRegistry()
    try:
        loaded = registry.discover()
        if loaded:
            for name in loaded:
                console.print(f"  - {name}")
        else:
            console.print("  [dim]No third-party plugins found.[/dim]")
    except Exception as exc:
        console.print(f"  [red]Plugin discovery failed: {exc}[/red]")

    console.print()
    if all_ok:
        console.print("[bold green]Everything looks good![/bold green]")
    else:
        console.print(
            "[bold yellow]Some checks failed.[/bold yellow] "
            "StateLens may still work, but with reduced functionality."
        )
        raise SystemExit(1)
