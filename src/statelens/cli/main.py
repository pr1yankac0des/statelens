"""StateLens CLI entry point.

Registers every subcommand onto a single `click.Group` so `statelens --help`
gives a unified overview. This module is what `pyproject.toml`'s
`[project.scripts]` points at.
"""

from __future__ import annotations

import click

from statelens.__version__ import __version__
from statelens.cli.commands.doctor import doctor_command
from statelens.cli.commands.replay import replay_command
from statelens.cli.commands.report import report_command
from statelens.cli.commands.run import run_command


@click.group()
@click.version_option(version=__version__, prog_name="statelens")
def cli() -> None:
    """StateLens — A Time Machine for Python Programs.

    Record how your program's execution evolves over time, then replay it
    after the fact to see exactly what changed, when, and why.
    """


cli.add_command(run_command)
cli.add_command(report_command)
cli.add_command(replay_command)
cli.add_command(doctor_command)


if __name__ == "__main__":
    cli()
