#!/usr/bin/env python3
"""Write the Chapter 18 fixtures into data/ch18 (synthetic; The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Deterministic: no randomness; the weekly migration series uses a fixed noise pattern. runs.csv records the production figure of each
run; the figure of RUN-0201R carries an unexplained difference that no manifest slot can account for.
Usage: PYTHONPATH=src python3 tools/make_ch18_fixtures.py
"""
import csv
import json
from datetime import date, timedelta
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch18"
D.mkdir(exist_ok=True)

policy = {
    "notes": "Synthetic root-cause fixture for Chapter 18 (Rajesh Ranjan Mahapatra). Not calibrated to any institution.",
    "shock_pct": "1.00",
    "cap_margin": {"SIGHT": "2.00", "NOTICE": "0.60", "TERM": "0.05"},
    "releases": {"R2.4": {"term_rule": "months30", "note": "remaining life in whole 30-day months"},
                 "R2.5": {"term_rule": "days365", "note": "remaining life in actual days over 365"}},
    "verdict": {"support_min": "0.25", "refute_max": "0.05"},
}
(D / "policy.json").write_text(json.dumps(policy, indent=1, sort_keys=True) + "\n")

TERMS = {  # cohort: (balance, rate, days to maturity)
    "0129": {"T03": (150, "3.05", 75), "T06": (220, "3.15", 160), "T09": (190, "3.20", 255), "T12": (200, "3.30", 340), "T24": (140, "3.40", 600)},
    "0201": {"T03": (120, "3.05", 72), "T06": (200, "3.15", 157), "T09": (180, "3.20", 252), "T12": (200, "3.30", 337), "T24": (140, "3.40", 597)},
    "0831": {"T03": (150, "3.05", 70), "T06": (210, "3.15", 150), "T09": (200, "3.20", 250), "T12": (210, "3.30", 330), "T24": (130, "3.40", 610)},
}
DEMAND = {"0129": (1800, 520), "0201": (1800, 580), "0831": (2230, 40), "0930": (2160, 110)}
TERMS["0930"] = TERMS["0831"]
rows = []
for pid in ("0129", "0201", "0831", "0930"):
    s, n = DEMAND[pid]
    rows.append((f"POS-{pid}", "SIGHT", "SIGHT", s * 10**6, "0.60", 0))
    rows.append((f"POS-{pid}", "NOTICE", "NOTICE", n * 10**6, "2.10", 0))
    for c, (b, r, dd) in TERMS[pid].items():
        rows.append((f"POS-{pid}", c, "TERM", b * 10**6, r, dd))
with open(D / "positions.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["pos_id", "cohort", "product", "balance", "rate_pct", "days"])
    w.writerows(rows)

curves = {"CRV-DEP-0129": ("2027-01-29T18:20:00", "3.1600", "3.3100", "3.3600"),
          "CRV-DEP-0201": ("2027-02-01T18:20:00", "3.2400", "3.3900", "3.4400"),
          "CRV-DEP-CONF": ("2026-08-31T18:20:00", "3.1600", "3.3100", "3.3600")}
with open(D / "curves.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["curve_id", "known_at", "tenor", "rate"])
    for k, (t, a, b, c) in curves.items():
        for ten, v in (("TD3M", a), ("TD1Y", b), ("TD2Y", c)):
            w.writerow([k, t, ten, v])

with open(D / "betas.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["beta_id", "product", "beta"])
    for bid, vals in (("PRM-BETA-IA-v1", {"SIGHT": "0.20", "NOTICE": "0.40", "TERM": "0.95"}),
                      ("PRM-BETA-IA-v2", {"SIGHT": "0.21", "NOTICE": "0.45", "TERM": "0.95"})):
        for p, v in vals.items():
            w.writerow([bid, p, v])

states = {
    "S-0129": {"POSITIONS": "POS-0129", "CURVES": "CRV-DEP-0129", "BETA": "PRM-BETA-IA-v2", "CODE": "R2.4"},
    "S-0201": {"POSITIONS": "POS-0201", "CURVES": "CRV-DEP-0201", "BETA": "PRM-BETA-IA-v2", "CODE": "R2.5"},
    "S-0201-STALE": {"POSITIONS": "POS-0201", "CURVES": "CRV-DEP-0129", "BETA": "PRM-BETA-IA-v2", "CODE": "R2.5"},
    "C-0831": {"POSITIONS": "POS-0831", "CURVES": "CRV-DEP-CONF", "BETA": "PRM-BETA-IA-v1", "CODE": "R2.4"},
    "C-0930": {"POSITIONS": "POS-0930", "CURVES": "CRV-DEP-CONF", "BETA": "PRM-BETA-IA-v2", "CODE": "R2.4"},
}
(D / "states.json").write_text(json.dumps(states, indent=1, sort_keys=True) + "\n")

hyp = {"preferred": "H1", "hypotheses": [
    {"id": "H1", "label": "curve update", "slot": "CURVES",
     "signature": "only the term cohorts move when only the curve is swapped, because only their ceiling is binding",
     "falsifier": "the frozen rerun that swaps only the curve explains less than half of the movement",
     "falsify_share": "0.50"},
    {"id": "H2", "label": "deposit migration", "slot": "POSITIONS",
     "signature": "the total balance is conserved while the mix moves from term cohorts to the notice cohort",
     "falsifier": "the frozen rerun that swaps only the positions explains less than 15 per cent of the movement",
     "falsify_share": "0.15"},
    {"id": "H3", "label": "code release", "slot": "CODE",
     "signature": "running the new release on the frozen opening inputs changes the opening figure",
     "falsifier": "the new release on the frozen opening inputs changes the figure by less than 2 per cent of the movement",
     "falsify_share": "0.02", "falsify_mode": "changes"},
    {"id": "H4", "label": "behavioural register", "slot": "BETA",
     "signature": "the pass-through of the sight and notice cohorts differs between the two registers",
     "falsifier": "the frozen rerun that swaps only the register changes the figure by less than 5 per cent of the movement",
     "falsify_share": "0.05", "falsify_mode": "changes"},
]}
(D / "hypotheses.json").write_text(json.dumps(hyp, indent=1, sort_keys=True) + "\n")

# weekly migration series: Monday week starts 2026-09-07 .. 2027-01-25
ref = {}
for r in csv.DictReader(open(ROOT / "data" / "ch17" / "reference.csv")):
    ref[r["business_date"]] = F(r["fixing_1y"])
noise = [3, -2, 5, -4, 1, 0, -3, 4, -1, 2]
start = date(2026, 9, 7)
rate_steps = [(date(2026, 9, 7), "2.10"), (date(2026, 11, 2), "2.25"), (date(2026, 12, 7), "2.40")]
out, prev_spread = [], None
for i in range(21):
    wk = start + timedelta(days=7 * i)
    nr = [r for d0, r in rate_steps if d0 <= wk][-1]
    spread = F(nr) - F("0.60")
    base_sp = prev_spread if prev_spread is not None else spread
    mig = int(base_sp * 11_700_000) + noise[i % 10] * 100_000
    day = wk
    while day.isoformat() not in ref:
        day -= timedelta(days=1)
    out.append([wk.isoformat(), "0.60", nr, f"{float(ref[day.isoformat()]):.4f}", mig])
    prev_spread = spread
with open(D / "migration.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["week", "sight_rate", "notice_rate", "market_1y", "migrated_in"])
    w.writerows(out)

# runs.csv: recorded production figures (replay plus a stated residual)
from irr_walk import rootcause as rc  # noqa: E402
(D / "runs.csv").write_text("run_id,state,purpose,produced_at,recorded\n")
c = rc.Case(D)
extra = {"RUN-0129": F(0), "RUN-0201S": F(0), "RUN-0201R": F("118.40"), "RUN-0831": F(0), "RUN-0930": F(0)}
meta = [("RUN-0129", "S-0129", "opening close of 29 January", "2027-01-29T19:30:00"),
        ("RUN-0201S", "S-0201-STALE", "close of 1 February with the stale deposit curve", "2027-02-01T19:30:00"),
        ("RUN-0201R", "S-0201", "rerun of 1 February with the refreshed deposit curve and release R2.5", "2027-02-02T09:10:00"),
        ("RUN-0831", "C-0831", "month-end of 31 August", "2026-08-31T19:30:00"),
        ("RUN-0930", "C-0930", "month-end of 30 September", "2026-09-30T19:30:00")]
with open(D / "runs.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["run_id", "state", "purpose", "produced_at", "recorded"])
    for rid, st, pu, at in meta:
        v = c.value(c.state(st)) + extra[rid]
        w.writerow([rid, st, pu, at, f"{float(v):.2f}"])
print("fixtures written to", D)
