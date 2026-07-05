# Changelog

All notable changes to StateLens are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

* **HTML report was rendering completely unstyled and non-interactive.**
  The report template embedded its own CSS, JS, and session-data JSON
  through Jinja2 without marking them `| safe`, so autoescaping HTML-encoded
  characters like `>`, `"`, and `&` inside the `<style>`/`<script>` tags.
  Browsers don't decode HTML entities inside those elements, so the CSS and
  JS silently failed to parse — the report fell back to default browser
  styling with no working tabs, charts, or search. Fixed by marking the
  report's own trusted CSS/JS/JSON as safe for embedding.
* Hardened the embedded session JSON against traced variable values that
  happen to contain the literal text `</script>` (e.g. from captured file
  contents or environment variables), which could otherwise prematurely
  close the embedding `<script>` tag when the report is opened. `<` is now
  escaped as `\u003c` in the embedded JSON, which `JSON.parse` resolves
  back to a literal character with no functional change.

## [0.1.0] - 2026-07-05

### Added

* Core tracing engine (`statelens.tracer.Tracer`) built on `sys.settrace`,
  recording function calls, line execution, variable mutations, exceptions,
  and periodic memory samples.
* Structured, strongly-typed event model (`statelens.events`) covering
  `CallEvent`, `ReturnEvent`, `LineEvent`, `VariableChangeEvent`,
  `ExceptionEvent`, `MemorySampleEvent`, `SessionStartEvent`, and
  `SessionEndEvent`.
* Diff-based variable change tracking — only emits an event when a
  variable's value actually changes, not on every line.
* Memory profiling via `tracemalloc`, sampled at a configurable interval.
* Session recording orchestration (`statelens.session.record_script`) that
  runs a target script under tracing and produces a complete `SessionResult`.
* Two interchangeable storage backends behind one interface
  (`statelens.storage.SessionStorage`): `JSONSessionStorage` (default,
  human-readable) and `SQLiteSessionStorage` (for larger sessions, with a
  streaming `append_event` API).
* Call-tree reconstruction (`statelens.timeline.build_call_tree`) producing
  a hierarchical view of function invocations from the flat event log.
* Step-by-step replay engine (`statelens.replay.ReplaySession`) supporting
  forward/backward stepping, jumping to a specific event or call, and full
  program-state reconstruction (call stack + variables in scope) at any
  point in the recording.
* Self-contained, interactive HTML report generator
  (`statelens.report.generate_report`) with: execution timeline, function
  call tree, variable inspector, memory usage graph, execution flow graph,
  exception viewer, full-text search, dark mode, and a responsive layout —
  all in a single dependency-free HTML file.
* Extensible plugin architecture (`statelens.plugins`) with four extension
  points (`Exporter`, `Visualization`, `ReportSection`, `EventProcessor`) and
  automatic discovery via the `statelens.plugins` entry-point group.
* Two built-in exporter plugins: `CSVExporter` and `ChromeTraceExporter`
  (compatible with `chrome://tracing` and Perfetto UI).
* Professional CLI (`statelens`) built on Click, with four subcommands:
  `run`, `report`, `replay`, and `doctor`.
* Full type hints across the codebase, verified with `mypy --strict`.
* Comprehensive test suite (pytest) covering events, tracer, storage,
  session, replay, timeline, plugins, and CLI.
* GitHub Actions CI (lint, type-check, multi-OS/multi-version test matrix,
  build verification) and a release workflow for publishing to PyPI.

[Unreleased]: https://github.com/statelens/statelens/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/statelens/statelens/releases/tag/v0.1.0
