#!/usr/bin/env python3
"""Derive the Chapter 9 oracle independently of src/irr_walk/earnings.py.

A different route to EARN_SENS_12M: the oracle never computes an income level. It lists only the amounts whose rate
can differ between the two legs of a pair (unfixed swap periods from the Chapter 7 oracle, unfixed periods of the
commercial floating loan on its own schedule, the administered deposit after its lag, and principal replaced inside the
horizon from the Chapter 6 oracle's closing tape) and sums amount x (shock rate - base rate) x days / 365 for each.
Fixed contractual lines and internal transfers contribute nothing by construction, so the engine must agree with a
calculation that does not contain them. Curves come from tools/derive_ch07_oracle.py, which never imports the engine.
Usage: python3 tools/derive_ch09_oracle.py [--check]
"""
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D9 = ROOT / "data" / "ch09"
spec = importlib.util.spec_from_file_location("o7", ROOT / "tools" / "derive_ch07_oracle.py")
O7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O7)
OR6 = json.loads((ROOT / "data" / "ch06" / "oracle.json").read_text())
BOOK = json.loads((D9 / "book_policy.json").read_text())
COMM = json.loads((D9 / "commercial_book.json").read_text())["positions"][0]
PAIRS = {p["pair_id"]: p for p in json.loads((D9 / "scenario_pairs.json").read_text())["pairs"]}
ASOF, HEND = "2027-01-29", "2028-01-29"
CURVE = "CRV-XTS-20270129"


def days(a, b):
    return O7.od(b) - O7.od(a)


def plus(s, k):
    return O7.iso(O7.plus_months(s, k))


def curve_for(sid):
    cd, pl = O7.pillars(CURVE)
    if sid in ("SCN-BASE", "SCN-ZERO-SHAPED"):
        return cd, pl
    return cd, O7.shift(pl, sid)


def deltas(sid, beta=0.2, lag=3, floor=0.0):
    cd, pb = curve_for("SCN-BASE")
    _, ps = curve_for(sid)
    f = lambda p, a, b: O7.fwd(p, cd, a, b, "log_df")
    out = {}
    # swap: unfixed floating periods (receive), pro rata to the horizon
    for k, s, e, nt, fixed in O7.hg_periods():
        if fixed or s <= ASOF:
            continue
        ov = days(s, min(e, HEND))
        if ov > 0:
            out[k] = float(nt) * (f(ps, s, e) - f(pb, s, e)) * ov / 365
    # commercial floating loan: periods whose fixing date is after the as-of date
    prev, k = COMM["start"], 0
    while True:
        k += 1
        end = O7.iso(O7.mf(O7.od(plus(COMM["start"], 3 * k))))
        s, e, prev = prev, end, end
        if s >= HEND:
            break
        if s > ASOF:
            out[f"LN-0005|{s}"] = float(COMM["principal"]) * (f(ps, s, e) - f(pb, s, e)) * days(s, min(e, HEND)) / 365
    # administered deposit after its lag, floored
    per = [(plus(ASOF, j), plus(ASOF, j + 1)) for j in range(12)]
    anchor = f(pb, *per[0])
    rate = lambda p, j: max(floor, 0.005 + beta * ((f(p, *per[j - lag]) if j >= lag else anchor) - anchor))
    out["DP-0002"] = -sum(1430000.0 * (rate(ps, j) - rate(pb, j)) * days(*per[j]) / 365 for j in range(12))
    # replacement of principal paid inside the horizon
    for key, (pay, amt) in OR6["closing_tape"].items():
        if "|PRIN|" in key and "ON_DEMAND" not in key and ASOF < pay < HEND:
            out[key] = float(amt) * (f(ps, pay, HEND) - f(pb, pay, HEND)) * days(pay, HEND) / 365
    return out


def derive():
    o = {"pairs": {}}
    for pid, p in PAIRS.items():
        if "shock_params_date" in p:
            continue
        d = deltas(p["shock"])
        o["pairs"][pid] = {"earn_sens_12m": round(sum(d.values()), 2), "items": len(d)}
    o["missing_transition"] = round(sum(deltas("SCN-PAR-UP-200", beta=0.4).values()) - sum(deltas("SCN-PAR-UP-200").values()), 2)
    o["twist_beta_grid"] = {str(b): round(sum(deltas("SCN-TWIST-STEEP", beta=b).values()), 2) for b in (0.0, 0.4, 0.6, 1.0)}
    o["short_beta_grid"] = {str(b): round(sum(deltas("SCN-SHORT-UP-100", beta=b).values()), 2) for b in (0.0, 0.6, 0.7, 1.0)}
    return o


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import earnings as er
    book = er.Book(D9)
    ok = True
    for pid, v in o["pairs"].items():
        r = er.run_pair(book, pid)
        ok &= abs(r["consolidation"]["delta"] - v["earn_sens_12m"]) <= 0.02
        if pid.startswith("PAIR-IDENTITY"):
            ok &= all(x["delta"] == 0.0 for x in r["rows"]) and v["earn_sens_12m"] == 0
    c = er.chain(book, "PCM")
    ok &= abs(c["steps"][-1]["contribution"] - o["missing_transition"]) <= 0.02
    for b, v in o["twist_beta_grid"].items():
        ok &= abs(er.run_pair(book, "PAIR-TWIST-STEEP", beta=float(b))["consolidation"]["delta"] - v) <= 0.02
    for b, v in o["short_beta_grid"].items():
        ok &= abs(er.run_pair(book, "PAIR-SHORT-UP-100", beta=float(b))["consolidation"]["delta"] - v) <= 0.02
    return bool(ok)


def main():
    o = derive()
    path = D9 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        same = stored == json.loads(json.dumps(o))
        eng = engine_agrees(o)
        for pid, v in o["pairs"].items():
            print(f"{pid:<21} rate-dependent items {v['items']:>2}  EARN_SENS_12M {v['earn_sens_12m']:>+11,.2f}")
        print(f"missing model-version transition (beta 0.2 -> 0.4 on PAIR-PAR-UP-200): {o['missing_transition']:+,.2f}")
        print(f"twist by beta {o['twist_beta_grid']}; short-up by beta {o['short_beta_grid']}")
        ok = same and eng
        print("CH09 ORACLE CHECK:", "PASS (stored oracle equals a fresh delta-only derivation; engine agrees within 0.02 and is exactly zero on every line of the identity pairs)" if ok else f"FAIL (stored={same}, engine={eng})")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=1) + "\n")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
