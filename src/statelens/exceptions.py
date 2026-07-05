"""Custom exception hierarchy for StateLens.

Keeping all library-raised exceptions under a common `StateLensError` base
lets consumers (the CLI, plugins, third-party code) catch every failure mode
StateLens can produce with a single `except StateLensError` clause, while
still being able to discriminate on the specific subclass when they need to.
"""

from __future__ import annotations


class StateLensError(Exception):
    """Base class for all StateLens-raised exceptions."""


class TracingError(StateLensError):
    """Raised when the tracing engine encounters an unrecoverable problem."""


class StorageError(StateLensError):
    """Raised when reading or writing a session fails."""


class SessionFormatError(StorageError):
    """Raised when a session file is malformed or uses an unsupported schema version."""


class ReplayError(StateLensError):
    """Raised when the replay engine cannot step through a session."""


class PluginError(StateLensError):
    """Raised when a plugin fails to load or execute."""


class ReportGenerationError(StateLensError):
    """Raised when HTML report generation fails."""
