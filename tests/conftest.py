"""Shared pytest fixtures for the StateLens test suite."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sample_script(tmp_path: Path) -> Path:
    """Write a small, deterministic Python script to trace in tests."""
    script = tmp_path / "sample_app.py"
    script.write_text("""
def add(a, b):
    total = a + b
    return total


def compute(n):
    values = []
    for i in range(n):
        values.append(add(i, i))
    return values


def main():
    result = compute(3)
    print(result)
    return result


if __name__ == "__main__":
    main()
""")
    return script


@pytest.fixture
def crashing_script(tmp_path: Path) -> Path:
    """Write a script that raises an uncaught exception, for exception-path tests."""
    script = tmp_path / "crashing_app.py"
    script.write_text("""
def divide(a, b):
    return a / b


def main():
    x = 10
    y = 0
    return divide(x, y)


if __name__ == "__main__":
    main()
""")
    return script
