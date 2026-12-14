#!/usr/bin/env python3
"""Chapter 1 record and workflow probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch01_records.py {inventory,driver-row,as-known,cutoff,superseded,three-year}
Every probe reads the repository's own fixtures; nothing is typed in.
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "opening_case"


def db():
    c = sqlite3.connect(":memory:")
    c.executescript((ROOT / "sql" / "schema.sql").read_text())
    c.executescript((ROOT / "sql" / "seed_opening_case.sql").read_text())
    return c


def inventory():
    print("run_id | kind | business date | known_at | engine | assumptions | status now | supersedes")
    for r in db().execute("SELECT run_id, run_kind, as_of_date, known_at, engine_version, assumption_set, "
                          "status, supersedes FROM run ORDER BY known_at"):
        print(" | ".join("-" if v is None else str(v) for v in r))


def driver_row():
    c = db()
    cur = c.execute("SELECT * FROM driver_row WHERE walk_id = 'W-20261209-DRB-OPEN' ORDER BY driver_order")
    print(" | ".join(d[0] for d in cur.description))
    for r in cur:
        print(" | ".join(str(v) for v in r))


AS_KNOWN = ("SELECT r.run_id, r.known_at, x.value_k FROM run r JOIN run_result x ON x.run_id = r.run_id "
            "WHERE r.run_kind = 'official' AND r.as_of_date = '2026-12-09' AND r.known_at <= :t "
            "AND NOT EXISTS (SELECT 1 FROM run s WHERE s.supersedes = r.run_id AND s.known_at <= :t)")


def as_known():
    c = db()
    for t in ("2026-12-09T20:00:00", "2026-12-10T07:45:00", "2026-12-10T12:00:00"):
        rows = c.execute(AS_KNOWN, {"t": t}).fetchall()
        print(f"official close for business date 2026-12-09 as known at {t}: "
              + (", ".join(f"{r[0]} ({r[2]} thousand, known {r[1]})" for r in rows) or "none yet"))


def _traced(name, edit):
    from irr_walk import run_workflow_traced
    d = json.loads((DATA / name).read_text())
    edit(d)
    out = run_workflow_traced(d)
    print(f"{out['state']} | {out['trace'][-1]['detail']}")


def cutoff():
    _traced("walk_open.json", lambda d: d.__setitem__("knowledge_cutoff", "2026-12-10T10:00:00"))


def superseded():
    _traced("walk_closed.json", lambda d: d["closing_run"].__setitem__("status", "superseded"))


def three_year():
    from irr_walk import load_fixture, revalue_counterfactual as rv
    fx = load_fixture(DATA / "dual_metric_fixture.json")
    o = {"positions": {"LOAN-001": {"maturity_years": 3}}}
    print("three-year loan, +200bp: EARN_SENS_12M=%+.6f  EV_SENS (behavioural)=%+.6f"
          % (rv(fx, "EARN_SENS_12M", 200, o), rv(fx, "EV_SENS", 200, o)))


def mutual():
    from irr_walk import load_fixture, revalue_counterfactual as rv
    fx = load_fixture(DATA / "dual_metric_fixture.json")
    for beta in (0.5, 0.8):
        o = {"positions": {"DEP-001": {"beta": beta}}}
        print("savings pass-through %.1f, +200bp: EARN_SENS_12M=%+.6f  EV_SENS (behavioural)=%+.6f"
              % (beta, rv(fx, "EARN_SENS_12M", 200, o), rv(fx, "EV_SENS", 200, o)))


if __name__ == "__main__":
    {"inventory": inventory, "driver-row": driver_row, "as-known": as_known, "cutoff": cutoff,
     "superseded": superseded, "three-year": three_year, "mutual": mutual}[sys.argv[1]]()
