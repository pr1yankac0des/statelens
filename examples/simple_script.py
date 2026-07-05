"""A small, deliberately simple program for trying out StateLens.

Run it under StateLens with:

    statelens run examples/simple_script.py
    statelens report session.json --open
"""

from __future__ import annotations


def fibonacci(n: int) -> int:
    """Compute the n-th Fibonacci number recursively (intentionally naive)."""
    if n <= 1:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)


def process_data(items: list[int]) -> dict[str, float]:
    """Compute a few summary statistics over a list of numbers."""
    total = 0
    for item in items:
        total += item
    average = total / len(items) if items else 0.0
    maximum = max(items) if items else 0
    return {"total": total, "average": average, "max": maximum}


def main() -> None:
    numbers = [3, 1, 4, 1, 5, 9, 2, 6]
    stats = process_data(numbers)
    print("Stats:", stats)

    fib_values = [fibonacci(i) for i in range(8)]
    print("Fibonacci sequence:", fib_values)

    combined = stats["total"] + sum(fib_values)
    print("Combined value:", combined)


if __name__ == "__main__":
    main()
