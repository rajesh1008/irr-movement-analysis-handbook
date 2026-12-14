#!/usr/bin/env python3
"""Chapter 10 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch10_value.py {one-flow,convention,bridge,after-horizon,discount-only,cash-flow-change,order,
       separation,behaviour,deposit-grid,mortgage-shock,truncation,key-rate,convexity,generic,investigation2,mutual,plain,key-answers}
Reads data/ch10 (value policy, note), the Chapter 6 tape, the Chapter 7 curves, the Chapter 8 register and the Chapter 9 book. Synthetic.
"""
import sys
from fractions import Fraction as F
from pathlib import Path

from irr_walk import cash_flows as cf
from irr_walk import earnings as er
from irr_walk import value as vl

ROOT = Path(__file__).resolve().parents[1]
BK = vl.Book(ROOT / "data" / "ch10")
CB = BK.curve()
BOOK_IDS = {"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001", "LN-0005"}
SCN = BK.policy["scenarios"]


def sg(x, w=12):
    return f"{x:>+{w},.2f}"


def one_flow():
    """One flow valued by hand: the final HG-0001 settlement, the note's maturity payment, and the check against the engine."""
    for pid in ("NT-0006",):
        r = [x for x in vl.flows(BK, CB, CB, False, include={pid})]
        for x in r:
            t = (x["pay_date"] - BK.as_of).days / 365.0
            df = CB.df_on(x["pay_date"])
            print(f"{pid} {x['kind']:<4} pay {x['pay_date']} amount {x['amount']:>12,.2f} t={t:.6f} years df={df:.8f} PV {x['amount'] * df:>12,.2f}")
    n = BK.notes[0]
    days = (vl.cf._date(n["maturity"]) - vl.cf._date(n["start"])).days
    print(f"interest by hand: {n['principal']} x {n['rate']} x {days}/365 = {float(n['principal']) * float(n['rate']) * days / 365:,.2f}")


def convention():
    rows = vl.flows(BK, CB, CB, False)
    first = min(r["pay_date"] for r in rows)
    print(f"as-of {BK.as_of}; earliest flow {first}; latest flow {max(r['pay_date'] for r in rows)}; {len(rows)} flows")
    for label, asof in (("as-of date (policy)", BK.as_of), ("opening date 2026-12-31 (wrong clock)", cf._date("2026-12-31"))):
        v = sum(r["amount"] * CB.df(((r["pay_date"] - asof).days) / 365.0) for r in rows if r["pay_date"] > asof)
        print(f"discounting from {label:<40} {v:>14,.2f}")
    print("discounting from a date other than the as-of date moves every flow by the same factor; the error is a level error, not noise")


def bridge():
    sys.argv = ["value", str(ROOT / "data" / "ch10"), "--bridge"]
    vl.main(sys.argv[1:])


def after_horizon():
    rows = [r for r in vl.flows(BK, CB, CB, False) if r["position_id"] in ("HG-0001", "NT-0006", "LN-0003", "LN-0005")]
    for pid in ("HG-0001", "LN-0003", "LN-0005", "NT-0006"):
        rs = [r for r in rows if r["position_id"] == pid]
        ins = [r for r in rs if r["pay_date"] <= BK.horizon_end]
        aft = [r for r in rs if r["pay_date"] > BK.horizon_end]
        print(f"{pid}: {len(ins)} flows inside, {len(aft)} after; cash inside {sum(r['amount'] for r in ins):>12,.2f}; cash after {sum(r['amount'] for r in aft):>12,.2f}; "
              f"first flow after the horizon {min(r['pay_date'] for r in aft) if aft else '-'}")


def _dec(sid, behavioural=False, include=None):
    return vl.sensitivity(BK, sid, behavioural, include)


def discount_only():
    for sid in SCN[:2]:
        r = _dec(sid)
        print(f"{sid}: discount-only bump {sg(r['discount_only'])} on base value {r['base']:,.2f}")
    fixed = _dec("SCN-PAR-UP-200", include={"NT-0006"})
    print(f"NT-0006 alone: discount-only {sg(fixed['discount_only'])} equals full reprice {sg(fixed['ev_sens'])}: a fixed stream has no cash-flow change")
    fl = _dec("SCN-PAR-UP-200", include={"LN-0005"})
    print(f"LN-0005 alone: discount-only {sg(fl['discount_only'])} against full reprice {sg(fl['ev_sens'])}: floating cash flows re-project")


def cash_flow_change():
    for sid in SCN[:1]:
        r = _dec(sid)
        for x in r["rows"]:
            cfc = x["full"] - x["discount_only"]
            print(f"{x['position_id']:<9} discount-only {sg(x['discount_only'])}  cash-flow change {sg(cfc)}  full {sg(x['full'])}")
        print(f"book: discount-only {sg(r['discount_only'])}; cash-flow change {sg(r['cash_flow_after_discount'])}; full {sg(r['ev_sens'])}")


def order():
    for sid in SCN:
        r = _dec(sid)
        print(f"{sid:<17} full {sg(r['ev_sens'])} | disc then cf {sg(r['discount_only'])} + {sg(r['cash_flow_after_discount'])} | cf then disc {sg(r['cash_flow_first'])} + {sg(r['discount_after_cash_flow'])} | interaction {sg(r['interaction'])}")


def separation():
    pairs = {"SCN-PAR-UP-200": "PAIR-PAR-UP-200", "SCN-PAR-DN-200": "PAIR-PAR-DN-200", "SCN-TWIST-STEEP": "PAIR-TWIST-STEEP", "SCN-SHORT-UP-100": "PAIR-SHORT-UP-100"}
    eb = er.Book(ROOT / "data" / "ch09")
    print(f"{'scenario':<17} {'EARN_SENS_12M':>14} {'EV_SENS':>14}  signs")
    for sid, pid in pairs.items():
        e = er.run_pair(eb, pid)["consolidation"]["delta"]
        v = _dec(sid, include=BOOK_IDS)["ev_sens"]
        print(f"{sid:<17} {sg(e, 14)} {sg(v, 14)}  {'differ' if e * v < 0 else 'agree'}")
    nt = vl.note_earnings(BK, None, None)["NT-0006"]
    print(f"NT-0006 alone: EARN_SENS_12M {nt['delta']:+.2f} (accrual {nt['base']:,.2f} on both paths, cash received inside horizon {nt['cash_inside_horizon']:.2f}); "
          f"EV_SENS {_dec('SCN-PAR-UP-200', include={'NT-0006'})['ev_sens']:+,.2f}")


def behaviour():
    for sid in SCN:
        s, b = _dec(sid), _dec(sid, True)
        print(f"{sid:<17} static EV_SENS {sg(s['ev_sens'])} | behavioural {sg(b['ev_sens'])} | difference {sg(b['ev_sens'] - s['ev_sens'])}")
    dp = _dec("SCN-PAR-UP-200", True, {"DP-0002"})
    mt = _dec("SCN-PAR-UP-200", True, {"LN-0002"})
    ds = _dec("SCN-PAR-UP-200", False, {"DP-0002"})
    ms = _dec("SCN-PAR-UP-200", False, {"LN-0002"})
    print(f"DP-0002 PAR-UP-200: static {sg(ds['ev_sens'])}, behavioural {sg(dp['ev_sens'])}; LN-0002: static {sg(ms['ev_sens'])}, behavioural {sg(mt['ev_sens'])}")


def deposit_grid():
    print(f"{'beta':>5} {'EV_SENS DP-0002 PAR-UP-200':>28} {'TWIST-STEEP':>14} {'SHORT-UP-100':>14}")
    for b in (0.0, 0.2, 0.4, 0.6, 1.0):
        vals = [vl.sensitivity(BK, s, True, {"DP-0002"}, b)["ev_sens"] for s in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP", "SCN-SHORT-UP-100")]
        print(f"{b:>5.1f} {sg(vals[0], 28)} {sg(vals[1], 14)} {sg(vals[2], 14)}")


def mortgage_shock():
    for sid in ("SCN-BASE", "SCN-PAR-UP-200", "SCN-PAR-DN-200"):
        c = BK.curve(sid)
        i = vl.mortgage_cpr(BK, c)
        print(f"{sid:<15} refinancing rate {i['refi']:.4%} -> cpr {i['cpr']:.4%}")
    r = vl.sensitivity(BK, "SCN-PAR-UP-200", True, {"LN-0002"})
    print(f"LN-0002 behavioural: discount-only {sg(r['discount_only'])}, cash-flow change {sg(r['cash_flow_after_discount'])}, EV_SENS {sg(r['ev_sens'])}")


def truncation():
    sys.exit(vl.main([str(ROOT / "data" / "ch10"), "--truncate"]))


def key_rate():
    sys.exit(vl.main([str(ROOT / "data" / "ch10"), "--key-rate"]))


def convexity():
    print(f"{'shift bp':>9} {'EV_SENS':>14} {'linear from +/-100':>20}")
    one = {}
    for g in (-200, -100, 100, 200):
        BK.scen[f"SCN-G{g}"] = {"scenario_id": f"SCN-G{g}", "kind": "parallel", "parallel_bp": g}
        one[g] = vl.sensitivity(BK, f"SCN-G{g}")["ev_sens"]
    slope = (one[100] - one[-100]) / 200.0
    for g in (-200, -100, 100, 200):
        print(f"{g:>+9d} {sg(one[g], 14)} {sg(slope * g, 20)}")
    print(f"central slope {slope:,.2f} per bp; curvature (up + down) at 200 bp {sg(one[200] + one[-200])}")


def generic():
    s, b = _dec("SCN-PAR-UP-200"), _dec("SCN-PAR-UP-200", True)
    print("three stand-in definitions of one parallel +200 bp value change on the same book (our own illustrations, not any published rule):")
    print(f"  A static contractual flows, discount-only bump          {sg(s['discount_only'])}")
    print(f"  B static contractual flows, full reprice (internal)     {sg(s['ev_sens'])}")
    print(f"  C behavioural flows, full reprice (internal, approved parameters) {sg(b['ev_sens'])}")
    print(f"  spread between the largest and smallest {max(s['discount_only'], s['ev_sens'], b['ev_sens']) - min(s['discount_only'], s['ev_sens'], b['ev_sens']):,.2f}; each is a defensible answer to a different question")


def investigation2():
    eb = er.Book(ROOT / "data" / "ch09")
    print(f"{'scenario':<17} {'beta':>5} {'EARN_SENS_12M DP-0002':>22} {'EV_SENS DP-0002 (beh.)':>24}")
    for sid, pid in (("SCN-PAR-UP-200", "PAIR-PAR-UP-200"), ("SCN-TWIST-STEEP", "PAIR-TWIST-STEEP"), ("SCN-SHORT-UP-100", "PAIR-SHORT-UP-100")):
        for b in (0.2, 0.4, 0.6):
            res = er.run_pair(eb, pid, beta=b)
            e = sum(x["delta"] for x in res["rows"] if x["position_id"] == "DP-0002" and not x["transfer_id"])
            v = vl.sensitivity(BK, sid, True, {"DP-0002"}, b)["ev_sens"]
            print(f"{sid:<17} {b:>5.1f} {sg(e, 22)} {sg(v, 24)}")


def mutual():
    m = vl.json.loads((ROOT / "data" / "ch10" / "mutual.json").read_text())
    r0, sh = F(m["base_rate"]), F(m["shock_bp"], 10000)

    def pv_(p, c, n, r):
        return sum(p * c / (1 + r) ** t for t in range(1, n + 1)) + p / (1 + r) ** n

    a = m["assets"][0]
    L = m["liabilities"][0]
    out = {}
    for lab, r in (("base", r0), ("shock", r0 + sh)):
        va = pv_(F(a["principal"]), F(a["rate"]), a["years"], r)
        vl_ = pv_(F(L["principal"]), F(L["rate"]), L["years_modelled"], r)
        out[lab] = (va, vl_, va - vl_)
    print(f"{'':<7} {'assets':>12} {'shares (3y)':>12} {'equity value':>13}")
    for lab, (va, vl_, e) in out.items():
        print(f"{lab:<7} {float(va):>12,.2f} {float(vl_):>12,.2f} {float(e):>13,.2f}")
    print(f"EV change {float(out['shock'][2] - out['base'][2]):+,.2f}; with contractual on-demand shares (value at par {m['liabilities'][1]['principal']}): "
          f"{float((out['shock'][0] - F(m['liabilities'][1]['principal'])) - (out['base'][0] - F(m['liabilities'][1]['principal']))):+,.2f}")


def plain():
    s, b = _dec("SCN-PAR-UP-200"), _dec("SCN-PAR-UP-200", True)
    print("In plain words: the book is worth", f"{s['base']:,.2f}", "today on the base curve. If every rate rose by 2 per cent, the value of everything it will receive and pay would fall by",
          f"{-s['ev_sens']:,.2f}", "on contractual flows and by", f"{-b['ev_sens']:,.2f}", "once the approved behaviour is allowed to change the cash flows.")


def key_answers():
    s = _dec("SCN-PAR-UP-200")
    print(f"EV_SENS PAR-UP-200 {s['ev_sens']:+,.2f}; discount-only {s['discount_only']:+,.2f}; cash-flow change {s['cash_flow_after_discount']:+,.2f}; interaction {s['interaction']:+,.2f}")
    print(f"base value {s['base']:,.2f}")


FUNCS = {"one-flow": one_flow, "convention": convention, "bridge": bridge, "after-horizon": after_horizon, "discount-only": discount_only,
         "cash-flow-change": cash_flow_change, "order": order, "separation": separation, "behaviour": behaviour, "deposit-grid": deposit_grid,
         "mortgage-shock": mortgage_shock, "truncation": truncation, "key-rate": key_rate, "convexity": convexity, "generic": generic,
         "investigation2": investigation2, "mutual": mutual, "plain": plain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in FUNCS:
        print(__doc__)
        sys.exit(2)
    FUNCS[sys.argv[1]]()
