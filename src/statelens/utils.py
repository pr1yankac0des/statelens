"""Small shared utilities used across StateLens modules."""

from __future__ import annotations

from pathlib import Path


def human_duration(seconds: float) -> str:
    """Format a duration in seconds as a compact, human-readable string."""
    if seconds < 1e-3:
        return f"{seconds * 1_000_000:.1f}\u00b5s"
    if seconds < 1:
        return f"{seconds * 1000:.2f}ms"
    if seconds < 60:
        return f"{seconds:.3f}s"
    minutes, secs = divmod(seconds, 60)
    return f"{int(minutes)}m {secs:.1f}s"


def human_bytes(num_bytes: int) -> str:
    """Format a byte count as a compact, human-readable string."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024:
            return f"{value:.1f}{unit}" if unit != "B" else f"{int(value)}{unit}"
        value /= 1024
    return f"{value:.1f}PB"


def relative_path(filename: str, base: str | None = None) -> str:
    """Best-effort shortening of an absolute file path for display purposes."""
    try:
        path = Path(filename)
        base_path = Path(base) if base else Path.cwd()
        return str(path.relative_to(base_path))
    except ValueError:
        return filename


def truncate(text: str, max_length: int = 80) -> str:
    """Truncate text to `max_length`, appending an ellipsis marker if cut."""
    if len(text) <= max_length:
        return text
    return text[: max_length - 1] + "\u2026"
