#!/usr/bin/env python3
"""Derive the Chapter 2 oracle independently of src/irr_walk/two_clocks.py.

Different routes, same definitions:
- Earnings: a day-by-day loop. Each accrual day D in (d0, dH] earns balance x rate(D) / basis, where
  rate(D) comes from a schedule this script builds from month ends (first of next month minus a day).
- Value: par plus the present value of each period's margin of coupon over the forward rate,
  PV = N + N * sum_i (coupon_i - (DF(a_i)/DF(b_i) - 1)) * DF(b_i), a telescoping identity, instead of
  discounting the calendar flow by flow.
- Curves: its own linear interpolation of annually compounded zero rates.
Usage: python3 tools/derive_ch02_oracle.py [--check]   (--check compares with data/ch02/oracle.json)
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D2 = ROOT / "data" / "ch02"
ONE = dt.timedelta(days=1)


def d(s):
    y, m, dd = (int(x) for x in s.split("-"))
    return dt.date(y, m, dd)


def month_end(y, m):
    y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
    return dt.date(y2, m2, 1) - ONE


def months_from(start, k):
    idx = start.year * 12 + start.month - 1 + k
    return month_end(idx // 12, idx % 12 + 1)


def zero(pillars, t):
    pts = sorted(pillars)
    if t <= pts[0][0]:
        return pts[0][1]
    for i in range(1, len(pts)):
        if t <= pts[i][0]:
            (a, ra), (b, rb) = pts[i - 1], pts[i]
            return ra + (rb - ra) * (t - a) / (b - a)
    return pts[-1][1]


def df(pillars, shift, t):
    return (1 + zero(pillars, t) + shift) ** (-t)


def schedule(p):
    s, m, k = d(p["start"]), d(p["maturity"]), p["pay_months"]
    out, i = [s], 1
    while out[-1] < m:
        out.append(min(months_from(s, i * k), m))
        i += 1
    return list(zip(out, out[1:]))


def basis(p):
    return 360.0 if p.get("day_count") == "ACT/360" else 365.0


def fixed_rate(p, ps, d0, shift):
    r = p.get("reset")
    if r and ps >= d(r["date"]):
        return r["base_rate"] + r.get("beta", 1.0) * shift
    return p["rate"]


def demand_base(p, pillars):
    return p["base_rate"] if "base_rate" in p else zero(pillars, 0) + p.get("spread", 0.0)


def nii(p, d0, dH, pillars, shift):
    total, day = 0.0, d0 + ONE
    sched = schedule(p) if p["kind"] == "fixed" else None
    while day <= dH:
        if p["kind"] == "demand":
            rate = demand_base(p, pillars) + p.get("beta", 1.0) * shift
        else:
            hit = [ps for ps, pe in sched if ps < day <= pe]
            rate = fixed_rate(p, hit[0], d0, shift) if hit else p.get("replacement_rate", p["rate"]) + shift
        total += p["balance"] * rate / basis(p)
        day += ONE
    return total


def pv(p, d0, pillars, shift):
    n = p["balance"]
    t = lambda x: (x - d0).days / 365.0
    if p["kind"] == "demand":
        last = d0 if d0 == month_end(d0.year, d0.month) else month_end(*((d0.year - 1, 12) if d0.month == 1 else (d0.year, d0.month - 1)))
        base = demand_base(p, pillars)
        coupon = ((d0 - last).days * base + 1 * (base + p.get("beta", 1.0) * shift)) / basis(p)
        b = d0 + ONE
        fwd = df(pillars, shift, 0.0) / df(pillars, shift, t(b)) - 1
        return n + n * (coupon - fwd) * df(pillars, shift, t(b))
    acc = n
    for ps, pe in schedule(p):
        if pe <= d0:
            continue
        coupon = fixed_rate(p, ps, d0, shift) * (pe - ps).days / basis(p)
        a = max(ps, d0)
        fwd = df(pillars, shift, t(a)) / df(pillars, shift, t(pe)) - 1
        acc += n * (coupon - fwd) * df(pillars, shift, t(pe))
    return acc


def sign(p):
    return 1 if p["side"] == "asset" else -1


def alive(fx, d0):
    return [p for p in fx["positions"] if p["kind"] == "demand" or d(p["maturity"]) > d0]


def sheet(fx, d0s, months, shift, curve):
    d0 = d(d0s)
    dH = months_from(d0, months) if d0 == month_end(d0.year, d0.month) else None
    pil = fx["market_curves"][curve]["pillars"]
    rows = {}
    for p in alive(fx, d0):
        s = sign(p)
        rows[p["position_id"]] = {
            "earn_sens": s * (nii(p, d0, dH, pil, shift) - nii(p, d0, dH, pil, 0.0)),
            "ev_sens": s * (pv(p, d0, pil, shift) - pv(p, d0, pil, 0.0)),
            "pv_base": s * pv(p, d0, pil, 0.0), "nii_base": s * nii(p, d0, dH, pil, 0.0)}
    return {"days": (dH - d0).days, "rows": rows,
            "EARN_SENS": sum(r["earn_sens"] for r in rows.values()),
            "EV_SENS": sum(r["ev_sens"] for r in rows.values()),
            "EV": sum(r["pv_base"] for r in rows.values()),
            "NII_base": sum(r["nii_base"] for r in rows.values())}


def derive():
    fx = {k: json.loads((D2 / f"{k}_fixture.json").read_text()) for k in
          ("two_clocks", "sign_split", "mutual_fix_end", "cross_border_act360")}
    tcx = fx["two_clocks"]
    o = {"note": "Derived by tools/derive_ch02_oracle.py without importing irr_walk. XTS mn.",
         "base_12m_up200": sheet(tcx, "2026-12-31", 12, 0.02, "CRV-20261231"),
         "base_12m_dn200": sheet(tcx, "2026-12-31", 12, -0.02, "CRV-20261231"),
         "slide_up200": {str(h): sheet(tcx, "2026-12-31", h, 0.02, "CRV-20261231")["EARN_SENS"]
                         for h in (3, 6, 12, 18, 19, 24, 36)},
         "leap_20271231_12m_up200": sheet(tcx, "2027-12-31", 12, 0.02, "CRV-20271231"),
         "sign_split_12m_up200": sheet(fx["sign_split"], "2026-12-31", 12, 0.02, "CRV-20261231"),
         "sign_split_60m_up200": sheet(fx["sign_split"], "2026-12-31", 60, 0.02, "CRV-20261231"),
         "mutual_12m_up200": sheet(fx["mutual_fix_end"], "2026-12-31", 12, 0.02, "CRV-20261231"),
         "mutual_24m_up200": sheet(fx["mutual_fix_end"], "2026-12-31", 24, 0.02, "CRV-20261231"),
         "act360_12m_up200": sheet(fx["cross_border_act360"], "2026-12-31", 12, 0.02, "CRV-20261231"),
         "jan_unchanged": sheet(tcx, "2027-01-31", 12, 0.02, "CRV-20270131"),
         "jan_steep": sheet(tcx, "2027-01-31", 12, 0.02, "CRV-20270131-STEEP")}
    return o


def main():
    o = derive()
    path = D2 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        ok = json.dumps(stored, sort_keys=True) == json.dumps(json.loads(json.dumps(o)), sort_keys=True)
        print("CH02 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation)" if ok else "FAIL (stale oracle)")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=2) + "\n")
    b = o["base_12m_up200"]
    print(f"base +200bp: EARN_SENS_12M {b['EARN_SENS']:+.6f} EV_SENS {b['EV_SENS']:+.6f} EV {b['EV']:+.6f} ({b['days']} days)")
    print("slide:", {k: round(v, 6) for k, v in o["slide_up200"].items()})
    for k in ("leap_20271231_12m_up200", "sign_split_12m_up200", "sign_split_60m_up200", "mutual_12m_up200",
              "mutual_24m_up200", "act360_12m_up200", "jan_unchanged", "jan_steep"):
        print(f"{k}: EARN_SENS {o[k]['EARN_SENS']:+.6f} EV_SENS {o[k]['EV_SENS']:+.6f} EV {o[k]['EV']:+.6f}")
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
