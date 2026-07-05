"""An example program that crashes partway through, to demonstrate how
StateLens captures the full program state leading up to an uncaught
exception — not just the final traceback.

Run it under StateLens with:

    statelens run examples/crash_example.py
    statelens report session.json --open

Then check the "Exceptions" tab in the generated report, or step backward
from the crash in the "Replay" tab to see exactly what `account_balance` and
`withdrawal_amount` were at each point leading up to the failure.
"""

from __future__ import annotations


class InsufficientFundsError(Exception):
    """Raised when a withdrawal would overdraw the account."""


def withdraw(account_balance: float, withdrawal_amount: float) -> float:
    if withdrawal_amount > account_balance:
        raise InsufficientFundsError(
            f"Cannot withdraw {withdrawal_amount}: balance is only {account_balance}"
        )
    return account_balance - withdrawal_amount


def process_transactions(starting_balance: float, withdrawals: list[float]) -> float:
    balance = starting_balance
    for amount in withdrawals:
        balance = withdraw(balance, amount)
        print(f"Withdrew {amount}, new balance: {balance}")
    return balance


def main() -> None:
    starting_balance = 100.0
    withdrawals = [20.0, 30.0, 25.0, 50.0]  # the last withdrawal will overdraw
    final_balance = process_transactions(starting_balance, withdrawals)
    print(f"Final balance: {final_balance}")


if __name__ == "__main__":
    main()
