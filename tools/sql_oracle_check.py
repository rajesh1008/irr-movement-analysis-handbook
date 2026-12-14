#!/usr/bin/env python3
"""Execute schema + seed + reconciliation query (+ failing variant) in SQLite and check the oracle."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"
EXPECTED = {
    "W-20261209-DRB-CLOSED": ("PASS_CLOSED", 0),
    "W-20261209-DRB-OPEN": ("PASS_OPEN_RESIDUAL", -400),
    "W-FAIL-NO-RESIDUAL": ("FAIL_RESIDUAL_ROW_COUNT", -400),
    "W-FAIL-NOT-FOOT": ("FAIL_BRIDGE_DOES_NOT_FOOT", -400),
}
BRIEF_RECORD = ["walk_id", "opening_run", "closing_run", "basis_id", "entity_id", "currency", "scenario_id",
                "driver_order", "driver_id", "signed_delta", "residual_status"]


def build(with_failing=True):
    con = sqlite3.connect(":memory:")
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((SQL / "schema.sql").read_text())
    con.executescript((SQL / "seed_opening_case.sql").read_text())
    if with_failing:
        con.executescript((SQL / "failing_variant.sql").read_text())
    return con


def reconcile(con, walk_id=None):
    cur = con.execute((SQL / "reconcile.sql").read_text(), {"walk_id": walk_id})
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def main():
    rows = reconcile(build())
    ok = len(rows) == len(EXPECTED)
    for r in rows:
        exp = EXPECTED.get(r["walk_id"])
        good = exp is not None and (r["check_status"], r["computed_residual_k"]) == exp
        ok = ok and good
        print(f"{'OK ' if good else 'BAD'} {r['walk_id']:<22} opening_k={r['opening_k']} closing_k={r['closing_k']} "
              f"explained_k={r['explained_k']} residual_k={r['computed_residual_k']} -> {r['check_status']}")
    con = build(False)
    single = reconcile(con, "W-20261209-DRB-OPEN")
    ok = ok and len(single) == 1 and single[0]["check_status"] == "PASS_OPEN_RESIDUAL"
    print(f"parameterised single-walk query (:walk_id=W-20261209-DRB-OPEN) rows={len(single)} status={single[0]['check_status']} owner={single[0]['residual_owner']}")
    cols = [c[0] for c in con.execute("SELECT * FROM driver_row LIMIT 1").description]
    ok = ok and cols == BRIEF_RECORD
    print(f"driver_row view columns match the brief's minimum record: {cols == BRIEF_RECORD}")
    print("SQL ORACLE CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
