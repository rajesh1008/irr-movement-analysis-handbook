#!/usr/bin/env python3
"""Derive the Chapter 7 oracle independently of src/irr_walk/curves.py.

Different route, same quotes: pillar dates by ordinal arithmetic and its own modified-following roll on the holiday
text list; deposit discount factors as exact Fractions; zero-rate discount factors as exp(-t * log1p(z)); interpolation
written out as formulas in (t, log DF) and (t, annual zero); the 6M x 12M forward as an exact fraction; scenario shifts
applied to annual zero rates at the pillars. Re-projects the Chapter 6 swap's unfixed floating periods from the
Chapter 6 oracle's closing tape and prices that tape on the base and shocked curves.
Usage: python3 tools/derive_ch07_oracle.py [--check]   (--check compares with data/ch07/oracle.json and with the engine)
"""
import csv
import datetime as dt
import json
import math
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D7 = ROOT / "data" / "ch07"
with open(ROOT / "data" / "ch05" / "holidays.csv", newline="") as fh:
    HOL = {r["date"] for r in csv.DictReader(fh)}
with open(D7 / "curve_quotes.csv", newline="") as fh:
    QU = list(csv.DictReader(fh))
SCN = {s["scenario_id"]: s for s in json.loads((D7 / "scenarios.json").read_text())["scenarios"]}
POL = json.loads((D7 / "curve_policy.json").read_text())
PF6 = json.loads((ROOT / "data" / "ch06" / "portfolio.json").read_text())
OR6 = json.loads((ROOT / "data" / "ch06" / "oracle.json").read_text())


def od(s):
    return dt.date.fromisoformat(s).toordinal()


def iso(o):
    return dt.date.fromordinal(o).isoformat()


def bday(o):
    return (o + 6) % 7 < 5 and iso(o) not in HOL


def mf(o):
    x = o
    while not bday(x):
        x += 1
    if iso(x)[:7] != iso(o)[:7]:
        x = o
        while not bday(x):
            x -= 1
    return x


def plus_months(s, k):
    y, m, d = map(int, s.split("-"))
    n = y * 12 + (m - 1) + k
    y2, m2 = n // 12, n % 12 + 1
    o = dt.date(y2, m2, 1).toordinal()
    last = (dt.date(y2 + (m2 == 12), m2 % 12 + 1, 1).toordinal() - o)
    return dt.date(y2, m2, min(d, last)).toordinal()


def pillars(cid):
    rs = [r for r in QU if r["curve_id"] == cid]
    cd = rs[0]["curve_date"]
    out = []
    for r in rs:
        ten = r["tenor"]
        if ten == "ON":
            o = od(cd) + 1
            while not bday(o):
                o += 1
        else:
            o = mf(plus_months(cd, int(ten[:-1]) * (12 if ten.endswith("Y") else 1)))
        n = o - od(cd)
        q = F(r["quote"]) / 100
        if r["instrument"] == "deposit":
            df = 1 / (1 + q * F(n, 365))
            out.append((ten, iso(o), n / 365, float(df), df))
        else:
            out.append((ten, iso(o), n / 365, math.exp(-(n / 365) * math.log1p(float(q))), None))
    return cd, sorted(out, key=lambda p: p[2])


def zero_annual(t, df):
    return math.exp(-math.log(df) / t) - 1


def shift(pl, sid):
    s = SCN[sid]
    out = []
    for ten, d, t, df, ex in pl:
        bp = s["parallel_bp"] if "parallel_bp" in s else s["pillar_bp"][ten]
        z = zero_annual(t, df) + bp / 10000
        out.append((ten, d, t, math.exp(-t * math.log1p(z)), None))
    return out


def df_at(pl, t, method):
    if t <= 0:
        return 1.0
    if t <= pl[0][2] or t >= pl[-1][2]:
        p = pl[0] if t <= pl[0][2] else pl[-1]
        return math.exp(-t * math.log1p(zero_annual(p[2], p[3])))
    for a, b in zip(pl, pl[1:]):
        if a[2] <= t <= b[2]:
            w = (t - a[2]) / (b[2] - a[2])
            if method == "log_df":
                return math.exp(math.log(a[3]) + w * (math.log(b[3]) - math.log(a[3])))
            z = zero_annual(a[2], a[3]) + w * (zero_annual(b[2], b[3]) - zero_annual(a[2], a[3]))
            return math.exp(-t * math.log1p(z))


def fwd(pl, cd, d1, d2, method):
    t1, t2 = (od(d1) - od(cd)) / 365, (od(d2) - od(cd)) / 365
    return (df_at(pl, t1, method) / df_at(pl, t2, method) - 1) / (t2 - t1)


def hg_periods():
    """Unfixed floating periods of HG-0001 on the closing tape: (key, start, end, notional)."""
    sw = next(p for p in PF6["positions"] if p["position_id"] == "HG-0001")
    keys = sorted(k for k in OR6["closing_tape"] if k.startswith("HG-0001|FLT|"))
    unadj = [sw["start"]] + [k.split("|")[3] for k in keys]
    # previous adjusted date: the swap start, then the pay date of each earlier period (from the Chapter 6 oracle tapes)
    pays = {k.split("|")[3]: v[0] for k, v in {**OR6["opening_tape"], **OR6["closing_tape"]}.items() if k.startswith("HG-0001|FLT|")}
    out = []
    for i, k in enumerate(keys):
        u_end = unadj[i + 1]
        u_start = unadj[i] if i > 0 else max(d for d in pays if d < u_end)
        start = pays.get(u_start, u_start)
        nt = F([v for d, v in sw["notional_schedule"] if d <= u_start][-1])
        fixed = u_start in sw["fixings"]
        out.append((k, start, pays[u_end], nt, fixed))
    return out


def tape_pv(pl, cd, method):
    proj = {k: (s, e, nt) for k, s, e, nt, fixed in hg_periods() if not fixed}
    tot = 0.0
    for k, (pay, amt) in OR6["closing_tape"].items():
        if k in proj:
            s, e, nt = proj[k]
            a = float(nt) * fwd(pl, cd, s, e, method) * (od(e) - od(s)) / 365
        else:
            a = float(amt)
        tot += a * df_at(pl, (od(pay) - od(cd)) / 365, method)
    return tot


def derive():
    out = {"curves": {}}
    for cid in sorted({r["curve_id"] for r in QU}):
        cd, pl = pillars(cid)
        out["curves"][cid] = {p[0]: [p[1], round(p[2], 12), round(p[3], 12)] for p in pl}
    cda, pa = pillars("CRV-XTS-20270128")
    cdb, pb = pillars("CRV-XTS-20270129")
    bps = {a[0]: (zero_annual(b[2], b[3]) - zero_annual(a[2], a[3])) * 1e4 for a, b in zip(pa, pb)}
    mean = sum(bps.values()) / len(bps)
    out["diff"] = {"bp": {k: round(v, 8) for k, v in bps.items()}, "mean_bp": round(mean, 8),
                   "pillar_alerts": [k for k, v in bps.items() if abs(v) >= POL["pillar_alert_bp"]], "average_alert": abs(mean) >= POL["average_alert_bp"]}
    p6, p12 = pb[3], pb[4]
    n6, n12 = round(p6[2] * 365), round(p12[2] * 365)
    f = (p6[4] / p12[4] - 1) / F(n12 - n6, 365)
    out["forward_6x12_exact"] = f"{f.numerator}/{f.denominator}"
    out["hg_forwards"] = {}
    for k, s, e, nt, fixed in hg_periods():
        if not fixed:
            out["hg_forwards"][k] = {m: round(fwd(pb, cdb, s, e, m), 12) for m in ("log_df", "linear_zero")}
    out["twist_offgrid"] = {m: round(fwd(shift(pb, "SCN-TWIST-STEEP"), cdb, "2027-10-29", "2028-01-31", m), 12) for m in ("log_df", "linear_zero")}
    out["tape_pv"] = {"base": round(tape_pv(pb, cdb, "log_df"), 6), "on_28_jan_curve": round(tape_pv(pa, cda, "log_df"), 6)}
    for sid in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP", "SCN-SHORT-UP-100"):
        out["tape_pv"][sid] = round(tape_pv(shift(pb, sid), cdb, "log_df"), 6)
    return out


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import cash_flows as cf, curves as cv
    from irr_walk.close_calendar import Calendar
    cal = Calendar.load(ROOT / "data" / "ch05")
    q = cv.load_quotes(D7 / "curve_quotes.csv")
    ok = True
    for cid, pl in o["curves"].items():
        c = cv.build(q, cid, cal)
        for ten, d, t, df in c.pillars:
            ok &= pl[ten][0] == d.isoformat() and abs(pl[ten][1] - t) < 1e-12 and abs(pl[ten][2] - df) < 1e-12
    a, b = cv.build(q, "CRV-XTS-20270128", cal), cv.build(q, "CRV-XTS-20270129", cal)
    d = cv.curve_diff(a, b, POL)
    ok &= all(abs(r["bp"] - o["diff"]["bp"][r["tenor"]]) < 1e-6 for r in d["rows"]) and d["flags"] == o["diff"]["pillar_alerts"]
    ok &= abs(d["mean_bp"] - o["diff"]["mean_bp"]) < 1e-6 and d["average_alert"] == o["diff"]["average_alert"]
    fr = F(o["forward_6x12_exact"])
    ok &= abs(b.forward(b.pillars[3][1], b.pillars[4][1]) - float(fr)) < 1e-12
    pf = cf.load_portfolio(ROOT / "data" / "ch06")
    ev = cf.load_events(ROOT / "data" / "ch06" / "events.csv", pf)
    rows = cf.tape(pf, pf["closing_date"], ev)
    for r in rows:
        if r["key"] in o["hg_forwards"]:
            for m in ("log_df", "linear_zero"):
                ok &= abs(b.with_method(m).forward(r["accrual_start"], r["accrual_end"]) - o["hg_forwards"][r["key"]][m]) < 1e-12
    ok &= abs(cv.pv(cv.project_floating(rows, b, {}), b) - o["tape_pv"]["base"]) < 1e-6
    ok &= abs(cv.pv(cv.project_floating(rows, a, {}), a) - o["tape_pv"]["on_28_jan_curve"]) < 1e-6
    scn = cv.load_scenarios(D7 / "scenarios.json")
    for sid in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP", "SCN-SHORT-UP-100"):
        s = b.shifted(scn[sid])
        ok &= abs(cv.pv(cv.project_floating(rows, s, {}), s) - o["tape_pv"][sid]) < 1e-6
    tw = b.shifted(scn["SCN-TWIST-STEEP"])
    for m in ("log_df", "linear_zero"):
        ok &= abs(tw.with_method(m).forward(dt.date(2027, 10, 29), dt.date(2028, 1, 31)) - o["twist_offgrid"][m]) < 1e-12
    return bool(ok)


def main():
    o = derive()
    path = D7 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        same = stored == json.loads(json.dumps(o))
        eng = engine_agrees(o)
        print(f"curves {len(o['curves'])}; diff mean {o['diff']['mean_bp']:+.4f} bp, alerts {o['diff']['pillar_alerts']}; 6M x 12M forward {float(F(o['forward_6x12_exact'])) * 100:.6f}% (exact {o['forward_6x12_exact']})")
        print(f"tape PV base {o['tape_pv']['base']:,.2f}; " + "; ".join(f"{k} {v:,.2f}" for k, v in o["tape_pv"].items() if k != "base"))
        ok = same and eng
        print("CH07 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation; engine agrees within 1e-12 on curves and forwards, 1e-6 on PV)" if ok else f"FAIL (stored={same}, engine={eng})")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=1) + "\n")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
