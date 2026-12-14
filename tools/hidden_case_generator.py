#!/usr/bin/env python3
"""Deterministic generator for blind-retest variants of the two-level routing case.

Learner packets go to data/hidden_case/; answer keys go to assessor/hidden_case/ (kept separate).
Usage: python3 tools/hidden_case_generator.py --seed 2026
"""
import argparse
import json
import random
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from irr_walk.routing import route_movements  # noqa: E402

NAMES = ["BANK-EAST", "BANK-WEST", "BANK-HARBOUR", "BANK-UPLAND", "BANK-RIVER"]


def generate(seed: int):
    rng = random.Random(seed)
    trigger = rng.choice([6, 8, 15])
    big = trigger + rng.randint(1, 6)
    small = rng.randint(1, trigger - 1)
    ents = rng.sample(NAMES, 3)
    moves = {ents[0]: big, ents[1]: -(big - small), ents[2]: -small}   # sums to zero; one below trigger
    packet = {"case_id": f"HC-RETEST-{seed}", "group_id": f"G{seed}", "metric_id": "EARN_SENS_12M", "unit": "XTS_mn",
              "local_moves": {k: str(v) for k, v in moves.items()}, "local_trigger": str(trigger),
              "group_trigger": str(trigger)}
    st = route_movements(packet["group_id"], moves, trigger, trigger)
    key = {"case_id": packet["case_id"], "group_bridge_id": st["group_bridge"]["bridge_id"],
           "group_signed_delta": str(st["group_bridge"]["signed_delta"]),
           "group_alert_status": st["group_bridge"]["alert_status"],
           "local_investigations": [c["case_id"] for c in st["local_investigations"]],
           "below_trigger_entities": [e for e, v in moves.items() if abs(v) < trigger]}
    return packet, key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    packet, key = generate(a.seed)
    (ROOT / "data" / "hidden_case").mkdir(parents=True, exist_ok=True)
    (ROOT / "assessor" / "hidden_case").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "hidden_case" / f"retest_{a.seed}_packet.json").write_text(json.dumps(packet, indent=2) + "\n")
    (ROOT / "assessor" / "hidden_case" / f"retest_{a.seed}_key.json").write_text(json.dumps(key, indent=2) + "\n")
    print(f"wrote packet and key for {packet['case_id']}: {len(key['local_investigations'])} local investigations")


if __name__ == "__main__":
    main()
