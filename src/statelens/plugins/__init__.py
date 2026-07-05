"""Plugin architecture for StateLens.

See `statelens.plugins.base` for the extension-point ABCs and
`statelens.plugins.registry` for discovery/registration.
"""

from statelens.plugins.base import (
    EventProcessor,
    Exporter,
    ReportSection,
    StateLensPlugin,
    Visualization,
)
from statelens.plugins.registry import PluginRegistry, get_default_registry

__all__ = [
    "EventProcessor",
    "Exporter",
    "PluginRegistry",
    "ReportSection",
    "StateLensPlugin",
    "Visualization",
    "get_default_registry",
]
