#!/usr/bin/env python3
"""Derive the Chapter 3 oracle independently of src/irr_walk/risk_sheet.py.

Different route, same definitions: exact rational arithmetic (fractions.Fraction) instead of Decimal, its own CSV
reading, and the engine-side numbers (the XTS sensitivities on the sheet) taken from the Chapter 2 oracle
(data/ch02/oracle.json, itself derived without the engine), not from the engine package.
Derives: unit-conversion table, sign recovery intervals for the executive report, translation checks of every
translated or constant-fx row, the FX bridge, the conference first calculation, and the agreement of the XTS sheet
cells with the Chapter 2 oracle at six decimal places.
Usage: python3 tools/derive_ch03_oracle.py [--check]   (--check compares with data/ch03/oracle.json)
"""
import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D3, D2 = ROOT / "data" / "ch03", ROOT / "data" / "ch02"
RATE = {"decimal": F(1), "pct_points": F(1, 100), "bp": F(1, 10000)}
SCALE = {"unit": F(1), "thousand": F(1000), "mn": F(1000000)}


def rows(name):
    with open(D3 / name, newline="") as fh:
        return list(csv.DictReader(fh))


def q6(x):
    """Fraction -> string at six decimals, half away from zero."""
    n = x * 10 ** 6
    r = (abs(n.numerator) * 2 + n.denominator) // (2 * n.denominator)
    r = r if n >= 0 else -r
    s = f"{abs(r) // 10 ** 6}.{abs(r) % 10 ** 6:06d}"
    return ("-" if r < 0 else "") + s


def money(unit):
    c, s = unit.split("_")
    return c, SCALE[s]


def derive():
    sheet = {r["row_id"]: r for r in rows("daily_risk_sheet.csv")}
    fx = {r["rate_id"]: F(r["rate"]) for r in rows("fx_rates.csv")}
    scen = {r["scenario_id"]: F(r["shock_decimal"]) for r in rows("scenarios.csv")}
    o = {"note": "Derived by tools/derive_ch03_oracle.py with exact fractions, without importing the engine package."}
    o["units"] = {"0.0025 decimal": {u: str(F("0.0025") / RATE[u]) for u in RATE},
                  "0.25 pct_points": {u: str(F("0.25") * RATE["pct_points"] / RATE[u]) for u in RATE},
                  "25 bp": {u: str(F(25) * RATE["bp"] / RATE[u]) for u in RATE}}
    raw = {}
    for k, r in sheet.items():
        v = F(r["value"]) * money(r["value_unit"])[1]
        raw[k] = -v if r["sign_convention"] == "adverse_loss" else v
    o["raw_mn"] = {k: q6(v / 1000000) for k, v in raw.items()}
    # shocks that disagree with the register
    o["shock_mismatches"] = sorted(k for k, r in sheet.items()
                                   if F(r["shock_value"]) * RATE[r["shock_unit"]] != scen[r["scenario_id"]])
    # translation checks: stored translated value vs sum of local parts x rate (group rows add translated parts)
    chk = {}
    for k, r in sheet.items():
        if not r["local_row"]:
            continue
        rate = fx[r["fx_rate_id"]]
        exp = F(0)
        for p in r["local_row"].split("+"):
            part = sheet[p]
            exp += raw[p] / 1000000 * (rate if part["currency_basis"] == "local" else 1)
        chk[k] = {"expected": q6(exp), "stored": q6(raw[k] / 1000000), "diff_micro": str((raw[k] / 1000000 - exp) * 10 ** 6)}
    o["translation"] = chk
    # fx bridge R13 -> R07
    p, n = sheet["R13"], sheet["R07"]
    lp, ln = raw[p["local_row"]] / 1000000, raw[n["local_row"]] / 1000000
    rp, rn = fx[p["fx_rate_id"]], fx[n["fx_rate_id"]]
    loc, tr = (ln - lp) * rn, lp * (rn - rp)
    o["fx_bridge"] = {"local_effect": str(loc), "translation_effect": str(tr), "explained": str(loc + tr),
                      "actual": str(raw["R07"] / 1000000 - raw["R13"] / 1000000),
                      "rounding": str(raw["R07"] / 1000000 - raw["R13"] / 1000000 - loc - tr)}
    # executive recovery
    ex = {}
    for e in rows("executive_report.csv"):
        txt = e["presented_value"].replace(",", "").replace("+", "")
        shown = F(txt) * money(e["presented_unit"])[1]
        places = len(txt.split(".")[1]) if "." in txt else 0
        hw = F(5, 10 ** (places + 1)) * money(e["presented_unit"])[1]
        if e["presentation"] == "shock_minus_base":
            lo, hi = shown - hw, shown + hw
        elif e["presentation"] == "adverse_loss":
            lo, hi = -shown - hw, -shown + hw
        else:
            lo, hi = (-shown - hw, -shown + hw) if shown > hw else (-hw, None)
        target = [k for k, r in sheet.items() if r["sign_convention"] == "shock_minus_base" and r["reporting_date"] == "2026-12-31"
                  and (r["entity_id"], r["currency_basis"], r["scenario_id"], r["metric_id"]) ==
                  (e["entity_id"], e["currency_basis"], e["scenario_id"], e["metric_id"])]
        assert len(target) == 1
        inside = (lo is None or raw[target[0]] >= lo) and (hi is None or raw[target[0]] <= hi)
        floored_zero = e["presentation"] == "adverse_loss_floored" and hi is None
        ex[e["line_id"]] = {"cell": target[0], "lo_mn": None if lo is None else str(lo / 1000000),
                            "hi_mn": None if hi is None else str(hi / 1000000), "consistent": inside,
                            "recoverable": not floored_zero}
    o["exec"] = ex
    # conference
    c = {r["cell_id"]: F(r["value"]) for r in rows("conference_case.csv")}
    o["conference"] = {"sens_monday": str(c["C2"] - c["C1"]), "sens_tuesday": str(c["C4"] - c["C3"]),
                       "change": str((c["C4"] - c["C3"]) - (c["C2"] - c["C1"])),
                       "shocked_alone": str(c["C4"] - c["C2"]), "base_move": str(c["C3"] - c["C1"])}
    # XTS sheet cells against the Chapter 2 oracle (six decimals)
    o2 = json.loads((D2 / "oracle.json").read_text())
    pairs = {"R01": o2["base_12m_up200"]["EARN_SENS"], "R02": o2["base_12m_up200"]["EV_SENS"],
             "R03": o2["base_12m_dn200"]["EARN_SENS"], "R04": o2["base_12m_dn200"]["EV_SENS"],
             "R05": o2["act360_12m_up200"]["EARN_SENS"], "R06": o2["act360_12m_up200"]["EV_SENS"]}
    o["ch02_agreement"] = {k: {"sheet": q6(raw[k] / 1000000), "ch02_oracle": q6(F(v).limit_denominator(10 ** 12)),
                               "agree": q6(raw[k] / 1000000) == q6(F(v).limit_denominator(10 ** 12))} for k, v in pairs.items()}
    return o


def main():
    o = derive()
    path = D3 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        ok = json.dumps(stored, sort_keys=True) == json.dumps(json.loads(json.dumps(o)), sort_keys=True)
        ok = ok and all(v["agree"] for v in o["ch02_agreement"].values())
        print("CH03 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation; sheet agrees with the Chapter 2 oracle)" if ok else "FAIL")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=2) + "\n")
    print("units:", o["units"]["25 bp"], "| conference", o["conference"])
    print("shock mismatches:", o["shock_mismatches"], "| ch02 agreement:", {k: v["agree"] for k, v in o["ch02_agreement"].items()})
    print("fx bridge:", o["fx_bridge"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
