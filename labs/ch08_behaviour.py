#!/usr/bin/env python3
"""Chapter 8 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch08_behaviour.py {observe,beta-by-hand,lag-vs-partial,floor,competing,prepay,
       separately,lineage,eme,mutual,investigation2,plain,key-answers}
Reads data/ch08 (history, register, policy, two settings), the Chapter 7 curves and the Chapter 6 book. Synthetic.
"""
import datetime as dt
import sys
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

from irr_walk import behaviour as bh
from irr_walk import cash_flows as cf
from irr_walk import curves as cv
from irr_walk.close_calendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
D8 = ROOT / "data" / "ch08"
CAL = Calendar.load(ROOT / "data" / "ch05")
HIST = bh.load_history(D8 / "rate_history.csv")
REG = bh.load_register(D8 / "parameters.csv")
POL = bh.load_json(D8 / "behaviour_policy.json")
Q = cv.load_quotes(ROOT / "data" / "ch07" / "curve_quotes.csv")
SC = cv.load_scenarios(ROOT / "data" / "ch07" / "scenarios.json")
BASE = cv.build(Q, "CRV-XTS-20270129", CAL)
RUN = dt.date(2027, 1, 29)
BAL, R0 = 1430000.00, 0.005


def pct(x):
    return f"{float(x):.2f}%"


def observe():
    print(f"{'date':<11} {'ref':>6} {'ia':>6} {'nt':>6} {'ia balance':>13} {'nt balance':>12} {'nt share':>8}")
    for r in HIST:
        tot = r["ia_bal"] + r["nt_bal"]
        print(f"{r['date']} {pct(r['ref']):>6} {pct(r['ia']):>6} {pct(r['nt']):>6} {float(r['ia_bal']):>13,.2f} {float(r['nt_bal']):>12,.2f} {float(r['nt_bal'] / tot) * 100:7.2f}%")
    first = lambda k: next(r["date"] for a, r in zip(HIST, HIST[1:]) if r[k] != a[k])
    print(f"first month each series moved: ref {first('ref')}, nt {first('nt')}, ia {first('ia')}; segment total constant at "
          f"{float(HIST[0]['ia_bal'] + HIST[0]['nt_bal']):,.2f}: {all(r['ia_bal'] + r['nt_bal'] == HIST[0]['ia_bal'] + HIST[0]['nt_bal'] for r in HIST)}")


def beta_by_hand():
    a, b = HIST[0], HIST[12]
    print(f"window {a['date']} .. {b['date']}: ref {pct(a['ref'])} -> {pct(b['ref'])}, ia {pct(a['ia'])} -> {pct(b['ia'])}")
    print(f"  change ratio: ({b['ia']} - {a['ia']}) / ({b['ref']} - {a['ref']}) = {b['ia'] - a['ia']} / {b['ref'] - a['ref']} = {(b['ia'] - a['ia']) / (b['ref'] - a['ref'])}")
    print(f"  level ratio (a common confusion): {b['ia']} / {b['ref']} = {float(b['ia'] / b['ref']):.4f}; it measures the rate's level, not its response")
    print(f"  mixed units (another): 45 bp / 2.25 pct points = {45 / 2.25:.0f}, a 'beta' of twenty that is a unit error")
    c = HIST[19]
    print(f"  whole history {a['date']} .. {c['date']}: {c['ia'] - a['ia']} / {c['ref'] - a['ref']} = {float((c['ia'] - a['ia']) / (c['ref'] - a['ref'])):.4f}")


def lag_vs_partial():
    P, L = (F(1, 2), 0), (F(1), 6)
    print("step of +100 bp in the reference rate at month 0; DP-0002 balance 1,430,000.00 held constant")
    print(f"{'month':>5} {'partial b=0.5 lag 0':>20} {'lag 6, b=1.0':>14}")
    rp, rl = bh.step_response(*P, 24), bh.step_response(*L, 24)
    for k in (0, 1, 2, 3, 5, 6, 9, 11, 12, 18, 23):
        print(f"{k:>5} {float(rp[k]) * 1e4:>17.0f} bp {float(rl[k]) * 1e4:>11.0f} bp")
    for n in (3, 6, 12, 24):
        cp, cl = bh.step_cost(*P, n, 1430000), bh.step_cost(*L, n, 1430000)
        print(f"extra interest over {n:>2} months: partial {float(cp):>10,.2f}  lag {float(cl):>10,.2f}  difference {float(cl - cp):>+10,.2f}")
    for n in (3, 6, 12):
        print(f"beta measured over the first {n:>2} months: partial {float(rp[n - 1] / F(1, 100)):.2f}, lag {float(rl[n - 1] / F(1, 100)):.2f}")
    print("same twelve-month cost, different timing: a twelve-month earnings figure cannot tell the two models apart")


def floor():
    for sid in ("SCN-PAR-UP-200", "SCN-PAR-DN-200"):
        sh = BASE.shifted(SC[sid])
        for beta in (0.2, 0.4):
            pb = bh.deposit_rates(R0, beta, 3, 0.0, BASE, BASE, RUN)
            ps = bh.deposit_rates(R0, beta, 3, 0.0, BASE, sh, RUN)
            fl = sum(1 for x in ps if x["floored"])
            sens = -(bh.deposit_interest(BAL, ps) - bh.deposit_interest(BAL, pb))
            print(f"{sid:<15} beta {beta}: lowest raw rate {min(x['raw'] for x in ps) * 100:+.4f}%, months floored {fl:>2}, sensitivity {sens:+,.2f}")
    print("the floor makes the deposit line asymmetric: a fall in rates cannot take the administered rate below zero")


def competing():
    a, b = HIST[6], HIST[9]
    cost = lambda ia_b, nt_b, ia_r, nt_r: (ia_b * ia_r + nt_b * nt_r) / 100 / 12
    c0 = cost(a["ia_bal"], a["nt_bal"], a["ia"], a["nt"])
    c1 = cost(b["ia_bal"], b["nt_bal"], b["ia"], b["nt"])
    beta_first = cost(a["ia_bal"], a["nt_bal"], b["ia"], b["nt"]) - c0
    then_mix = c1 - cost(a["ia_bal"], a["nt_bal"], b["ia"], b["nt"])
    mix_first = cost(b["ia_bal"], b["nt_bal"], a["ia"], a["nt"]) - c0
    then_beta = c1 - cost(b["ia_bal"], b["nt_bal"], a["ia"], a["nt"])
    print(f"monthly segment interest {a['date']}: {float(c0):,.2f}; {b['date']}: {float(c1):,.2f}; change {float(c1 - c0):+,.2f}")
    print(f"  freeze balances, alter rates first: {float(beta_first):+,.2f}; then cohorts: {float(then_mix):+,.2f}")
    print(f"  freeze rates, alter cohorts first:  {float(mix_first):+,.2f}; then rates:   {float(then_beta):+,.2f}")
    print(f"  order-dependent part {float(then_beta - beta_first):+,.2f}")
    print("  observed facts: product rates and balances at both dates; inferred: why customers moved")
    for r in HIST[6:13]:
        print(f"    {r['date']} spread nt - ia {float(r['nt'] - r['ia']) * 100:4.0f} bp, nt share {float(r['nt_bal'] / (r['ia_bal'] + r['nt_bal'])) * 100:6.2f}%")


def _slice(curve, cpr):
    return bh.mortgage_slice(1759943.56, 0.048, 29, dt.date(2027, 2, 1), RUN, curve, cpr, POL["mortgage_replacement_spread"], CAL)


def _refi(curve):
    return curve.pillar_zero([p[0] for p in curve.pillars].index(POL["refinancing_tenor"])) + float(POL["refinancing_margin"])


def prepay():
    rows = bh.mortgage_projection(1759943.56, 0.048, 29, dt.date(2027, 2, 1), 3, 0.0, CAL)
    print("LN-0002 contractual, first three months (CPR 0): " + "; ".join(f"{r['pay']} sched {r['scheduled']:,} interest {r['interest']:,}" for r in rows))
    print(f"SMM for CPR 6%: 1 - 0.94^(1/12) = {bh.smm(0.06):.8f}")
    for sid in ("SCN-PAR-UP-200", None, "SCN-PAR-DN-200"):
        c = BASE.shifted(SC[sid]) if sid else BASE
        refi = _refi(c)
        cpr = bh.cpr_incentive(0.06, 4.0, 0.048, refi, POL["cpr_cap"])
        s = _slice(c, cpr)
        print(f"  {sid or 'base':<15} refinancing rate {refi * 100:.4f}%  CPR {cpr * 100:6.3f}%  12m runoff {float(s['runoff']):>12,.2f}  income {s['total']:>11,.2f}")
    print("candidate model (PRM-CPR-LN-0002 v2, PROPOSED): CPR = clamp(6% + 4 x (4.80% - refinancing rate), 0, 30%)")


def separately():
    for sid in ("SCN-PAR-UP-200", "SCN-PAR-DN-200"):
        sh = BASE.shifted(SC[sid])
        def dep(beta, c):
            return -bh.deposit_interest(BAL, bh.deposit_rates(R0, beta, 3, 0.0, BASE, c, RUN))
        def mort(model, c):
            cpr = 0.0 if model == "contractual" else bh.cpr_incentive(0.06, 4.0, 0.048, _refi(c), POL["cpr_cap"])
            return _slice(c, cpr)["total"]
        def m(beta, model):
            return (dep(beta, sh) + mort(model, sh)) - (dep(beta, BASE) + mort(model, BASE))
        b0 = m(0.2, "contractual")
        b1 = m(0.4, "contractual")
        c1 = m(0.2, "candidate")
        both = m(0.4, "candidate")
        print(f"{sid}: DP-0002 + LN-0002 slice sensitivity, approved parameters {b0:+,.2f}")
        print(f"  beta 0.2 -> 0.4 alone {b1 - b0:+,.2f}; prepayment contractual -> candidate alone {c1 - b0:+,.2f}; both {both - b0:+,.2f}; "
              f"interaction {both - b1 - c1 + b0:+,.2f}")


def lineage():
    for node, desc, up in bh.LINEAGE:
        print(f"  {node:<16} <- {', '.join(up) or 'register (parameters.csv)':<34} {desc}")
    print("  consumers outside this chain: the contractual value of DP-0002 (repayable next business day) reads no behavioural parameter;")
    print("  a behavioural value of DP-0002 would read beta and a stability assumption (Chapter 10)")
    r = bh.resolve(REG, "PRM-BETA-IA", dt.date(2027, 2, 1))
    print(f"  PRM-BETA-IA v{r['version']}: value {r['value']}, window {r['estimation_window']}, supersedes v{r['supersedes']}, owner {r['approved_by']}, known {r['known_at']}")


def eme():
    bank = bh.load_json(D8 / "eme_bank.json")
    e = bh.eme_breakeven(bank)
    s = e["breakeven_fast_share"]
    print(f"{bank['bank_id']}: repricing assets {e['repricing_assets']} of 1000; liabilities {e['liabilities']}; beta fast {e['beta_fast']}, slow {e['beta_slow']}")
    print(f"breakeven fast share s* = (550/900 - 0.15) / (0.85 - 0.15) = {s} = {float(s) * 100:.4f}%")
    for share in (F(40, 100), F(60, 100), s, F(70, 100), F(80, 100)):
        up = e["dnii"](share, 100)
        dn = e["dnii"](share, -100, bank["slow_segment"]["rate"])
        print(f"  fast share {float(share) * 100:7.3f}%: +100 bp {float(up):+8.4f} mn; -100 bp (slow rate floored at zero) {float(dn):+8.4f} mn")
    d0, d1 = e["dnii"](F(0), -100, bank["slow_segment"]["rate"]), e["dnii"](F(1), -100, bank["slow_segment"]["rate"])
    s_dn = -d0 / (d1 - d0)
    print(f"down-shock breakeven with the slow rate floored at {float(F(bank['slow_segment']['rate'])) * 100:.2f}%: {s_dn} = {float(s_dn) * 100:.4f}% (up-shock {float(s) * 100:.4f}%)")
    print("with the floor binding on the slow segment the down-shock breakeven differs from the up-shock breakeven")


def mutual():
    m = bh.load_json(D8 / "mutual.json")
    mo, sv = m["mortgages"], m["savings"]
    for bp in m["shocks_bp"]:
        sh = BASE.shifted({"scenario_id": f"P{bp}", "parallel_bp": bp})
        dsav = -(bh.deposit_interest(float(sv["balance"]), bh.deposit_rates(float(sv["rate"]), float(sv["beta"]), sv["lag_months"], 0.0, BASE, sh, RUN))
                 - bh.deposit_interest(float(sv["balance"]), bh.deposit_rates(float(sv["rate"]), float(sv["beta"]), sv["lag_months"], 0.0, BASE, BASE, RUN)))
        out = {}
        for c, tag in ((BASE, "base"), (sh, "shock")):
            refi = c.pillar_zero(7) + float(mo["refinancing_margin"])
            cpr = bh.cpr_incentive(mo["cpr_base"], mo["cpr_slope"], mo["rate"], refi, mo["cpr_cap"])
            s = bh.mortgage_slice(float(mo["balance"]), float(mo["rate"]), mo["remaining_months"], dt.date(2027, 2, 28), RUN, c, cpr, "0.0150", CAL)
            s0 = bh.mortgage_slice(float(mo["balance"]), float(mo["rate"]), mo["remaining_months"], dt.date(2027, 2, 28), RUN, c, 0.0, "0.0150", CAL)
            rows = bh.mortgage_projection(float(mo["balance"]), float(mo["rate"]), mo["remaining_months"], dt.date(2027, 2, 28), mo["remaining_months"], cpr, CAL)
            pv = sum(float(r["interest"] + r["scheduled"] + r["prepay"]) * sh.df_on(r["pay"]) for r in rows) if tag == "shock" else \
                sum(float(r["interest"] + r["scheduled"] + r["prepay"]) * BASE.df_on(r["pay"]) for r in rows)
            rows0 = bh.mortgage_projection(float(mo["balance"]), float(mo["rate"]), mo["remaining_months"], dt.date(2027, 2, 28), mo["remaining_months"], 0.0, CAL)
            pv0 = sum(float(r["interest"] + r["scheduled"] + r["prepay"]) * c.df_on(r["pay"]) for r in rows0)
            out[tag] = (cpr, s["total"], s0["total"], pv, pv0)
        print(f"{bp:+d} bp: savings earnings {dsav:+,.2f}; mortgage earnings with behaviour {out['shock'][1] - out['base'][1]:+,.2f} "
              f"(contractual {out['shock'][2] - out['base'][2]:+,.2f}); CPR {out['base'][0] * 100:.2f}% -> {out['shock'][0] * 100:.2f}%")
        print(f"        mortgage value with behaviour {out['shock'][3] - out['base'][3]:+,.2f} vs contractual {out['shock'][4] - out['base'][4]:+,.2f}")


def investigation2():
    from irr_walk import earnings as er
    book = er.Book(ROOT / "data" / "ch09")
    print("Investigation 2 (earnings half): maturities fixed, only the deposit beta replaced; lag 3 and floor 0 held")
    print(f"{'beta':>5} " + " ".join(f"{p:>18}" for p in ("PAIR-TWIST-STEEP", "PAIR-SHORT-UP-100", "PAIR-PAR-UP-200")))
    for b in (0.0, 0.2, 0.4, 0.6, 0.7, 1.0):
        vals = [er.run_pair(book, p, beta=b)["consolidation"]["delta"] for p in ("PAIR-TWIST-STEEP", "PAIR-SHORT-UP-100", "PAIR-PAR-UP-200")]
        print(f"{b:>5.1f} " + " ".join(f"{v:>+18,.2f}" for v in vals))
    print("the value half (does the value response reverse?) is completed in Chapter 10 on the same positions")


def plain():
    """The earliest plain implementation: one beta, one window, one shock, in four lines of arithmetic."""
    beta = (0.50 - 0.05) / (3.25 - 1.00)
    extra = 1430000.00 * beta * 0.02
    print(f"beta = (0.50 - 0.05) / (3.25 - 1.00) = {beta:.4f}; one year of +200 bp at that beta on 1,430,000.00 costs {extra:,.2f}")
    print("it ignores the lag, the floor, the curve and the window; the engine adds each of them as a stated parameter")


def key_answers():
    b = bh.beta_window(HIST, "nt", "2025-06-30", "2026-06-30")
    print(f"G1 nt beta 2025-06-30..2026-06-30 = {b['beta']} ; ia 2025-06-30..2025-12-31 = {bh.beta_window(HIST, 'ia', '2025-06-30', '2025-12-31')['beta']}")
    print(f"G2 partial 0.5/lag 0 vs lag 6/1.0, 3 months: {float(bh.step_cost(F(1, 2), 0, 3, 1430000)):,.2f} vs {float(bh.step_cost(1, 6, 3, 1430000)):,.2f}")
    m = bh.mix_decomposition(HIST, "2026-06-30", "2026-12-31")
    print(f"G3 mix 2026-06-30..2026-12-31: total {float(m['total']) * 100:+.4f} bp, rate {float(m['rate_then_mix'][0]) * 100:+.4f} bp, mix {float(m['rate_then_mix'][1]) * 100:+.4f} bp")
    sh = BASE.shifted(SC["SCN-PAR-UP-200"])
    o = bh.run_outputs(bh.load_register(D8 / "parameters_as_loaded.csv"), dt.date(2027, 2, 1), BASE, sh, BAL, R0)
    print(f"G4 as-run 2027-02-01 sensitivity {o['sensitivity']:+,.2f}")
    for lag in (0, 1, 3, 6):
        ps = bh.deposit_rates(R0, 0.4, lag, 0.0, BASE, sh, RUN)
        pb = bh.deposit_rates(R0, 0.4, lag, 0.0, BASE, BASE, RUN)
        print(f"R1 beta 0.4 lag {lag}: sensitivity {-(bh.deposit_interest(BAL, ps) - bh.deposit_interest(BAL, pb)):+,.2f}")
    e = bh.eme_breakeven({**bh.load_json(D8 / "eme_bank.json"), "slow_segment": {"beta": "0.25", "rate": "0.0010", "name": "x"}})
    print(f"I1 EME breakeven with slow beta 0.25: {e['breakeven_fast_share']} = {float(e['breakeven_fast_share']) * 100:.4f}%")
    sh2 = BASE.shifted(SC["SCN-SHORT-UP-100"])
    for beta in (0.2, 0.4):
        ps = bh.deposit_rates(R0, beta, 3, 0.0, BASE, sh2, RUN)
        pb = bh.deposit_rates(R0, beta, 3, 0.0, BASE, BASE, RUN)
        print(f"I2 SCN-SHORT-UP-100 beta {beta}: DP-0002 sensitivity {-(bh.deposit_interest(BAL, ps) - bh.deposit_interest(BAL, pb)):+,.2f}")
    print(f"RA reassessment: ia beta 2026-01-30..2026-06-30 = {bh.beta_window(HIST, 'ia', '2026-01-30', '2026-06-30')['beta']}")


PROBES = {"observe": observe, "beta-by-hand": beta_by_hand, "lag-vs-partial": lag_vs_partial, "floor": floor, "competing": competing,
          "prepay": prepay, "separately": separately, "lineage": lineage, "eme": eme, "mutual": mutual,
          "investigation2": investigation2, "plain": plain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
