#!/usr/bin/env python3
"""Derive the opening-case oracle independently of src/irr_walk.

Walk deltas come from hand arithmetic on the published counterfactual values (12 -> 7 -> 9);
PVs use the closed-form annuity formula rather than the engine's cash-flow loop; Lab 1 uses the
products written out by hand.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "opening_case"


def annuity(y, n):
    return (1 - (1 + y) ** -n) / y


def bullet_pv(balance, coupon, y, n):
    return balance * coupon * annuity(y, n) + balance * (1 + y) ** -n


def main():
    base, up, dn = 0.04, 0.06, 0.02
    loan = {y: bullet_pv(100, 0.05, y, 5) for y in (base, up, dn)}
    dep = {y: bullet_pv(100, 0.01, y, 5) for y in (base, up, dn)}
    oracle = {
        "walk_closed": {"opening": "12.0", "closing": "9.0", "deltas": {"POSITION": "-5.0", "CURVE": "2.0"},
                        "explained": "-3.0", "residual": "0.0", "status": "closed", "final_state": "DRAFT_FOR_REVIEW"},
        "walk_open": {"opening": "12.0", "closing": "8.6", "explained": "-3.0", "residual": "-0.4",
                      "status": "open", "severity": "escalate", "final_state": "ESCALATED"},
        "dual_metric": {
            "+200bp": {"EARN_SENS_12M": -1.0,
                       "EV_SENS_behavioural": (loan[up] - loan[base]) - (dep[up] - dep[base]),
                       "EV_SENS_contractual": loan[up] - loan[base]},
            "-200bp": {"EARN_SENS_12M": 1.0,
                       "EV_SENS_behavioural": (loan[dn] - loan[base]) - (dep[dn] - dep[base]),
                       "EV_SENS_contractual": loan[dn] - loan[base]},
            "pv": {"loan_4pct": loan[base], "loan_6pct": loan[up], "loan_2pct": loan[dn],
                   "deposit_4pct": dep[base], "deposit_6pct": dep[up], "deposit_2pct": dep[dn]},
        },
        "lab1": {"q0": "100", "r0": "0.04", "q1": "120", "r1": "0.05", "f0": "4", "f1": "6", "delta": "2",
                 "forward_q_then_r": {"q": "0.8", "r": "1.2"}, "reverse_r_then_q": {"r": "1.0", "q": "1.0"},
                 "base_plus_interaction": {"q": "0.8", "r": "1.0", "interaction": "0.2"},
                 "shapley": {"q": "0.9", "r": "1.1"}},
    }
    (OUT / "oracle.json").write_text(json.dumps(oracle, indent=2) + "\n", encoding="utf-8")
    with open(OUT / "oracle_walk_steps.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["walk_id", "driver_order", "driver_id", "signed_delta", "residual_status"])
        for wid, res, st in (("W-20261209-DRB-CLOSED", "0.0", "within_tolerance"), ("W-20261209-DRB-OPEN", "-0.4", "open")):
            for i, (d, v) in enumerate(oracle["walk_closed"]["deltas"].items(), 1):
                wr.writerow([wid, i, d, v, "explained"])
            wr.writerow([wid, 3, "UNEXPLAINED", res, st])
    print(json.dumps(oracle["dual_metric"], indent=2))


if __name__ == "__main__":
    main()
