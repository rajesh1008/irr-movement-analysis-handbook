#!/usr/bin/env python3
"""Generate the synthetic fixtures of Chapters 16 and 17 (The Interest Rate Risk Movement Analysis Handbook,
Rajesh Ranjan Mahapatra). Deterministic: Python's seeded Mersenne Twister, no external data.

Writes data/ch16/{history.csv, segments.csv, breaks.csv, incidents.csv} and data/ch17/{sources.csv, reference.csv, events.csv}.
The policy files are written by hand and are not touched here. Every figure is invented for teaching.
Usage: python3 tools/make_ch16_fixtures.py
"""
import csv
import datetime as dt
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D16, D17 = ROOT / "data" / "ch16", ROOT / "data" / "ch17"


class Lcg:
    """Seeded noise from Python's Mersenne Twister (random.Random(seed).random() is reproducible across versions)."""
    def __init__(self, seed):
        self.r = random.Random(seed)

    def u(self):
        return self.r.random()

    def noise(self):
        """Sum of twelve uniforms minus six: mean 0, variance 1, bounded at 6 (Irwin-Hall)."""
        return sum(self.u() for _ in range(12)) - 6.0


HOLIDAYS = {dt.date(2026, 12, 25), dt.date(2027, 1, 1)}


def bdays(a, b):
    d, out = a, []
    while d <= b:
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


START, END = dt.date(2026, 6, 1), dt.date(2027, 2, 1)
DAYS = bdays(START, END)
MONTH_END = {d for i, d in enumerate(DAYS) if i + 1 == len(DAYS) or DAYS[i + 1].month != d.month}
MONTH_END.discard(END)
BREAK = dt.date(2026, 11, 2)
LAUNCH = dt.date(2027, 1, 25)

INCIDENTS = {
    (dt.date(2026, 6, 17), "MTG-FIXED"): (-21000.00, "INC-0617", "prepayment parameter loaded with the wrong unit"),
    (dt.date(2026, 10, 14), "DEP-SIGHT"): (-150000.00, "INC-1014", "deposit feed delivered twice"),
    (dt.date(2026, 11, 20), "SME-LOAN"): (-60000.00, "INC-1120", "loan book mapped to the wrong segment"),
    (dt.date(2026, 12, 15), "MTG-FIXED"): (-6500.00, "INC-1215", "position feed incomplete: 397 of 412 rows"),
    (dt.date(2027, 1, 20), "MTG-FIXED"): (-48000.00, "INC-0120", "behavioural run used a superseded prepayment curve"),
    (dt.date(2027, 2, 1), "DEP-TERM"): (3100.00, "INC-0201", "deposit pricing curve stale: the 29 January curve was reused"),
}
OVERRIDE = {
    (dt.date(2027, 1, 13), "BOND-HTM"): 350.00,
    (dt.date(2027, 2, 1), "MTG-FIXED"): -1250000.00,
    (dt.date(2027, 2, 1), "MTG-GREEN"): 22000.00,
}


def r2(x):
    return f"{round(x, 2):.2f}"


def history():
    rng = Lcg(2026)
    rows = []
    for d in DAYS:
        me = d in MONTH_END
        # MTG-FIXED: runoff drift with no seasonality
        rows.append((d, "MTG-FIXED", -1500 + 3000 * rng.noise()))
        # DEP-SIGHT: salary inflow at month end, spent down during the month
        rows.append((d, "DEP-SIGHT", (380000 + 25000 * rng.noise()) if me else (-18000 + 4000 * rng.noise())))
        # DEP-TERM: method change on BREAK (contractual to behavioural maturities) changes level and dispersion
        rows.append((d, "DEP-TERM", (500 + 2000 * rng.noise()) if d < BREAK else (3000 + 8000 * rng.noise())))
        # SME-LOAN: reported on Fridays only (sparse)
        z = rng.noise()
        if d.weekday() == 4:
            rows.append((d, "SME-LOAN", 1000 + 8000 * z))
        # BOND-HTM: a held-to-maturity bond with no daily movement
        rows.append((d, "BOND-HTM", 0.0))
        # MTG-GREEN: a new product launched on LAUNCH
        z = rng.noise()
        if d >= LAUNCH:
            rows.append((d, "MTG-GREEN", 20000 + 3000 * z))
    out = []
    for d, s, v in rows:
        k = (d, s)
        if k in INCIDENTS:
            v = INCIDENTS[k][0]
        if k in OVERRIDE:
            v = OVERRIDE[k]
        out.append({"business_date": d.isoformat(), "segment": s, "movement": r2(v),
                    "month_end": "Y" if d in MONTH_END else "N"})
    return out


def write(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def sources():
    """Feeds per business day with a canonical payload (so that a hash can be taken), plus a reference fixing.

    CRV-XTS is the market curve and CRV-DEP the deposit pricing curve; both follow the 1-year fixing. POS-MTG, POS-DEP and
    POS-SME are position feeds (POS-SME on Fridays only) and BEH-REGISTER the behavioural parameter register.
    Planted defects: POS-MTG delivers 397 of 412 rows on 15 December 2026; on 1 February 2027 CRV-DEP repeats the payload
    and timestamp of 29 January while the market moves by 8 basis points.
    """
    rng = Lcg(1701)
    rows, ref = [], []
    level = 3.9000
    prev = {}
    for i, d in enumerate(DAYS):
        step = 0.08 if d == END else round(0.01 * round(rng.noise() * 1.5), 4)
        level = round(level + step, 4)
        ds = d.isoformat()
        xts = f"1Y={level:.4f};2Y={level - 0.03:.4f};5Y={level - 0.07:.4f}"
        dep = f"TD3M={level - 0.45:.4f};TD1Y={level - 0.30:.4f};TD2Y={level - 0.25:.4f}"
        feeds = [("CRV-XTS", f"{ds}T18:05:00", xts, 3, 3), ("CRV-DEP", f"{ds}T18:20:00", dep, 3, 3)]
        if d == END:
            feeds[1] = ("CRV-DEP", prev["CRV-DEP"][0], prev["CRV-DEP"][1], 3, 3)
        mtg = 397 if d == dt.date(2026, 12, 15) else 412
        feeds.append(("POS-MTG", f"{ds}T19:10:00", f"mortgage positions {ds} rows={mtg}", mtg, 412))
        feeds.append(("POS-DEP", f"{ds}T19:12:00", f"deposit positions {ds} rows=388", 388, 388))
        if d.weekday() == 4:
            feeds.append(("POS-SME", f"{ds}T19:40:00", f"business loan positions {ds} rows=96", 96, 96))
        feeds.append(("BEH-REGISTER", f"{ds}T17:30:00",
                      "PRM-BETA-IA v2;PRM-CPR v3" if d >= dt.date(2026, 9, 1) else "PRM-BETA-IA v1;PRM-CPR v3", 2, 2))
        for src, as_of, payload, n, e in feeds:
            rows.append({"business_date": ds, "source": src, "as_of": as_of, "payload": payload, "rows": str(n),
                         "expected_rows": str(e)})
            prev[src] = (as_of, payload)
        ref.append({"business_date": ds, "fixing_1y": f"{level:.4f}"})
    return rows, ref


def main():
    h = history()
    write(D16 / "history.csv", h, ["business_date", "segment", "movement", "month_end"])
    write(D16 / "segments.csv", [
        {"segment": "MTG-FIXED", "description": "fixed-rate mortgages, retail", "unit": "XTS", "balance": "2400000000",
         "floor_abs": "1000.00", "seasonal": "none", "peer": "", "launch": "", "sources": "CRV-XTS|POS-MTG|BEH-REGISTER", "owner": "MORTGAGE-DESK"},
        {"segment": "DEP-SIGHT", "description": "sight deposits, retail", "unit": "XTS", "balance": "1800000000",
         "floor_abs": "1000.00", "seasonal": "month_end", "peer": "", "launch": "", "sources": "CRV-XTS|POS-DEP|BEH-REGISTER", "owner": "DEPOSIT-DESK"},
        {"segment": "DEP-TERM", "description": "term deposits, retail", "unit": "XTS", "balance": "900000000",
         "floor_abs": "1000.00", "seasonal": "none", "peer": "", "launch": "", "sources": "CRV-DEP|POS-DEP", "owner": "DEPOSIT-DESK"},
        {"segment": "SME-LOAN", "description": "small business loans, reported weekly", "unit": "XTS", "balance": "300000000",
         "floor_abs": "1000.00", "seasonal": "none", "peer": "", "launch": "", "sources": "CRV-XTS|POS-SME", "owner": "BUSINESS-DESK"},
        {"segment": "BOND-HTM", "description": "held-to-maturity bond", "unit": "XTS", "balance": "150000000",
         "floor_abs": "500.00", "seasonal": "none", "peer": "", "launch": "", "sources": "CRV-XTS", "owner": "TREASURY-DESK"},
        {"segment": "MTG-GREEN", "description": "energy-efficient home mortgage, new product", "unit": "XTS", "balance": "60000000",
         "floor_abs": "1000.00", "seasonal": "none", "peer": "MTG-FIXED", "launch": LAUNCH.isoformat(), "sources": "CRV-XTS|POS-MTG|BEH-REGISTER",
         "owner": "MORTGAGE-DESK"},
    ], ["segment", "description", "unit", "balance", "floor_abs", "seasonal", "peer", "launch", "sources", "owner"])
    write(D16 / "breaks.csv", [{"segment": "DEP-TERM", "break_date": BREAK.isoformat(), "id": "BRK-DEPTERM-1",
                                "reason": "maturity method changed from contractual to behavioural"}],
          ["segment", "break_date", "id", "reason"])
    kinds = {"INC-1215": "SOURCE", "INC-0201": "SOURCE"}
    write(D16 / "incidents.csv", [{"business_date": d.isoformat(), "segment": s, "id": v[1], "kind": kinds.get(v[1], "MOVEMENT"),
                                   "description": v[2]} for (d, s), v in sorted(INCIDENTS.items())],
          ["business_date", "segment", "id", "kind", "description"])
    src, ref = sources()
    write(D17 / "sources.csv", src, ["business_date", "source", "as_of", "payload", "rows", "expected_rows"])
    write(D17 / "reference.csv", ref, ["business_date", "fixing_1y"])
    write(D17 / "events.csv", [
        {"event_id": "EVT-SEC-0201", "business_date": "2027-02-01", "segment": "MTG-FIXED", "expected": "-1246800.00",
         "description": "planned sale of a mortgage pool to a securitisation vehicle", "approved_by": "ALCO-2027-01"},
        {"event_id": "EVT-GRN-0125", "business_date": "2027-01-25", "segment": "MTG-GREEN", "expected": "20000.00",
         "description": "launch of the energy-efficient mortgage", "approved_by": "PRODUCT-COMMITTEE-2026-12"},
    ], ["event_id", "business_date", "segment", "expected", "description", "approved_by"])
    print(f"wrote {len(h)} history rows over {len(DAYS)} business days; month ends {len(MONTH_END)}; sources {len(src)}")


if __name__ == "__main__":
    main()
