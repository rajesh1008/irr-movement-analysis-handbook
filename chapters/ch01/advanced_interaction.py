from decimal import Decimal as D
from itertools import permutations
from math import prod

old = {"balance": D(100), "rate": D("0.04"), "fx": D("1")}
new = {"balance": D(120), "rate": D("0.05"), "fx": D("1.10")}
total_change = prod(new.values()) - prod(old.values())
runs = []
for order in permutations(old):
    state = old.copy()
    moves = {}
    for key in order:
        before = prod(state.values())
        state[key] = new[key]
        moves[key] = prod(state.values()) - before
    assert sum(moves.values()) == total_change == D("2.6")
    runs.append(moves)

assert len(runs) == 6
for key in old:
    values = [row[key] for row in runs]
    print(f"{key}: {min(values):.4f} to {max(values):.4f}, mean {sum(values)/6:.4f}")
assert min(row["rate"] for row in runs) == D("1.00")
assert max(row["rate"] for row in runs) == D("1.32")
