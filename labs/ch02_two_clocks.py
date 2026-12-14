#!/usr/bin/env python3
"""Chapter 2 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch02_two_clocks.py {margin-identity,discounted-earnings,carry,boundary,
       cash-vs-accrual,reset-vs-maturity,mutual-beta,translate-trap,term-funding-sweep,durations,key-answers}
Every probe reads data/ch02 fixtures; nothing is typed in. XTS millions throughout.
"""
import datetime as dt
import sys
from pathlib import Path

from irr_walk import two_clocks as tc

ROOT = Path(__file__).resolve().parents[1]
D2 = ROOT / "data" / "ch02"
FX = tc.load_fixture(D2 / "two_clocks_fixture.json")
UP = FX["scenarios"]["SCN-PAR-UP-200"]
D0 = tc.parse_date("2026-12-31")


def pos(fx, pid):
    return next(p for p in fx["positions"] if p["position_id"] == pid)


def margin_identity():
    """PV of a fixed position = par + PV of each period's coupon margin over the forward rate."""
    cv = tc.market_curve(FX, "CRV-20261231", D0)
    p = pos(FX, "LOAN-201")
    print("LOAN-201 at 2026-12-31, curve CRV-20261231")
    print("period end   accrual from  tau      coupon    fwd x tau  margin     DF        PV(margin)")
    total = 0.0
    for r in tc.contractual_calendar(p, D0, cv):
        if r["kind"] != "interest":
            continue
        a = max(r["period_start"], D0)
        ta, tb = tc.year_fraction(D0, a), tc.year_fraction(D0, r["date"])
        fwd = cv.df(ta) / cv.df(tb) - 1
        cpn = r["amount"] / 100.0
        m = cpn - fwd
        total += 100 * m * cv.df(tb)
        print(f"{r['date']}   {a}    {tb - ta:.4f}   {cpn:.6f}  {fwd:.6f}   {m:+.6f}  {cv.df(tb):.6f}  {100 * m * cv.df(tb):+.6f}")
    pv = tc.present_value(p, D0, cv)
    print(f"par 100 + PV of margins {total:+.6f} = {100 + total:.6f}; flow-by-flow PV {pv:.6f}; difference {100 + total - pv:+.2e}")


def discounted_earnings():
    """How the earnings clock's numbers relate to the value clock's, up to the loan's maturity."""
    cv = tc.market_curve(FX, "CRV-20261231", D0)
    sh = cv.shifted(UP)
    p = pos(FX, "LOAN-201")
    rows = [r for r in tc.contractual_calendar(p, D0, cv) if r["kind"] == "interest"]
    s = 0.02
    a = b = c = margin = 0.0
    print("quarter end  tau      dNII(cbs)  DF shock   F'-F      PV dNII   PV(F'-F) term")
    for r in rows:
        st = max(r["period_start"], D0)
        ta, tb = tc.year_fraction(D0, st), tc.year_fraction(D0, r["date"])
        tau = tb - ta
        f0 = (cv.df(ta) / cv.df(tb) - 1) / tau
        f1 = (sh.df(ta) / sh.df(tb) - 1) / tau
        dn = -100 * s * tau
        a += dn
        b += dn * sh.df(tb)
        c += -100 * (f1 - f0) * tau * sh.df(tb)
        cpn = r["amount"] / 100.0
        margin += 100 * (cpn - f0 * tau) * (sh.df(tb) - cv.df(tb))
        print(f"{r['date']}   {tau:.4f}   {dn:+.6f}  {sh.df(tb):.6f}  {f1 - f0:.6f}  {b:+.6f}  {c:+.6f}")
    w = tc.two_horizon_worksheet(FX, D0, 18, UP)
    fund = next(r["ev_sens"] for r in w["rows"] if r["position_id"] == "FUND-201")
    print(f"(a) EARN_SENS_18M, undiscounted, constant balance sheet     {a:+.6f}  (engine {w['EARN_SENS']:+.6f})")
    print(f"(b) (a) discounted on the shocked curve                     {b:+.6f}")
    print(f"(c) forward-rate change x tau, discounted on shocked curve  {c:+.6f}")
    print(f"(d) margin revaluation: existing margin x change in DF       {margin:+.6f}")
    print(f"(e) funding's one-day revaluation                           {fund:+.6f}")
    print(f"(c)+(d)+(e) = {c + margin + fund:+.6f}; EV_SENS = {w['EV_SENS']:+.6f}; difference {c + margin + fund - w['EV_SENS']:+.2e}")


def carry():
    """A month passes with no new deal and no change in any contractual rate."""
    d1 = tc.parse_date("2027-01-31")
    c0 = tc.market_curve(FX, "CRV-20261231", D0)
    c1 = tc.market_curve(FX, "CRV-20270131", d1)
    c1s = tc.market_curve(FX, "CRV-20270131-STEEP", d1)
    print("position   PV 31 Dec    PV 31 Jan    move       cash settled in Jan   PV 31 Jan steep  curve effect")
    tot = {"m": 0.0, "c": 0.0, "cv": 0.0}
    for p in FX["positions"]:
        s = 1 if p["side"] == "asset" else -1
        v0, v1, v1s = (s * tc.present_value(p, x, c) for x, c in ((D0, c0), (d1, c1), (d1, c1s)))
        cash = 0.0 if p["kind"] == "fixed" else s * p["balance"] * 0.04 * 31 / 365
        tot["m"] += v1 - v0; tot["c"] += cash; tot["cv"] += v1s - v1
        print(f"{p['position_id']:<10} {v0:+11.6f}  {v1:+11.6f}  {v1 - v0:+.6f}  {cash:+.6f}              {v1s:+11.6f}  {v1s - v1:+.6f}")
    print(f"perimeter  EV move {tot['m']:+.6f} | cash that left the perimeter {tot['c']:+.6f} | curve effect on 31 Jan {tot['cv']:+.6f}")
    p = pos(FX, "LOAN-201")
    grow = tc.present_value(p, D0, c0) * (1.04 ** (31 / 365))
    print(f"LOAN-201 check: PV(31 Dec) x 1.04^(31/365) = {grow:.6f}; PV(31 Jan) = {tc.present_value(p, d1, c1):.6f}")
    ev0 = tc.economic_value(FX["positions"], D0, c0)
    g = 1.04 ** (31 / 365) - 1
    gap = tc.present_value(pos(FX, "FUND-201"), D0, c0) * g + tot["c"]
    print(f"EV plus cash moved {tot['m'] + tot['c']:+.6f} = growth of opening EV at the curve rate {ev0 * g:+.6f}"
          f" + funding gap (growth of its value at 4% compounded annually less interest paid at 4% simple daily) {gap:+.6f};"
          f" residual {tot['m'] + tot['c'] - ev0 * g - gap:+.2e}")


def boundary():
    for h in (17, 18, 19):
        w = tc.two_horizon_worksheet(FX, D0, h, UP)
        r = {x["position_id"]: x for x in w["rows"]}
        print(f"H={h}m window end {w['horizon_end']}: LOAN-201 replacement days {r['LOAN-201']['replacement_days']}, "
              f"LOAN-201 {r['LOAN-201']['earn_sens']:+.6f}, FUND-201 {r['FUND-201']['earn_sens']:+.6f}, EARN_SENS {w['EARN_SENS']:+.6f}")
    cv = tc.market_curve(FX, "CRV-20270331", "2027-03-31")
    first = tc.contractual_calendar(pos(FX, "LOAN-201"), "2027-03-31", cv)[0]
    print(f"valued on 2027-03-31 (a coupon date): first remaining flow {first['date']} {first['kind']} {first['amount']:.6f}")
    cv = tc.market_curve(FX, "CRV-20270115", "2027-01-15")
    f = tc.contractual_calendar(pos(FX, "FUND-201"), "2027-01-15", cv)[0]
    print(f"FUND-201 valued on 2027-01-15: next-day interest covers {f['days']} days ({f['days_before_d0']} already accrued at past fixings) = {f['amount']:.6f}")


def cash_vs_accrual():
    """A false friend: counting coupons paid inside the window instead of interest accrued in it."""
    for h in (18, 20, 21):
        dH = tc.horizon_end(D0, h)
        p = pos(FX, "LOAN-201")
        acc = tc.window_interest(p, D0, h, tc.market_curve(FX, "CRV-20261231"), UP)["total"] - \
            tc.window_interest(p, D0, h, tc.market_curve(FX, "CRV-20261231"), None)["total"]
        m = tc.parse_date(p["maturity"])
        cash, k = 0.0, 1
        while True:
            pd = tc.add_months(m, 3 * k)
            if pd > dH:
                break
            cash += 100 * 0.02 * (pd - tc.add_months(m, 3 * (k - 1))).days / 365
            k += 1
        print(f"H={h}m to {dH}: LOAN-201 accrual basis {acc:+.6f} | cash basis (replacement coupons paid in window) {cash:+.6f}")


def reset_vs_maturity():
    """Same earnings at every horizon, different value: a contractual reset survives into value, a replacement does not."""
    alt = tc.with_overrides(FX, {"LOAN-201": {"maturity": "2031-06-30",
                                              "reset": {"date": "2028-06-30", "base_rate": 0.05, "beta": 1.0}}})
    print("variant                           EARN_SENS_12M  EARN_SENS_24M  EARN_SENS_36M  EV_SENS")
    for name, f in (("matures 2028-06-30, replaced", FX), ("resets 2028-06-30, matures 2031", alt)):
        e = [tc.two_horizon_worksheet(f, D0, h, UP)["EARN_SENS"] for h in (12, 24, 36)]
        v = tc.two_horizon_worksheet(f, D0, 12, UP)["EV_SENS"]
        print(f"{name:<33} {e[0]:+.6f}      {e[1]:+.6f}      {e[2]:+.6f}      {v:+.6f}")


def mutual_beta():
    mf = tc.load_fixture(D2 / "mutual_fix_end_fixture.json")
    print("reset pass-through  EARN_SENS_12M  EARN_SENS_24M  EV_SENS")
    for beta in (0.6, 0.8, 1.0):
        r = dict(pos(mf, "MTG-301")["reset"], beta=beta)
        f = tc.with_overrides(mf, {"MTG-301": {"reset": r}})
        e12 = tc.two_horizon_worksheet(f, D0, 12, UP)["EARN_SENS"]
        e24 = tc.two_horizon_worksheet(f, D0, 24, UP)["EARN_SENS"]
        v = tc.two_horizon_worksheet(f, D0, 12, UP)["EV_SENS"]
        print(f"{beta:<19} {e12:+.6f}      {e24:+.6f}      {v:+.6f}")


def term_funding_sweep():
    """Section 2.8 experiment: replace overnight funding with five-year term funding, total funding fixed at 100."""
    sf = tc.load_fixture(D2 / "sign_split_fixture.json")
    print("term  overnight  value gap (mn-yrs)  EARN_SENS_12M  EV_SENS    signs")
    for t in range(0, 101, 10):
        ps = {p["position_id"]: dict(p) for p in sf["positions"]}
        keep = [ps["LOAN-202"]]
        if t < 100:
            keep.append(dict(ps["FUND-202"], balance=100 - t))
        if t > 0:
            keep.append(dict(ps["TERM-202"], balance=t))
        w = tc.two_horizon_worksheet(dict(sf, positions=keep), D0, 12, UP)
        print(f"{t:>4}  {100 - t:>9}  {w['prediction']['value_gap_years']:>+18.2f}  {w['EARN_SENS']:>+13.6f}  {w['EV_SENS']:>+9.6f}  {w['signs']}")


def durations():
    """Macaulay duration (value-weighted time to cash flows) against the pencil rule's time to repricing."""
    sf = tc.load_fixture(D2 / "sign_split_fixture.json")
    cv = tc.market_curve(sf, "CRV-20261231", D0)
    for p in sf["positions"]:
        rows = tc.contractual_calendar(p, D0, cv)
        pv = sum(r["amount"] * cv.df(tc.year_fraction(D0, r["date"])) for r in rows)
        mac = sum(tc.year_fraction(D0, r["date"]) * r["amount"] * cv.df(tc.year_fraction(D0, r["date"])) for r in rows) / pv
        print(f"{p['position_id']}: time to repricing {tc.year_fraction(D0, tc.repricing_date(p, D0)):.4f} years, Macaulay duration {mac:.4f} years")


def key_answers():
    """Computed answers for the Section 2.13 assessor key."""
    cv = tc.market_curve(FX, "CRV-20261231", D0)
    semi = tc.with_overrides(FX, {"LOAN-201": {"pay_months": 6}})
    print("G1 semi-annual calendar of LOAN-201 after 2026-12-31:")
    for r in tc.contractual_calendar(pos(semi, "LOAN-201"), D0, cv):
        per = f"{r['period_start']}..{r['period_end']}" if r["period_start"] else "-"
        print(f"   {r['date']} {r['kind']:<9} {per:<24} {r['days']:>4} days  {r['amount']:.6f}")
    up100 = FX["scenarios"]["SCN-PAR-UP-100"]
    for h in (6, 9):
        w = tc.two_horizon_worksheet(FX, D0, h, up100)
        print(f"G3 EARN_SENS_{h}M at +100bp: {w['EARN_SENS']:+.6f} ({w['horizon_days']} days)")
    loan = pos(FX, "LOAN-201")
    t = tc.year_fraction(D0, tc.parse_date("2028-06-30"))
    last = [r for r in tc.contractual_calendar(loan, D0, cv) if r["date"].isoformat() == "2028-06-30"]
    amt = sum(r["amount"] for r in last)
    b, s = amt * 1.04 ** (-t), amt * 1.06 ** (-t)
    full = tc.two_horizon_worksheet(FX, D0, 12, UP)["rows"][0]["ev_sens"]
    print(f"G4 flows on 2028-06-30: {amt:.6f}; PV at 4% {b:.6f}; at 6% {s:.6f}; change {s - b:+.6f}; share of loan EV_SENS {(s - b) / full:.1%}")
    w = tc.two_horizon_worksheet(FX, D0, 20, UP)
    fund = next(r for r in w["rows"] if r["position_id"] == "FUND-201")["earn_sens"]
    print(f"R1 correct EARN_SENS_20M: {w['EARN_SENS']:+.6f} (LOAN-201 accrual {w['rows'][0]['earn_sens']:+.6f}, FUND-201 {fund:+.6f}, {w['horizon_days']} days)")
    print(f"R1 colleague's figure: LOAN-201 cash basis +0.000000, FUND-201 over {w['horizon_days'] + 1} days {-0.02 * 100 * (w['horizon_days'] + 1) / 365:+.6f}, total {-0.02 * 100 * (w['horizon_days'] + 1) / 365:+.6f}")
    short = tc.with_overrides(FX, {"LOAN-201": {"maturity": "2027-03-31"}})
    w = tc.two_horizon_worksheet(short, D0, 12, UP)
    print(f"I2 loan maturing 2027-03-31: EARN_SENS_12M {w['EARN_SENS']:+.6f}; EV_SENS {w['EV_SENS']:+.6f}; "
          f"value gap {w['prediction']['value_gap_years']:+.2f} mn-years -> estimate {0.02 * w['prediction']['value_gap_years']:+.6f}")
    mf = tc.load_fixture(D2 / "mutual_fix_end_fixture.json")
    r = dict(pos(mf, "MTG-301")["reset"], beta=0.5)
    f = tc.with_overrides(mf, {"MTG-301": {"reset": r}})
    w = tc.two_horizon_worksheet(f, D0, 24, UP)
    print(f"I3 mutual, pass-through 0.5: EARN_SENS_24M {w['EARN_SENS']:+.6f}; by position " +
          ", ".join(f"{x['position_id']} {x['earn_sens']:+.6f}" for x in w["rows"]))


def translate_trap():
    cb = tc.load_fixture(D2 / "cross_border_act360_fixture.json")
    mixed = dict(FX, positions=FX["positions"] + [dict(cb["positions"][0], position_id="LOAN-401X", currency="XXX")])
    try:
        tc.validate_fixture(mixed)
    except tc.ValidationError as exc:
        print("REJECTED:", exc)


PROBES = {"margin-identity": margin_identity, "discounted-earnings": discounted_earnings, "carry": carry,
          "boundary": boundary, "cash-vs-accrual": cash_vs_accrual, "reset-vs-maturity": reset_vs_maturity,
          "mutual-beta": mutual_beta, "translate-trap": translate_trap,
          "term-funding-sweep": term_funding_sweep, "durations": durations, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print("usage: ch02_two_clocks.py {" + ",".join(PROBES) + "}", file=sys.stderr)
        raise SystemExit(2)
    PROBES[sys.argv[1]]()
