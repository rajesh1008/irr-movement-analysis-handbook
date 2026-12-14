#!/usr/bin/env python3
"""Chapter 6 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch06_cash_flows.py {amortise,identity,recast,weekend,keys,revolver,hedge,exits,
       feed,tape,pv-schedule,rollover,mutual,cross-border,plain,key-answers}
Reads data/ch06 (positions and events) and the Chapter 5 calendar. Money in XTS currency units. Synthetic.
"""
import copy
import datetime as dt
import json
import sys
from decimal import Decimal as D
from pathlib import Path

from irr_walk import cash_flows as cf

ROOT = Path(__file__).resolve().parents[1]
D6 = ROOT / "data" / "ch06"
PF = cf.load_portfolio(D6)
EV = cf.load_events(D6 / "events.csv", PF)
O, C = PF["opening_date"], PF["closing_date"]


def amortise():
    p = cf.pos(PF, "LN-0001")
    r = p["rate"] / 12
    print(f"LN-0001: {p['principal']:,.2f} XTS at {p['rate']} a year, 30/360 monthly (one twelfth of a year per period), 12 level instalments")
    print(f"monthly rate {r}; instalment = B*r/(1-(1+r)^-n) = {cf.annuity(p['principal'], r, 12):,.2f} (rounded half-up to cents)")
    print(f"{'no':>2} {'due':<10} {'paid':<10} {'opening':>13} {'interest':>10} {'principal':>12} {'closing':>13}")
    bal, ti, tp = p["principal"], D(0), D(0)
    rows = cf.schedule(PF, "LN-0001", EV)
    for i in range(0, len(rows), 2):
        pr, it = rows[i], rows[i + 1]
        ti, tp = ti + it["amount"], tp + pr["amount"]
        print(f"{i // 2 + 1:>2} {pr['unadjusted']} {pr['pay_date']} {bal:>13,.2f} {it['amount']:>10,.2f} {pr['amount']:>12,.2f} {bal - pr['amount']:>13,.2f}")
        bal -= pr["amount"]
    print(f"total principal {tp:,.2f} (equals the amount lent); total interest {ti:,.2f}; final instalment "
          f"{rows[-2]['amount'] + rows[-1]['amount']:,.2f} absorbs the rounding of the level instalment")


def identity():
    rf = {r["position_id"]: r for r in cf.rollforward(PF, EV)}
    r = rf["LN-0002"]
    print(f"LN-0002, {O} -> {C}:")
    print(f"  opening principal {r['opening']:,.2f}\n  + draws {r['draws']:,.2f}\n  - scheduled principal {r['scheduled']:,.2f} (instalment 7, due Fri 01 Jan, a holiday; paid Mon 04 Jan)"
          f"\n  - prepayments {r['prepayments']:,.2f} (EV-02)\n  = derived closing {r['derived']:,.2f}; source closing {r['closing']:,.2f}; {'agrees' if r['closes'] else 'BREAK'}")
    r = rf["LN-0003"]
    print(f"LN-0003: opening {r['opening']:,.2f} + draws {r['draws']:,.2f} - scheduled {r['scheduled']:,.2f} - prepayments {r['prepayments']:,.2f} = {r['derived']:,.2f}")
    a = [x for x in rf.values() if x["side"] == "asset"]
    s = lambda k: sum((x[k] for x in a), D(0))
    print(f"asset side: {s('opening'):,.2f} + new {s('new'):,.2f} + draws {s('draws'):,.2f} - scheduled {s('scheduled'):,.2f} - prepaid {s('prepayments'):,.2f} "
          f"- removed {s('removals'):,.2f} = {s('derived'):,.2f}; closing {s('closing'):,.2f}")
    broken = copy.deepcopy(EV)
    broken = [e for e in broken if e["event_id"] != "EV-02"]
    r2 = {x["position_id"]: x for x in cf.rollforward(PF, broken)}["LN-0002"]
    fb = cf.load_balances(D6 / "closing_balances.csv")["LN-0002"]
    print(f"without the prepayment event the derived closing would be {r2['derived']:,.2f} against the source {fb:,.2f}: a break of {r2['derived'] - fb:,.2f}")


def recast():
    before = [f for f in cf.schedule(PF, "LN-0002", []) if f["leg"] == "PRIN" and f["flow_type"] == "SCHEDULED"]
    after = [f for f in cf.schedule(PF, "LN-0002", EV) if f["leg"] == "PRIN" and f["flow_type"] == "SCHEDULED"]
    ib = cf.schedule(PF, "LN-0002", [])
    ia = cf.schedule(PF, "LN-0002", EV)
    inst = lambda fl, k: sum((f["amount"] for f in fl if f["unadjusted"].isoformat() == k and f["flow_type"] in ("SCHEDULED", "INTEREST")), D(0))
    print(f"LN-0002 level instalment before EV-02: {inst(ib, '2027-02-01'):,.2f}; after the 200,000.00 prepayment, recast over 29 remaining: {inst(ia, '2027-02-01'):,.2f}")
    kb, ka = {f["key"] for f in before}, {f["key"] for f in after}
    print(f"scheduled-principal keys before {len(kb)}, after {len(ka)}, common {len(kb & ka)}: recast keeps every key and changes amounts")
    p = cf.pos(PF, "LN-0002")
    r = p["rate"] / 12
    bal = cf.balance_at(PF, "LN-0002", dt.date(2027, 1, 4), EV)
    pay, n = inst(ib, "2027-02-01"), 0
    while bal > 0:
        n += 1
        bal = bal + cf.r2(bal * r) - min(pay, bal + cf.r2(bal * r))
    print(f"reduce-term alternative: keep {pay:,.2f} a month; the balance is repaid after {n} more instalments instead of 29, "
          f"so {29 - n} instalment dates ({2 * (29 - n)} keys) leave the tape as DROPPED")


def weekend():
    for pid in ("DP-0003", "LN-0001"):
        p = cf.pos(PF, pid)
        print(f"{pid}: final date {p.get('maturity', dt.date(2027, 1, 31)):%a %d %b %Y}; contract convention {p['bdc']}, accrual {p['accrual']}")
        for bdc in ("following", "modified_following", "preceding"):
            fl = [f for f in cf.schedule(PF, pid, EV, bdc=bdc) if f["unadjusted"] == dt.date(2027, 1, 31)]
            it = next(f for f in fl if f["leg"] == "INT")
            days = (it["accrual_end"] - it["accrual_start"]).days if it["accrual_start"] else None
            on = cf.in_perimeter(PF, pid, C, EV, bdc)
            walk = "January walk (gone at the 29 Jan close)" if it["pay_date"] <= C else "February walk (still on the 29 Jan tape)"
            print(f"  {bdc:<19} pays {it['pay_date']:%a %d %b}  interest {it['amount']:>11,.2f}" + (f" ({days} days)" if days else " (unadjusted accrual)") +
                  f"  on 29 Jan tape: {'yes' if on else 'no '}  runoff in the {walk}")
    un = [f for f in cf.schedule(PF, "DP-0003", EV, accrual="unadjusted") if f["leg"] == "INT"][0]
    fo = [f for f in cf.schedule(PF, "DP-0003", EV, bdc="following") if f["leg"] == "INT"][0]
    mf = [f for f in cf.schedule(PF, "DP-0003", EV) if f["leg"] == "INT"][0]
    p = cf.pos(PF, "DP-0003")
    print(f"DP-0003 with unadjusted accrual (to Sun 31 Jan, {(un['accrual_end'] - un['accrual_start']).days} days): interest {un['amount']:,.2f} whichever day it is paid")
    print(f"one day's interest on DP-0003: {p['principal'] * p['rate'] / 365:,.4f}; following minus modified following: {fo['amount'] - mf['amount']:,.2f} (three days)")


def keys():
    sched_open = cf.tape(PF, O, EV)
    sched_close = cf.tape(PF, C, EV)
    def seq_keys(tp):
        out, n = {}, {}
        for f in tp:
            n[f["position_id"]] = n.get(f["position_id"], 0) + 1
            out[f"{f['position_id']}#{n[f['position_id']]}"] = f["amount"]
        return out
    a, b = seq_keys(sched_open), seq_keys(sched_close)
    same = sum(1 for k in a if k in b and a[k] == b[k])
    print(f"sequence keys (position#row): opening {len(a)}, closing {len(b)}, matching amounts {same}, apparently changed {sum(1 for k in a if k in b and a[k] != b[k])}, "
          f"apparently vanished {len(set(a) - set(b))}")
    d = cf.tape_diff(sched_open, sched_close, O, C)
    print("stable keys (position|leg|type|unadjusted date): " + ", ".join(f"{s.lower()} {sum(1 for x in d if x['status'] == s)}" for s in ("UNCHANGED", "CHANGED", "SETTLED", "DROPPED", "NEW")))
    x = next(f for f in sched_close if f["position_id"] == "LN-0001" and f["leg"] == "PRIN")
    print(f"example: {x['key']} pays {x['pay_date']}; the key keeps the contractual date even though the cash moves to Monday")
    print(f"LN-0002 as sequence keys: row 1 opening {a['LN-0002#1']:,.2f} (January interest) vs closing {b['LN-0002#1']:,.2f} (February interest): "
          f"row 1 is a different instalment on each date")


def revolver():
    f = next(x for x in cf.schedule(PF, "LN-0003", EV) if x["unadjusted"] == dt.date(2027, 1, 20) and x["leg"] == "INT")
    p = cf.pos(PF, "LN-0003")
    a, b, c = dt.date(2026, 12, 20), dt.date(2027, 1, 12), dt.date(2027, 1, 20)
    s1 = D("400000") * p["rate"] * D((b - a).days) / D(365)
    s2 = D("650000") * p["rate"] * D((c - b).days) / D(365)
    print(f"LN-0003 interest for 20 Dec -> 20 Jan: 400,000.00 x 7% x {(b - a).days}/365 = {s1:,.4f}; 650,000.00 x 7% x {(c - b).days}/365 = {s2:,.4f}; total {cf.r2(s1 + s2):,.2f} (engine {f['amount']:,.2f})")
    op = next(x for x in cf.tape(PF, O, EV) if x["key"] == f["key"])
    print(f"the opening tape projected {op['amount']:,.2f} for the same key: it knew the drawn balance, not the draw on 12 Jan; difference {f['amount'] - op['amount']:,.2f}")
    print(f"limit {p['limit']:,.2f}; drawn at close {cf.balance_at(PF, 'LN-0003', C, EV):,.2f}; undrawn {p['limit'] - cf.balance_at(PF, 'LN-0003', C, EV):,.2f} is a commitment, not a cash flow on the tape")
    feb = next(x for x in cf.tape(PF, C, EV) if x["key"] == "LN-0003|INT|INTEREST|2027-02-20")
    print(f"February interest on the closing tape {feb['amount']:,.2f}; charged wrongly on the full limit it would be {cf.r2(p['limit'] * p['rate'] * D(31) / D(365)):,.2f}")
    too = [*EV, {"event_id": "EV-X", "position_id": "LN-0003", "event_type": "DRAW", "effective_date": dt.date(2027, 1, 26), "amount": D("400000.00"), "reason": "probe", "known_at": ""}]
    try:
        cf.schedule(PF, "LN-0003", too)
    except cf.TapeError as e:
        print(f"a further draw of 400,000.00: REJECTED: {e}")


def hedge():
    p = cf.pos(PF, "HG-0001")
    print(f"HG-0001 pay fixed {p['fixed_rate']} / receive floating, quarterly, {p['bdc']}, accrual {p['accrual']}")
    for d in (O, C):
        print(f"  as of {d}: notional {cf.notional_at(p, d):,.2f}")
        for f in cf.tape(PF, d, EV):
            if f["position_id"] == "HG-0001" and f["leg"] == "FLT":
                print(f"    {f['key']:<32} {f['pay_date']}  notional {f['balance']:>12,.2f}  rate {f['rate']:<7} {f['amount']:>10,.2f}  {f['status']}")
    print("the fixing for 29 Jan 2027 was set on 29 Jan; the opening tape could only project it at the last fixing it knew (0.031)")


def exits():
    rf = cf.rollforward(PF, EV)
    run = sum((r["scheduled"] + r["prepayments"] for r in rf), D(0))
    rem = sum((r["removals"] for r in rf), D(0))
    print(f"correct classification: runoff (scheduled + prepaid principal, by cash) {run:,.2f}; removals {rem:,.2f}")
    for x in cf.exits(PF, EV):
        print(f"  {x['position_id']}: {x['exit']} {x['date']}, {x['amount']:,.2f} -> {x['class']}")
    naive = cf.naive_runoff(PF, EV)
    missing = sum((r["opening"] for r in rf if r["opening"] and not r["closing"]), D(0))
    print(f"naive classification: runoff = principal cash {run:,.2f} + opening balance of every key missing at the close {missing:,.2f} = {naive:,.2f}")
    tot_open = sum((r["opening"] for r in rf), D(0))
    tot_close = sum((r["closing"] for r in rf), D(0))
    other = sum((r["new"] + r["draws"] + r["balance_changes"] for r in rf), D(0))
    print(f"identity check: opening {tot_open:,.2f} + new, draws, balance changes {other:,.2f} - runoff - removals must equal closing {tot_close:,.2f}")
    print(f"  correct: {tot_open + other - run - rem:,.2f} ({'closes' if tot_open + other - run - rem == tot_close else 'BREAK'})")
    print(f"  naive:   {tot_open + other - naive:,.2f} (BREAK of {tot_open + other - naive - tot_close:,.2f}: the two matured deposits are subtracted twice)")
    print(f"  the transfer of {rem:,.2f} sits inside the naive runoff instead of the removals line: misclassified, yet invisible to the identity")
    bad = cf.load_events(D6 / "events_double_exit.csv", PF)
    try:
        cf.exits(PF, bad)
    except cf.TapeError as e:
        print(f"events_double_exit.csv: REJECTED: {e}")


def feed():
    for name, bdc in (("closing_balances.csv", None), ("closing_balances_feed_b.csv", None), ("closing_balances_feed_b.csv", "following")):
        res = cf.check_feed(PF, EV, cf.load_balances(D6 / name), C, bdc)
        br = [r for r in res if not r[3]]
        print(f"{name} derived on {bdc or 'contract conventions'}: {len(br)} break(s)" + "".join(f"; {r[0]} derived {r[1] if r[1] is not None else 'absent'} feed {r[2]}" for r in br))
    print("feed B agrees only when every maturity is rolled 'following': it ignored DP-0003's modified-following contract term")


def tape_probe():
    tp = cf.tape(PF, C, EV)
    print(f"cash-flow tape {PF['portfolio_id']} {PF['entity_id']} {PF['currency']} as of {C} (first ten rows by pay date)")
    print(f"{'key':<36} {'pay date':<10} {'amount':>14} {'accrual':<23} {'balance':>14} {'rate':<6} status")
    for f in tp[:10]:
        acc = f"{f['accrual_start']}..{f['accrual_end']}" if f["accrual_start"] else "-"
        print(f"{f['key']:<36} {f['pay_date']} {f['amount']:>14,.2f} {acc:<23} {(f['balance'] or 0):>14,.2f} {str(f['rate'] or '-'):<6} {f['status']}")
    by = {}
    for f in tp:
        by.setdefault(f["position_id"], [0, D(0)])
        by[f["position_id"]][0] += 1
        by[f["position_id"]][1] += f["amount"]
    print("rows by position: " + "; ".join(f"{k} {v[0]} ({v[1]:,.2f})" for k, v in by.items()))
    print(f"statuses: " + ", ".join(f"{s} {sum(1 for f in tp if f['status'] == s)}" for s in ("CONTRACTUAL", "PROJECTED")))


def pv_schedule():
    orc = json.loads((D6 / "oracle.json").read_text())
    for d, key in ((O, "pv_opening"), (C, "pv_closing")):
        rows = cf.pv_schedule(cf.tape(PF, d, EV), d, PF["flat_rate_for_pv"])
        tot = sum(r["pv"] for r in rows)
        print(f"PV schedule as of {d} at flat {PF['flat_rate_for_pv']} (annual compounding, t = days/365): {len(rows)} flows, PV {tot:,.2f}; oracle {orc[key]:,.2f}; "
              f"{'agree' if abs(tot - orc[key]) < 1e-6 else 'DISAGREE'}")
    by = {}
    for d, i in ((O, 0), (C, 1)):
        for r in cf.pv_schedule(cf.tape(PF, d, EV), d, PF["flat_rate_for_pv"]):
            by.setdefault(r["position_id"], [0.0, 0.0])[i] += r["pv"]
    print("change in PV by position, same flat rate on both dates: " + "; ".join(f"{k} {v[1] - v[0]:+,.2f}" for k, v in by.items()))
    print(f"total change {sum(v[1] - v[0] for v in by.values()):+,.2f}; of which the two matured deposits {-(by['DP-0001'][0] + by['DP-0003'][0]):+,.2f}")
    rows = cf.pv_schedule(cf.tape(PF, C, EV), C, PF["flat_rate_for_pv"])
    print(f"{'key':<36} {'pay date':<10} {'t':>8} {'df':>10} {'amount':>14} {'pv':>14}")
    for r in rows:
        if r["position_id"] in ("DP-0004", "HG-0001") or r["key"].startswith("LN-0001"):
            print(f"{r['key']:<36} {r['pay_date']} {r['t']:>8.5f} {r['df']:>10.7f} {r['amount']:>14,.2f} {r['pv']:>14,.2f}")


def rollover():
    rf = {r["position_id"]: r for r in cf.rollforward(PF, EV)}
    print(f"policy A (new key, lineage link DP-0004.rollover_of = DP-0001): DP-0001 runoff {rf['DP-0001']['scheduled']:,.2f}; DP-0004 new business {rf['DP-0004']['new']:,.2f}; "
          f"customer kept {rf['DP-0004']['new']:,.2f} with the bank")
    print(f"policy B (continuation: one key, rate reset to 0.031 on 15 Jan): runoff 0.00; new business 0.00; balance 500,000.00 -> 500,000.00; repricing event only")
    print("both policies close the balance identity; they disagree on how much runoff and new business the walk reports, so the policy must be written on the tape")


def mutual():
    p = cf.pos(PF, "LN-0002")
    bal = cf.balance_at(PF, "LN-0002", O, EV)
    r = p["rate"] / 12
    base = cf.annuity(bal, r, 30)
    rows = []
    for over in (D("0"), D("5000"), D("20000")):
        b, n = bal, 0
        while True:
            n += 1
            i = cf.r2(b * r)
            if b + i <= base + over or n == 30:
                break
            b = b + i - (base + over)
        rows.append((over, n))
    print(f"mutual setting: a member mortgage of {bal:,.2f} with {base:,.2f} due monthly for 30 months; overpayments reduce the term (the society's rule)")
    for over, n in rows:
        print(f"  monthly overpayment {over:>8,.2f}: repaid in {n} months; {2 * (30 - n)} keys dropped from the tape; runoff each month = scheduled principal + {over:,.2f}")


def cross_border():
    lo = cf.balance_at(PF, "LN-0004", O, EV)
    print(f"LN-0004 {lo:,.2f} leaves ENT-DRB on 20 Jan (EV-04 TRANSFER_OUT) and enters ENT-CBG on the same date")
    print(f"  ENT-DRB walk: removal {lo:,.2f} (perimeter change, not runoff)")
    print(f"  ENT-CBG walk: entrant {lo:,.2f} (perimeter change, not new business)")
    print(f"  group walk:   0.00 change in principal; no runoff, no new business; the borrower paid nothing")
    print("  a transfer reported as runoff in one entity and new business in the other inflates both group totals by the same amount")


def plain():
    """The earliest plain implementation: one loan, by hand-shaped arithmetic, no engine."""
    bal, r, n = D("1200000.00"), D("0.005"), 12
    pmt = (bal * r / (1 - (1 + r) ** -n)).quantize(D("0.01"))
    for i in range(1, n + 1):
        it = (bal * r).quantize(D("0.01"))
        pr = bal if i == n else pmt - it
        bal -= pr
    print(f"plain loop: instalment {pmt}, balance after 12 payments {bal}; engine instalment {cf.annuity(D('1200000.00'), r, 12)}")
    print(f"(1 + r)^12 = {(1 + r) ** 12:.10f}; its reciprocal {(1 + r) ** -12:.10f}; one minus that {1 - (1 + r) ** -12:.10f}")
    print(f"unit traps: annual rate 0.06 used as a monthly rate -> {cf.annuity(D('1200000.00'), D('0.06'), 12):,.2f}; "
          f"percent 0.5 used as a decimal -> {cf.annuity(D('1200000.00'), D('0.5'), 12):,.2f}; zero rate -> {cf.annuity(D('1200000.00'), D('0'), 12):,.2f}")


def key_answers():
    rf = {r["position_id"]: r for r in cf.rollforward(PF, EV)}
    print(f"G1 LN-0001 instalment {cf.annuity(D('1200000.00'), D('0.005'), 12):,.2f}; balance at {O} {rf['LN-0001']['opening']:,.2f}")
    print(f"G2 LN-0002 closing {rf['LN-0002']['closing']:,.2f} = {rf['LN-0002']['opening']:,.2f} - {rf['LN-0002']['scheduled']:,.2f} - {rf['LN-0002']['prepayments']:,.2f}")
    it = {bdc: next(f for f in cf.schedule(PF, "DP-0003", EV, bdc=bdc) if f["leg"] == "INT") for bdc in ("following", "modified_following")}
    print(f"G3 DP-0003 interest following {it['following']['amount']:,.2f} on {it['following']['pay_date']}; modified following {it['modified_following']['amount']:,.2f} on {it['modified_following']['pay_date']}")
    print(f"R1 naive runoff {cf.naive_runoff(PF, EV):,.2f}; correct runoff {sum((r['scheduled'] + r['prepayments'] for r in rf.values()), D(0)):,.2f}")
    print(f"I1 tape rows at close {len(cf.tape(PF, C, EV))}; at open {len(cf.tape(PF, O, EV))}")


PROBES = {"amortise": amortise, "identity": identity, "recast": recast, "weekend": weekend, "keys": keys, "revolver": revolver,
          "hedge": hedge, "exits": exits, "feed": feed, "tape": tape_probe, "pv-schedule": pv_schedule, "rollover": rollover,
          "mutual": mutual, "cross-border": cross_border, "plain": plain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in PROBES:
        raise SystemExit(f"usage: {sys.argv[0]} {{{','.join(PROBES)}}}")
    PROBES[sys.argv[1]]()
