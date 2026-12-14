#!/usr/bin/env python3
"""Chapter 7 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch07_curves.py {units,two-instruments,grid,interpolate,off-grid,as-found,repair,
       parallel-twist,diff,averages,impact,shock-order,two-currencies,mutual,negative,plain,key-answers}
Reads data/ch07 (quotes, scenarios, policy), the Chapter 5 calendar and the Chapter 6 tape. Synthetic.
"""
import bisect
import datetime as dt
import math
import sys
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

from irr_walk import cash_flows as cf
from irr_walk import curves as cv
from irr_walk.close_calendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
D7 = ROOT / "data" / "ch07"
CAL = Calendar.load(ROOT / "data" / "ch05")
Q = cv.load_quotes(D7 / "curve_quotes.csv")
SC = cv.load_scenarios(D7 / "scenarios.json")
POL = cv.load_policy(D7)
A, B = "CRV-XTS-20270128", "CRV-XTS-20270129"
PF = cf.load_portfolio(ROOT / "data" / "ch06")
EV = cf.load_events(ROOT / "data" / "ch06" / "events.csv", PF)
CLOSE = PF["closing_date"]


def curve(cid=B, method="log_df"):
    return cv.build(Q, cid, CAL, method)


def units():
    c = curve()
    ten, d, t, df = c.pillars[0]
    print(f"ON quote 3.35 (percent, simple, ACT/365F) from Fri 29 Jan to {d:%a %d %b}: {(d - c.curve_date).days} days, t = {t:.6f}")
    print(f"  DF = 1/(1 + 0.0335 x {t:.6f}) = {df:.10f}")
    for u in cv.UNITS:
        print(f"  the same DF as a {u:<10} rate: {cv.to_unit(df, t, u) * 100:.6f}%")
    print("one move in four units: 0.0025 (decimal) = 0.25 percentage points = 25 bp; quote 3.10% -> 3.35% is +25 bp in the quote's own unit")
    a = curve(A)
    print(f"  the same ON move in annual zero units: {(c.pillar_zero(0) - a.pillar_zero(0)) * 1e4:+.2f} bp "
          f"(compounding a simple rate over {(a.pillars[0][1] - a.curve_date).days} day vs {(d - c.curve_date).days} days)")


def two_instruments():
    c = curve()
    p6, p12 = c.pillars[3], c.pillars[4]
    d6, d12 = (p6[1] - c.curve_date).days, (p12[1] - c.curve_date).days
    q6, q12 = F(330, 10000), F(336, 10000)
    df6, df12 = 1 / (1 + q6 * F(d6, 365)), 1 / (1 + q12 * F(d12, 365))
    fwd = (df6 / df12 - 1) / F(d12 - d6, 365)
    print(f"6M deposit 3.30% to {p6[1]} ({d6} days): DF6 = 1/(1 + 0.0330 x {d6}/365) = {df6.numerator}/{df6.denominator} = {float(df6):.10f}")
    print(f"12M deposit 3.36% to {p12[1]} ({d12} days): DF12 = 1/(1 + 0.0336 x {d12}/365) = {float(df12):.10f}")
    print(f"forward {p6[1]} -> {p12[1]} ({d12 - d6} days) = (DF6/DF12 - 1) x 365/{d12 - d6} = {float(fwd) * 100:.6f}% (exact fraction {fwd.numerator}/{fwd.denominator})")
    print(f"engine forward over the same dates: {c.forward(p6[1], p12[1]) * 100:.6f}%")
    grow = (1 + q6 * F(d6, 365)) * (1 + fwd * F(d12 - d6, 365))
    print(f"check: (1 + 6M x t6)(1 + F x t) = {float(grow):.12f} = 1 + 12M x t12 = {float(1 + q12 * F(d12, 365)):.12f}")
    print(f"naive average-based guess (12M x 2 - 6M) = {float(q12 * 2 - q6) * 100:.4f}%: it ignores the day counts and the compounding")


def grid():
    for cid in (A, B):
        c = curve(cid)
        print(f"{cid} curve date {c.curve_date:%a %d %b %Y}")
        for ten, d, t, df in c.pillars:
            m = cv.tenor_months(ten)
            raw = c.curve_date + dt.timedelta(days=1) if m is None else cf.add_months(c.curve_date, m, False)
            print(f"  {ten:<4} unadjusted {raw} ({raw:%a}) -> pillar {d} ({d:%a})  t {t:.6f}  DF {df:.8f}")


def interpolate():
    c0, c1 = curve(method="log_df"), curve(method="linear_zero")
    print(f"{'date':<11} {'t':>8} {'DF log_df':>12} {'DF lin_zero':>12} {'zero log_df':>12} {'zero lin_zero':>13}")
    for d in (dt.date(2027, 10, 29), dt.date(2028, 7, 31), dt.date(2031, 1, 29), dt.date(2040, 1, 30)):
        t = c0.t_of(d)
        print(f"{d} {t:8.4f} {c0.df(t):12.9f} {c1.df(t):12.9f} {c0.zero(t) * 100:11.5f}% {c1.zero(t) * 100:12.5f}%")
    print("three-month forwards between the 6M and 2Y pillars (simple, %):")
    d = dt.date(2027, 7, 29)
    while d < dt.date(2029, 1, 29):
        e = cf.add_months(d, 3, False)
        print(f"  {d} -> {e}: log_df {c0.forward(d, e) * 100:.4f}   linear_zero {c1.forward(d, e) * 100:.4f}")
        d = e


def hg_periods(c):
    tp = [f for f in cf.tape(PF, CLOSE, EV) if f["position_id"] == "HG-0001" and f["leg"] == "FLT"]
    pts = {p[1] for p in c.pillars}
    return tp, pts


def off_grid():
    c0, c1 = curve(method="log_df"), curve(method="linear_zero")
    tp, pts = hg_periods(c0)
    print("HG-0001 floating periods on the 29 Jan 2027 tape; forwards by method (simple ACT/365F)")
    for f in tp:
        s, e = f["accrual_start"], f["accrual_end"]
        g = lambda x: x in pts or x == c0.curve_date
        on = "both ends on pillars" if g(s) and g(e) else ("start off-grid" if not g(s) else "end off-grid")
        if f["status"] == "CONTRACTUAL":
            print(f"  {s} -> {e} {on:<20} fixed at {f['rate']} (known); no projection")
            continue
        f0, f1 = c0.forward(s, e), c1.forward(s, e)
        n = float(f["balance"]) * (e - s).days / 365.0
        print(f"  {s} -> {e} {on:<20} log_df {f0 * 100:.4f}%  linear_zero {f1 * 100:.4f}%  diff {(f1 - f0) * 1e4:+.2f} bp  amount {n * f0:,.2f} vs {n * f1:,.2f}")
    t = c0.t_of(dt.date(2027, 10, 29))
    print(f"the 29 Oct 2027 reset sits at t = {t:.4f}, between the 6M pillar ({c0.pillars[3][2]:.4f}) and the 12M pillar ({c0.pillars[4][2]:.4f})")


def forward_as_found(c, d1, d2):
    """As found in the legacy projection script: looks up the pillar AT OR BELOW each date (bisect) instead of interpolating."""
    ts = [p[2] for p in c.pillars]
    def df(t):
        i = bisect.bisect_right(ts, t) - 1
        if i < 0:
            return 1.0
        z = c.pillar_zero(i)
        return (1.0 + z) ** (-t)
    t1, t2 = c.t_of(d1), c.t_of(d2)
    return (df(t1) / df(t2) - 1.0) / (t2 - t1)


def as_found():
    c = curve()
    tp, pts = hg_periods(c)
    print("guided repair: the legacy forward against the curve engine, HG-0001 projected periods")
    for f in tp:
        if f["status"] != "PROJECTED":
            continue
        s, e = f["accrual_start"], f["accrual_end"]
        a, b = forward_as_found(c, s, e), c.forward(s, e)
        print(f"  {s} -> {e}: as found {a * 100:.4f}%  engine {b * 100:.4f}%  diff {(a - b) * 1e4:+.2f} bp  {'OK' if abs(a - b) < 1e-10 else 'MISMATCH'}")
    s = dt.date(2027, 10, 29)
    print(f"symptom: as-found DF at {s} = {(1 + c.pillar_zero(3)) ** (-c.t_of(s)):.9f} uses the 6M zero; engine DF {c.df_on(s):.9f}")
    print("test that must fail before the repair and pass after it: tests/test_curves.py::test_off_grid_reset_forward_repaired")


def forward_repaired(c, d1, d2):
    """The repair: take discount factors from the curve's stated interpolation, never from a pillar lookup."""
    return (c.df_on(d1) / c.df_on(d2) - 1.0) / (c.t_of(d2) - c.t_of(d1))


def repair():
    c = curve()
    for s, e in ((dt.date(2027, 4, 29), dt.date(2027, 7, 29)), (dt.date(2027, 7, 29), dt.date(2027, 10, 29)), (dt.date(2027, 10, 29), dt.date(2028, 1, 31))):
        print(f"  {s} -> {e}: as found {forward_as_found(c, s, e) * 100:.4f}%  repaired {forward_repaired(c, s, e) * 100:.4f}%  engine {c.forward(s, e) * 100:.4f}%")
    print("the defect is invisible when both ends are pillars (29 Apr = 3M, 29 Jul = 6M); it appears only at an off-grid start or end")


def parallel_twist():
    c = curve()
    rows = cf.tape(PF, CLOSE, EV)
    base = cv.pv(cv.project_floating(rows, c, {}), c)
    print(f"{'pillar':<5} {'base':>9} {'PAR-UP-200':>11} {'TWIST':>9}")
    shocked = {k: c.shifted(SC[k]) for k in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP", "SCN-SHORT-UP-100")}
    for i, p in enumerate(c.pillars):
        print(f"{p[0]:<5} {c.pillar_zero(i) * 100:8.4f}% {shocked['SCN-PAR-UP-200'].pillar_zero(i) * 100:10.4f}% {shocked['SCN-TWIST-STEEP'].pillar_zero(i) * 100:8.4f}%")
    print(f"PV of the Chapter 6 tape at the close (projected floating flows at curve forwards): base {base:,.2f}")
    for k, s in shocked.items():
        v = cv.pv(cv.project_floating(rows, s, {}), s)
        fl = sum(r["amount_float"] for r in cv.project_floating(rows, s, {}) if r["leg"] == "FLT" and r["pay_date"] <= dt.date(2028, 1, 29))
        print(f"  {k:<17} PV {v:>14,.2f}  change {v - base:>+12,.2f}   HG-0001 floating receipts in 12 months {fl:,.2f}")
    fl0 = sum(r["amount_float"] for r in cv.project_floating(rows, c, {}) if r["leg"] == "FLT" and r["pay_date"] <= dt.date(2028, 1, 29))
    print(f"  base floating receipts in 12 months {fl0:,.2f}")


def diff():
    d = cv.curve_diff(curve(A), curve(B), POL)
    for r in d["rows"]:
        print(f"  {r['tenor']:<4} {r['bp']:+7.2f} bp" + ("  ALERT" if r["flag"] else ""))
    short = [r["bp"] for r in d["rows"][:3]]
    longer = [r["bp"] for r in d["rows"][5:]]
    print(f"mean of all pillars {d['mean_bp']:+.2f} bp; mean of ON-3M {sum(short) / 3:+.2f} bp; mean of 2Y-10Y {sum(longer) / len(longer):+.2f} bp")
    print(f"acceptance: the short end moved {d['max']['bp']:+.2f} bp at {d['max']['tenor']} while the average moved {d['mean_bp']:+.2f} bp; "
          f"the average alert ({POL['average_alert_bp']} bp) stays silent, the pillar alert ({POL['pillar_alert_bp']} bp) fires on {', '.join(d['flags'])}")


def averages():
    a, b = curve(A), curve(B)
    ts = [i / 100 for i in range(1, 1001)]
    area = sum(b.zero(t) - a.zero(t) for t in ts) / len(ts) * 1e4
    first = sum(b.zero(t) - a.zero(t) for t in ts[:100]) / 100 * 1e4
    d = cv.curve_diff(a, b, POL)
    print(f"three summaries of one day: mean over the ten pillars {d['mean_bp']:+.2f} bp; mean over a 0-10 year grid in steps of 0.01 {area:+.2f} bp; "
          f"mean over the first year {first:+.2f} bp")
    print("the pillar mean overweights the short end (five pillars inside a year); the time-grid mean is dominated by the long end; neither is the move")


def impact():
    a, b = curve(A), curve(B)
    bal = cf.balance_at(PF, "DP-0002", CLOSE, EV)
    on_bp = (b.pillar_zero(0) - a.pillar_zero(0)) * 1e4
    q_on = (3.35 - 3.10) * 100
    rows = cf.tape(PF, CLOSE, EV)
    fa = sum(r["amount_float"] for r in cv.project_floating(rows, a, {}) if r["leg"] == "FLT")
    fb = sum(r["amount_float"] for r in cv.project_floating(rows, b, {}) if r["leg"] == "FLT")
    pa, pb = cv.pv(cv.project_floating(rows, a, {}), a), cv.pv(cv.project_floating(rows, b, {}), b)
    print(f"DP-0002 {bal:,.2f} repayable on demand: one year of the ON quote move (+{q_on:.0f} bp, simple) at full pass-through would cost {float(bal) * q_on / 1e4:,.2f}")
    print(f"HG-0001 projected floating receipts: on the 28 Jan curve {fa:,.2f}; on the 29 Jan curve {fb:,.2f}; change {fb - fa:+,.2f}")
    print(f"PV of the 29 Jan tape on the 28 Jan curve {pa:,.2f}; on the 29 Jan curve {pb:,.2f}; change {pb - pa:+,.2f}")
    print("the near-term income lines move with the short end; the value of the tape moves with every pillar and the two halves partly cancel")


def shock_order():
    c = curve()
    for sid in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP"):
        for m in cv.METHODS:
            cm = c.with_method(m)
            sm = cm.shifted(SC[sid])
            for d in (dt.date(2027, 10, 29), dt.date(2033, 1, 31)):
                t = cm.t_of(d)
                print(f"  {sid:<15} {m:<11} {d}: base zero {cm.zero(t) * 100:.5f}%  shocked {sm.zero(t) * 100:.5f}%  realised shift {(sm.zero(t) - cm.zero(t)) * 1e4:+.6f} bp")
    w = (c.t_of(dt.date(2027, 10, 29)) - c.pillars[3][2]) / (c.pillars[4][2] - c.pillars[3][2])
    print(f"the twist's pillar shifts interpolated linearly in time at 29 Oct 2027: -70 + {w:.4f} x 25 = {-70 + 25 * w:+.4f} bp")
    print("shock-then-interpolate is exact at the pillars; between pillars the realised shift depends on the interpolation unit")


def two_currencies():
    x = curve("CRV-XTR-20270129")
    print(f"{x.curve_id}: {x.currency}, {len(x.pillars)} pillars, ON zero {x.pillar_zero(0) * 100:.4f}%, 10Y zero {x.pillar_zero(len(x.pillars) - 1) * 100:.4f}%")
    try:
        cv.curve_diff(curve(B), x, POL)
    except cv.CurveError as e:
        print(f"REJECTED: {e}")
    print("a group 'average curve move' across XTS and XTR mixes two markets; each currency's diff is owned by its own market data owner")


def mutual():
    c = curve()
    rows = [f for f in cf.tape(PF, CLOSE, EV) if f["position_id"] == "LN-0002"]
    base = cv.pv(cv.project_floating(rows, c, {}), c)
    w = sum(float(f["amount"]) * c.df_on(f["pay_date"]) * c.t_of(f["pay_date"]) for f in rows) / base
    print(f"mortgage LN-0002 as a stand-in for a society's concentrated book: PV {base:,.2f}; PV-weighted average time {w:.3f} years")
    for k in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP", "SCN-SHORT-UP-100"):
        s = c.shifted(SC[k])
        v = cv.pv(cv.project_floating(rows, s, {}), s)
        print(f"  {k:<17} PV change {v - base:>+12,.2f} ({(v - base) / base * 100:+.3f}%)")
    print("the twist pivots near the book's average time: large rate moves, small value change; the parallel shock describes a day the book is unlikely to meet")


def negative():
    x = curve("CRV-XTR-20270129").shifted(SC["SCN-PAR-DN-200"])
    for i in (0, 4, len(x.pillars) - 1):
        ten, d, t, df = x.pillars[i]
        print(f"  XTR {ten:<4} shocked zero {x.pillar_zero(i) * 100:+.4f}%  DF {df:.8f}" + ("  DF above 1: a payment later is worth more than cash now" if df > 1 else ""))
    print("the engine applies no floor; whether a scenario floors rates is a policy the scenario owner must state (Chapter 3 met the floored loss measure)")


def plain():
    """The earliest plain implementation: two deposits, one forward, by hand-shaped arithmetic."""
    t6, t12 = 181 / 365, 367 / 365
    df6, df12 = 1 / (1 + 0.033 * t6), 1 / (1 + 0.0336 * t12)
    print(f"plain floats: DF6 {df6:.10f} DF12 {df12:.10f} forward {(df6 / df12 - 1) / (t12 - t6) * 100:.6f}%")


def key_answers():
    c = curve()
    p6, p12 = c.pillars[3][1], c.pillars[4][1]
    print(f"G1 forward 6M x 12M {c.forward(p6, p12) * 100:.4f}% (naive 12M x 2 - 6M = 3.4200%)")
    t1 = c.pillars[1][2]
    df1 = c.pillars[1][3]
    print(f"G2 1M pillar t {t1:.6f} DF {df1:.10f}; annual {cv.to_unit(df1, t1, 'annual') * 100:.6f}%, "
          f"continuous {cv.to_unit(df1, t1, 'continuous') * 100:.6f}%, simple {cv.to_unit(df1, t1, 'simple') * 100:.6f}%")
    s, e = dt.date(2027, 10, 29), dt.date(2028, 1, 31)
    print(f"G3 off-grid forward {s} -> {e}: log_df {c.forward(s, e) * 100:.4f}%, linear_zero {c.with_method('linear_zero').forward(s, e) * 100:.4f}%, as found {forward_as_found(c, s, e) * 100:.4f}%")
    d = cv.curve_diff(curve(A), c, POL)
    print(f"G4 diff mean {d['mean_bp']:+.2f} bp; ON {d['rows'][0]['bp']:+.2f} bp; alerts {', '.join(d['flags'])}")
    legacy = (1 + c.pillar_zero(3)) ** (-c.t_of(s))
    a0 = dt.date(2027, 4, 29)
    print(f"R1 legacy DF at {s} from the 6M zero {legacy:.9f}; legacy DF one day after the 12M pillar uses the 12M zero; "
          f"forward {a0} -> {s}: as found {forward_as_found(c, a0, s) * 100:.4f}%  engine {c.forward(a0, s) * 100:.4f}%")
    tw = c.shifted(SC["SCN-TWIST-STEEP"])
    print(f"R2 twist at {s}: pillar shifts interpolated in time -57.634409 bp; shock-then-interpolate under log_df "
          f"{(tw.zero(c.t_of(s)) - c.zero(c.t_of(s))) * 1e4:+.6f} bp")
    print(f"I1 twist forward at the off-grid reset: log_df {tw.forward(s, e) * 100:.4f}%, linear_zero {tw.with_method('linear_zero').forward(s, e) * 100:.4f}%")
    df365 = 1 / (1 + 0.0336)
    t12 = c.pillars[4][2]
    print(f"I2 12M deposit on 365 days: DF {df365:.10f} vs {c.pillars[4][3]:.10f}; annual zero at the pillar time "
          f"{cv.to_unit(df365, t12, 'annual') * 100:.6f}% vs {c.pillar_zero(4) * 100:.6f}% "
          f"({(cv.to_unit(df365, t12, 'annual') - c.pillar_zero(4)) * 1e4:+.2f} bp)")
    hump = {"scenario_id": "SCN-HUMP-1Y", "kind": "hump", "pillar_bp": {"ON": 0, "1M": 0, "3M": 25, "6M": 50, "12M": 100, "2Y": 50,
            "3Y": 25, "5Y": 0, "7Y": 0, "10Y": 0}}
    rows = cv.project_floating([r for r in cf.tape(PF, CLOSE, EV) if r["position_id"] == "LN-0002"], c, {})
    base = cv.pv(rows, c)
    hv = cv.pv(rows, c.shifted(hump))
    print(f"I3 LN-0002 under a hump peaking at 12M (+100 bp): PV {base:,.2f} -> {hv:,.2f}, change {hv - base:+,.2f} ({(hv - base) / base * 100:+.3f}%)")
    th = curve(A)
    q6, q12 = th.pillars[3][1], th.pillars[4][1]
    print(f"Reassessment: Thursday forward {q6} -> {q12}: {th.forward(q6, q12) * 100:.4f}% (naive {2 * 3.40 - 3.28:.4f}%)")


PROBES = {"units": units, "two-instruments": two_instruments, "grid": grid, "interpolate": interpolate, "off-grid": off_grid,
          "as-found": as_found, "repair": repair, "parallel-twist": parallel_twist, "diff": diff, "averages": averages,
          "impact": impact, "shock-order": shock_order, "two-currencies": two_currencies, "mutual": mutual,
          "negative": negative, "plain": plain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in PROBES:
        raise SystemExit(f"usage: {sys.argv[0]} {{{','.join(PROBES)}}}")
    PROBES[sys.argv[1]]()
