"""Plugin discovery and registration.

Plugins are discovered two ways:
    1. Explicit in-process registration via `PluginRegistry.register()` —
       useful for tests and programmatic use.
    2. Automatic discovery via Python entry points under the group
       `"statelens.plugins"` — this is how installable third-party PyPI
       packages hook into StateLens without any StateLens-side configuration.
       A plugin package declares, in its own `pyproject.toml`:

           [project.entry-points."statelens.plugins"]
           my_exporter = "my_package.exporters:MyExporter"

       and StateLens will automatically find and load it.
"""

from __future__ import annotations

from importlib.metadata import entry_points

from statelens.exceptions import PluginError
from statelens.plugins.base import (
    EventProcessor,
    Exporter,
    ReportSection,
    StateLensPlugin,
    Visualization,
)

ENTRY_POINT_GROUP = "statelens.plugins"


class PluginRegistry:
    """Holds all known plugins, grouped by extension point type."""

    def __init__(self) -> None:
        self._exporters: dict[str, Exporter] = {}
        self._visualizations: dict[str, Visualization] = {}
        self._report_sections: dict[str, ReportSection] = {}
        self._event_processors: dict[str, EventProcessor] = {}

    def register(self, plugin: StateLensPlugin) -> None:
        """Register a plugin instance directly (no entry-point lookup)."""
        if isinstance(plugin, Exporter):
            self._exporters[plugin.name] = plugin
        elif isinstance(plugin, Visualization):
            self._visualizations[plugin.name] = plugin
        elif isinstance(plugin, ReportSection):
            self._report_sections[plugin.name] = plugin
        elif isinstance(plugin, EventProcessor):
            self._event_processors[plugin.name] = plugin
        else:
            raise PluginError(
                f"Plugin {plugin!r} does not implement a recognized extension point "
                f"(Exporter, Visualization, ReportSection, or EventProcessor)."
            )

    def discover(self) -> list[str]:
        """Load all plugins declared via the `statelens.plugins` entry-point group.

        Returns the names of successfully loaded plugins. Individual plugin
        load failures are collected and re-raised together as a single
        `PluginError` so one broken plugin doesn't silently hide others.
        """
        loaded: list[str] = []
        errors: list[str] = []
        try:
            discovered = entry_points(group=ENTRY_POINT_GROUP)
        except Exception as exc:
            raise PluginError(f"Failed to query plugin entry points: {exc}") from exc

        for ep in discovered:
            try:
                plugin_cls = ep.load()
                plugin_instance = plugin_cls()
                self.register(plugin_instance)
                loaded.append(plugin_instance.name)
            except Exception as exc:
                errors.append(f"{ep.name}: {exc}")

        if errors:
            raise PluginError(
                "One or more plugins failed to load:\n" + "\n".join(f"  - {e}" for e in errors)
            )
        return loaded

    @property
    def exporters(self) -> dict[str, Exporter]:
        return dict(self._exporters)

    @property
    def visualizations(self) -> dict[str, Visualization]:
        return dict(self._visualizations)

    @property
    def report_sections(self) -> dict[str, ReportSection]:
        return dict(self._report_sections)

    @property
    def event_processors(self) -> dict[str, EventProcessor]:
        return dict(self._event_processors)

    def all_plugins(self) -> list[StateLensPlugin]:
        return [
            *self._exporters.values(),
            *self._visualizations.values(),
            *self._report_sections.values(),
            *self._event_processors.values(),
        ]


_default_registry: PluginRegistry | None = None


def get_default_registry() -> PluginRegistry:
    """Return a process-wide default registry, creating it on first use."""
    global _default_registry
    if _default_registry is None:
        _default_registry = PluginRegistry()
    return _default_registry
