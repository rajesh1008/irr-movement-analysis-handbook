"""Lab 1: attribute the change in f(q, r) = q * r forward, reverse, with interaction, and Shapley."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict


def attribute_product(q0, r0, q1, r1) -> Dict[str, Dict[str, Decimal]]:
    q0, r0, q1, r1 = (Decimal(str(x)) for x in (q0, r0, q1, r1))
    dq, dr = q1 - q0, r1 - r0
    total = q1 * r1 - q0 * r0
    res = {
        "total": {"f0": q0 * r0, "f1": q1 * r1, "delta": total},
        "forward_q_then_r": {"q": dq * r0, "r": q1 * dr},
        "reverse_r_then_q": {"r": q0 * dr, "q": dq * r1},
        "base_plus_interaction": {"q": dq * r0, "r": q0 * dr, "interaction": dq * dr},
        "shapley": {"q": dq * (r0 + r1) / 2, "r": dr * (q0 + q1) / 2},
    }
    for name, parts in res.items():
        if name != "total" and sum(parts.values()) != total:
            raise AssertionError(f"{name} does not sum to total")
    return res
