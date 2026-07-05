# Contributing to StateLens

Thank you for considering a contribution to StateLens! This document covers
everything you need to get set up, understand the codebase, and submit a
good pull request.

## Getting started

```bash
git clone https://github.com/statelens/statelens
cd statelens
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Verify your setup:

```bash
pytest
ruff check .
black --check .
mypy src/statelens
```

All four should pass on a clean checkout. If they don't, please open an
issue — that's a bug in our own tooling, not something you did wrong.

## Project layout

```
src/statelens/
  events.py          # The core Event data model — start here to understand everything else
  tracer.py           # sys.settrace-based tracing engine
  memory.py            # tracemalloc-based memory sampling
  session.py           # Ties tracer + storage together (record_script, save/load_session)
  timeline.py           # Reconstructs a call tree from a flat event list
  replay.py             # Step-by-step replay engine
  storage/               # JSON and SQLite storage backends behind one interface
  plugins/                 # Plugin base classes + entry-point discovery
  report/                   # HTML report generator (Python) + templates (HTML/CSS/JS)
  cli/                        # Click-based CLI (run, report, replay, doctor)
tests/                          # pytest suite, one file per module above
examples/                        # Runnable example scripts used in the docs/tutorial
docs/                              # Tutorial and API reference
```

## Development workflow

1. **Open an issue first** for anything beyond a trivial fix, so we can
   discuss the approach before you invest time in an implementation.
2. **Write tests.** Every new code path should have a corresponding test in
   `tests/`. We aim for high coverage, but more importantly: a bug fix should
   come with a test that would have caught the bug.
3. **Keep the four extension points in mind.** If you're adding a new way to
   process or present session data, consider whether it belongs as a core
   feature or as a plugin (see below) — plugins are strongly preferred for
   anything not universally useful.
4. **Run the full check suite before opening a PR:**
   ```bash
   pytest
   ruff check .
   black --check .
   mypy src/statelens
   ```
5. **Update `CHANGELOG.md`** under an `[Unreleased]` heading describing your
   change from a user's perspective.

## Writing a plugin

StateLens has four extension points, all in `statelens.plugins.base`:

| Base class       | Purpose                                             |
|------------------|------------------------------------------------------|
| `Exporter`       | Convert a session into another file format            |
| `Visualization`  | Contribute one component to the HTML report            |
| `ReportSection`  | Contribute an entire tab/section to the HTML report      |
| `EventProcessor` | Observe or transform events, live or post-hoc              |

A minimal exporter:

```python
from statelens.plugins.base import Exporter
from statelens.events import Event
from statelens.storage.base import SessionMetadata

class MyExporter(Exporter):
    name = "my-exporter"
    output_extension = "myformat"

    def export(self, events: list[Event], metadata: SessionMetadata) -> bytes:
        return b"...\n".join(str(e.to_dict()).encode() for e in events)
```

To make your plugin auto-discoverable by any user who installs your package,
declare it as an entry point in your own `pyproject.toml`:

```toml
[project.entry-points."statelens.plugins"]
my_exporter = "my_package.exporters:MyExporter"
```

StateLens will find it automatically via `PluginRegistry().discover()`,
which the CLI calls before generating a report. See
`src/statelens/plugins/exporters.py` for two complete, shipped examples
(`CSVExporter`, `ChromeTraceExporter`).

## Code style

* **Type hints everywhere.** `mypy --strict` must pass on `src/statelens`.
* **Docstrings explain *why*, not just *what*.** Where a design decision
  isn't obvious, say so in a comment or docstring — future contributors
  (including future you) will thank you.
* **No placeholder implementations.** If something isn't ready, don't merge
  it as a stub; open a tracking issue instead.
* Formatting is enforced by `black` (line length 100) and linting by `ruff`;
  both run in CI and neither is optional.

## Reporting bugs

Please include:
* Your Python version and OS
* The output of `statelens doctor`
* A minimal script that reproduces the issue, if possible
* What you expected vs. what happened

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By
participating, you agree to uphold it.
