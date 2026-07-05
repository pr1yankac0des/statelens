"""Single source of truth for the StateLens version string.

`pyproject.toml`'s `[project].version` and this constant must be kept in
sync manually today; a future improvement could switch `pyproject.toml` to
`dynamic = ["version"]` and read this file at build time via hatch's
`hatch-vcs` or a small `hatch_build.py` hook.
"""

__version__ = "0.1.0"
