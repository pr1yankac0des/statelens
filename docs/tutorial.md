# Tutorial: Getting Started with StateLens

This tutorial walks through recording, inspecting, and replaying a Python
program's execution with StateLens, using the example scripts shipped in
`examples/`.

## 1. Install StateLens

```bash
pip install statelens
```

## 2. Record a program's execution

We'll start with `examples/simple_script.py`, a small program that computes
some statistics and a Fibonacci sequence:

```bash
statelens run examples/simple_script.py
```

You'll see output like:

```
StateLens recording examples/simple_script.py...
Stats: {'total': 31, 'average': 3.875, 'max': 9}
Fibonacci sequence: [0, 1, 1, 2, 3, 5, 8, 13]
Combined value: 64
Program completed in 24.02ms (490 events recorded)
Session saved to session.json
```

Two things happened: the script ran exactly as it would with plain
`python examples/simple_script.py` (its own stdout is untouched), and every
function call, line, variable change, and memory sample along the way was
recorded into `session.json`.

## 3. Generate an interactive report

```bash
statelens report session.json --open
```

This produces `session.html` — a single, self-contained file — and opens it
in your browser. Explore the tabs:

* **Overview** — session metadata and headline stats.
* **Timeline** — every event in order, filterable by type, searchable.
* **Function Tree** — a collapsible tree showing which functions called
  which, with per-call timing. Try expanding the `fibonacci` calls to see
  the recursive call structure.
* **Variable Inspector** — pick a variable name (e.g. `total`) and see every
  value it held over the course of execution.
* **Memory Graph** — current and peak memory usage sampled over time.
* **Execution Graph** — functions sized by time spent, at a glance.
* **Exceptions** — empty for this script (it completed successfully).
* **Replay** — scrub through the entire execution event-by-event, seeing
  the full call stack and every variable in scope at that instant.

## 4. See what a crash looks like

Now try the crashing example:

```bash
statelens run examples/crash_example.py
```

The script raises an `InsufficientFundsError` partway through — StateLens
still records everything that happened *before* the crash, then re-raises
the exception (so your terminal shows the usual traceback) after safely
saving the session:

```bash
statelens report session.json --open
```

Open the **Exceptions** tab to see the full traceback alongside the
function and line where it occurred. Then switch to **Replay**, drag the
scrubber to just before the crash, and inspect `account_balance` and
`withdrawal_amount` at each step — this is the "time machine" experience:
you can see exactly what the program's state was, one line before it broke,
without adding a single `print()` statement.

## 5. Step through a session in the terminal

If you'd rather stay in the terminal:

```bash
statelens replay session.json
```

```
statelens-replay> n        # step forward one event
statelens-replay> p        # step backward one event
statelens-replay> goto 42  # jump directly to event #42
statelens-replay> state    # print the current call stack + variables
statelens-replay> quit
```

## 6. Use the Python API directly

Everything the CLI does is also available as a library:

```python
from statelens import record_script, save_session, load_session, ReplaySession
from statelens.storage import JSONSessionStorage

result = record_script("examples/simple_script.py")
save_session(result, JSONSessionStorage("session.json"))

events, metadata = load_session(JSONSessionStorage("session.json"))
replay = ReplaySession(events)
while not replay.at_end:
    state = replay.state_at_current_position()
    if state.current_location and state.current_location.function_name == "fibonacci":
        print(state.variables_in_scope())
    replay.step_forward()
```

## 7. Choosing a storage backend

For most programs, the default JSON format is fine and has the advantage of
being human-readable and diffable. For long-running programs with heavy
line tracing, switch to SQLite by using a `.db` extension:

```bash
statelens run big_app.py --output session.db
```

## 8. Exporting to other formats

Two exporters ship built in. Use the `chrome-trace` exporter to view your
session as a flame graph in `chrome://tracing` or
[Perfetto UI](https://ui.perfetto.dev):

```python
from statelens.plugins.exporters import ChromeTraceExporter
from statelens import load_session
from statelens.storage import JSONSessionStorage

events, metadata = load_session(JSONSessionStorage("session.json"))
trace_bytes = ChromeTraceExporter().export(events, metadata)
open("session.trace.json", "wb").write(trace_bytes)
```

## Next steps

* Read the [API reference](api.md) for the full public interface.
* See [CONTRIBUTING.md](../CONTRIBUTING.md) to write your own plugin.
* Run `statelens doctor` any time you suspect an environment issue.
