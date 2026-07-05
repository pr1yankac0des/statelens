# API Reference

This is a reference to StateLens's public Python API. Everything documented
here is importable from the top-level `statelens` package unless noted
otherwise.

## Recording

### `record_script(script_path, argv=None, config=None) -> SessionResult`

Runs a Python script under tracing and returns a `SessionResult`.

* `script_path: str` — path to the script to run.
* `argv: list[str] | None` — arguments the script should see in `sys.argv[1:]`.
* `config: TraceConfig | None` — tracing configuration; see below.

Raises `FileNotFoundError` if `script_path` doesn't exist.

### `SessionResult`

```python
@dataclass
class SessionResult:
    events: list[Event]
    metadata: SessionMetadata
    exception: BaseException | None
    @property
    def succeeded(self) -> bool: ...
```

### `TraceConfig`

```python
@dataclass
class TraceConfig:
    trace_lines: bool = True
    trace_variables: bool = True
    trace_memory: bool = True
    memory_sample_interval: int = 50
    include_paths: tuple[str, ...] = ()
    exclude_stdlib: bool = True
    max_repr_length: int = 200
    max_events: int | None = 200_000
```

`include_paths` restricts tracing to files under the given directories;
`record_script` defaults this to the script's own directory if you don't set
it, so imported library code isn't traced by default.

### `Tracer`

Lower-level API for tracing already-running code rather than an external
script:

```python
from statelens import Tracer, TraceConfig

tracer = Tracer(config=TraceConfig())
with tracer.trace():
    my_function()

for event in tracer.events:
    ...
```

## Events

All events subclass `statelens.events.Event` and are immutable
(`@dataclass(frozen=True)`). Every event has:

* `seq: int` — position in the global, ordered event stream.
* `timestamp: float` — `time.perf_counter()`-based timestamp.
* `event_type: EventType` — one of the `EventType` enum values.
* `thread_id: int`
* `call_id: int | None` — which function invocation this event belongs to.
* `parent_call_id: int | None`
* `location: FrameLocation | None` — filename/function/lineno/module.
* `depth: int` — call stack depth.

Event subclasses: `SessionStartEvent`, `SessionEndEvent`, `CallEvent`,
`ReturnEvent`, `LineEvent`, `VariableChangeEvent`, `ExceptionEvent`,
`MemorySampleEvent`.

`event_from_dict(data: dict) -> Event` reconstructs the correct subclass from
its serialized form; every `Event.to_dict()` round-trips through it.

## Storage

### `SessionStorage` (abstract base)

```python
class SessionStorage(ABC):
    def save(self, events: list[Event], metadata: SessionMetadata) -> None: ...
    def load(self) -> tuple[list[Event], SessionMetadata]: ...
    def exists(self) -> bool: ...
```

### `JSONSessionStorage(path: str)`

Default backend. Human-readable single JSON file.

### `SQLiteSessionStorage(path: str)`

Better for large sessions. Also exposes `append_event(event)` and
`touch_metadata(metadata)` for streaming writes without holding the full
event list in memory.

### `storage_for_path(path: str) -> SessionStorage`

Picks a backend based on file extension (`.db`/`.sqlite`/`.sqlite3` ->
SQLite, everything else -> JSON).

### `save_session(result, storage)` / `load_session(storage)`

Convenience wrappers around `SessionResult` <-> `SessionStorage`.

## Timeline / Call Tree

### `build_call_tree(events: list[Event]) -> Timeline`

Reconstructs a hierarchical call tree from the flat event list.

```python
@dataclass
class Timeline:
    events: list[Event]
    roots: list[CallNode]
    nodes_by_call_id: dict[int, CallNode]
    def total_duration(self) -> float: ...
    def exceptions(self) -> list[ExceptionEvent]: ...
    def find_call(self, call_id: int) -> CallNode | None: ...
```

```python
@dataclass
class CallNode:
    call_id: int
    function_name: str
    filename: str
    lineno: int
    depth: int
    duration_seconds: float  # property
    raised: bool             # property
    returned: bool           # property
    variable_changes: list[VariableChangeEvent]
    children: list[CallNode]
```

## Replay

### `ReplaySession(events: list[Event])`

```python
replay = ReplaySession(events)
replay.step_forward() -> Event
replay.step_backward() -> Event
replay.jump_to_seq(seq: int) -> Event
replay.jump_to_call(call_id: int) -> Event
replay.state_at_current_position() -> ProgramState
replay.at_start: bool
replay.at_end: bool
replay.position: int
replay.length: int
```

### `ProgramState`

```python
@dataclass
class ProgramState:
    seq: int
    current_event: Event
    call_stack: list[FrameState]
    last_exception: ExceptionEvent | None
    def variables_in_scope(self) -> dict[str, VariableSnapshot]: ...
```

## Report generation

### `generate_report(events, metadata, output_path, *, report_sections=None, visualizations=None) -> Path`

Renders a complete, self-contained HTML report to `output_path`. Optional
`report_sections`/`visualizations` are lists of plugin instances (see
below) whose output gets inserted into designated slots in the template.

## Plugins

See `statelens.plugins.base` for the four extension-point ABCs
(`Exporter`, `Visualization`, `ReportSection`, `EventProcessor`) and
`statelens.plugins.registry.PluginRegistry` for registration/discovery. Full
guidance on writing a plugin is in
[CONTRIBUTING.md](../CONTRIBUTING.md#writing-a-plugin).

Built-in exporters (`statelens.plugins.exporters`):

* `CSVExporter` — flat event list as CSV.
* `ChromeTraceExporter` — Chrome Trace Event Format, viewable in
  `chrome://tracing` or Perfetto UI.

## Exceptions

All StateLens exceptions subclass `statelens.exceptions.StateLensError`:
`TracingError`, `StorageError`, `SessionFormatError`, `ReplayError`,
`PluginError`, `ReportGenerationError`.

## CLI

See `statelens --help` or the [README](../README.md#cli-reference) for the
full command reference (`run`, `report`, `replay`, `doctor`).
