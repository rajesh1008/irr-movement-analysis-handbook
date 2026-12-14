"""starter.py with one assumption varied: the curve explanation is +1.6 instead of +2.

Run it to see why changing an explanation to fit a new close is not an investigation.
"""
from decimal import Decimal as D


def unexplained(opening, closing, drivers):
    return closing - opening - sum(drivers)


drivers = [D("-5"), D("1.6")]
print(f"Close 9.0:  unexplained {unexplained(D('12'), D('9'), drivers)} million")
print(f"Close 8.6:  unexplained {unexplained(D('12'), D('8.6'), drivers)} million")
