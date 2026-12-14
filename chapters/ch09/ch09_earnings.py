#!/usr/bin/env python3
"""Chapter 9 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch09_earnings.py {one-loan,identical,same-path,which-lines,spread-fixing-ftp,transfer,
       cancel,timing,buckets,shock-units,formal,residual,pairs,mutual,plain,key-answers}
Reads data/ch09 (book policy, commercial book, FTP rules and variants, pairs), the Chapter 6 tape, the Chapter 7 curves
and the Chapter 8 register. Synthetic.
"""
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

from irr_walk import behaviour as bh
from irr_walk import cash_flows as cf
from irr_walk import earnings as er

ROOT = Path(__file__).resolve().parents[1]
D9 = ROOT / "data" / "ch09"
BOOK = er.Book(D9)


def res(pair="PAIR-PAR-UP-200", book=BOOK, **kw):
    return er.run_pair(book, pair, **kw)


def one_loan():
    r = res()
    row = next(x for x in r["rows"] if x["line_id"] == "LN-0005:CLIENT")
    print("LN-0005: 600,000.00 at the three-month reference plus 2.10%, quarterly, fixed in advance")
    for sb, ss in zip(row["seg_base"], row["seg_shock"]):
        print(f"  {sb['start']} .. {sb['end']} ({sb['days']:>2} days)  reference base {sb['reference'] * 100:.4f}% shock {ss['reference'] * 100:.4f}%  "
              f"income base {sb['amount']:>9,.2f} shock {ss['amount']:>9,.2f}  delta {ss['amount'] - sb['amount']:+9,.2f}")
    sb = row["seg_base"][1]
    print(f"  by hand, second period base: 600,000.00 x ({sb['reference'] * 100:.4f}% + 2.10%) x {sb['days']}/365 = {600000 * sb['rate'] * sb['days'] / 365:,.2f}")
    print(f"  line totals: base {row['base']:,.2f}, shock {row['shock']:,.2f}, delta {row['delta']:+,.2f}; the first period's fixing (3.28%) was known on {r['as_of']}")


def identical():
    for p in ("PAIR-IDENTITY", "PAIR-IDENTITY-SHAPED"):
        r = res(p)
        nz = [x["line_id"] for x in r["rows"] if x["delta"] != 0.0]
        segs = sum(len(x["seg_base"]) for x in r["rows"])
        print(f"{p}: {len(r['rows'])} lines, {segs} segments; lines with a non-zero delta: {len(nz)}; EARN_SENS_12M {r['consolidation']['delta']!r}")
    try:
        res("PAIR-MIXED-PARAMS")
    except er.EarningsError as e:
        print(f"PAIR-MIXED-PARAMS: REJECTED: {e}")


def same_path():
    raw = BOOK.curve("CRV-XTS-20270129", "SCN-BASE")
    from irr_walk import curves as cv
    unshifted = cv.build(BOOK.quotes, "CRV-XTS-20270129", BOOK.cal)
    diffs = [abs(a[3] - b[3]) for a, b in zip(raw.pillars, unshifted.pillars)]
    print(f"pillar discount factors: unshifted curve vs the same curve shifted by 0 bp: max difference {max(diffs):.3e}; identical: {max(diffs) == 0.0}")
    p = BOOK.params("2027-01-29")
    a = er.income(BOOK, "2027-01-29", unshifted, unshifted, p)
    b = er.income(BOOK, "2027-01-29", raw, raw, p)
    ta = sum(l["total"] for l in a["lines"].values() if not l["transfer_id"])
    tb = sum(l["total"] for l in b["lines"].values() if not l["transfer_id"])
    nz = sum(1 for k in a["lines"] if a["lines"][k]["total"] != b["lines"][k]["total"])
    print(f"group NII: base leg on the unshifted curve {ta:.10f}; shock leg on the 0 bp curve {tb:.10f}; difference {tb - ta:.3e}; lines differing in the last bits: {nz}")
    print("the engine therefore builds the base leg through the same shift as the shock leg: identical paths, identical floats, exact zero")


def which_lines():
    r = res()
    print(f"{'line':<26} {'kind':<12} {'first change':<13} months exposed  delta")
    H = r["horizon_end"]
    for x in r["rows"]:
        if x["transfer_id"]:
            continue
        fc = x["first_change"]
        months = f"{(H - fc).days / 30.4375:5.2f}" if fc else "    -"
        print(f"{x['line_id']:<26} {x['kind']:<12} {str(fc or '-'):<13} {months:>14}  {x['delta']:+,.2f}")


def spread_fixing_ftp():
    r = res()
    cl = next(x for x in r["rows"] if x["line_id"] == "LN-0005:CLIENT")
    bu = [x for x in r["rows"] if x["position_id"] == "LN-0005" and x["kind"] == "FTP_BU"]
    print(f"{'period start':<12} {'leg':<5} {'reference':>9} {'client':>8} {'FTP':>8} {'unit margin':>11} {'treasury':>9}")
    for i, sg in enumerate(cl["seg_base"]):
        for leg, segc, rows in (("base", cl["seg_base"][i], "seg_base"), ("shock", cl["seg_shock"][i], "seg_shock")):
            f = next(x for x in bu if x[rows][0]["start"] == segc["start"])[rows][0]["rate"]
            print(f"{str(segc['start']):<12} {leg:<5} {segc['reference'] * 100:8.4f}% {segc['rate'] * 100:7.4f}% {f * 100:7.4f}% {(segc['rate'] - f) * 100:10.4f}% {(f - segc['reference']) * 100:8.4f}%")
    print(f"commercial unit on LN-0005: client delta {cl['delta']:+,.2f}, FTP delta {sum(x['delta'] for x in bu):+,.2f}, net {cl['delta'] + sum(x['delta'] for x in bu):+,.2f}")
    print("contractual spread 2.10% and premium 0.15% are fixed; the fixing moves; matched floating FTP passes the move to the treasury unit")


def transfer():
    r = res()
    for pid in ("DP-0002", "LN-0002", "LN-0005"):
        legs = [x for x in r["rows"] if x["position_id"] == pid and x["transfer_id"]]
        for kind in ("FTP_BU", "FTP_TRS"):
            ls = [x for x in legs if x["kind"] == kind]
            print(f"  {pid} {kind:<7} unit {ls[0]['unit']:<10} {len(ls):>2} transfers: base {sum(x['base'] for x in ls):>11,.2f} shock {sum(x['shock'] for x in ls):>11,.2f}")
        print(f"  {pid} both sides: base {sum(x['base'] for x in legs):+.10f}, shock {sum(x['shock'] for x in legs):+.10f}")


def cancel():
    for label, book, per in (("group, standard FTP", BOOK, None), ("solo view RETAIL,COMMERCIAL", BOOK, ["RETAIL", "COMMERCIAL"]),
                             ("group, treasury on ACT/360", er.Book(D9, "ftp_variant_act360.json"), None),
                             ("group, treasury blind to the scenario", er.Book(D9, "ftp_variant_blind.json"), None)):
        r = res(book=book, perimeter=per)
        c = r["consolidation"]
        n = {}
        for s in c["states"].values():
            n[s] = n.get(s, 0) + 1
        print(f"{label:<38} base {c['base']:>11,.2f} delta {c['delta']:>+10,.2f}  transfers: " + ", ".join(f"{v} {k}" for k, v in sorted(n.items()))
              + (f"; non-cancelling net delta {sum(b['net_delta'] for b in c['broken']):+,.2f}, base {sum(b['net_base'] for b in c['broken']):+,.2f}" if c["broken"] else ""))


def timing():
    r = res()
    cum = 0.0
    for s, e, b, sh, d in er.monthly_profile(r):
        cum += d
        print(f"  {s} .. {e}  delta {d:>+10,.2f}  cumulative {cum:>+11,.2f}")
    early = res(as_of=None)
    print(f"twelve-month total {cum:+,.2f}; engine {r['consolidation']['delta']:+,.2f}")


def buckets():
    """Classic repricing gap: each amount reprices once, at its next repricing date, and holds the new rate to the horizon."""
    r = res()
    H, a0, sh = r["horizon_end"], r["as_of"], 0.02
    items = []
    for x in r["rows"]:
        if x["transfer_id"] or x["delta"] == 0.0:
            continue
        if x["kind"] == "REPLACEMENT":
            for sb, ss in zip(x["seg_base"], x["seg_shock"]):
                sign = 1.0 if sb["amount"] > 0 else -1.0
                items.append((x["line_id"], sb["start"], sign * sb["notional"], ss["amount"] - sb["amount"]))
        elif x["position_id"] == "DP-0002":
            items.append((x["line_id"], cf.add_months(a0, r["params"]["lag"], False), -x["seg_base"][0]["notional"] * r["params"]["beta"], x["delta"]))
        else:
            first = next(sb for sb, ss in zip(x["seg_base"], x["seg_shock"]) if sb["amount"] != ss["amount"])
            items.append((x["line_id"], first["start"], first["notional"], x["delta"]))
    print(f"{'bucket':<8} {'net repricing amount':>20} {'midpoint weight':>15} {'bucket approx':>13} {'item approx':>12} {'engine':>10}")
    tb = ti = te = 0.0
    for lo, hi in ((0, 1), (1, 3), (3, 6), (6, 12)):
        s, e = cf.add_months(a0, lo, False), cf.add_months(a0, hi, False)
        xs = [i for i in items if s <= i[1] < e]
        amt = sum(i[2] for i in xs)
        w = 1 - (lo + hi) / 2 / 12
        ba, ia, en = amt * sh * w, sum(i[2] * sh * (H - i[1]).days / 365 for i in xs), sum(i[3] for i in xs)
        tb, ti, te = tb + ba, ti + ia, te + en
        print(f"{lo:>2}-{hi:<2}M   {amt:>20,.2f} {w:>15.4f} {ba:>+13,.2f} {ia:>+12,.2f} {en:>+10,.2f}")
    print(f"{'total':<8} {'':>20} {'':>15} {tb:>+13,.2f} {ti:>+12,.2f} {te:>+10,.2f}")
    print("bucket approx: net amount x 2% x (1 - bucket midpoint / 12); item approx: amount x 2% x (horizon end - repricing date) / 365")


def shock_units():
    from irr_walk import curves as cv
    b = BOOK.curve("CRV-XTS-20270129", "SCN-BASE")
    s = BOOK.curve("CRV-XTS-20270129", "SCN-PAR-UP-200")
    for d1, d2 in ((dt.date(2027, 4, 29), dt.date(2027, 7, 29)), (dt.date(2027, 7, 29), dt.date(2027, 10, 29)), (dt.date(2027, 2, 1), dt.date(2028, 1, 29))):
        fb, fs = b.forward(d1, d2), s.forward(d1, d2)
        print(f"  simple forward {d1} .. {d2}: base {fb * 100:.4f}% shock {fs * 100:.4f}% move {(fs - fb) * 1e4:+.2f} bp")
    print("the scenario adds 200 bp to annually compounded zero rates; a simple forward over a sub-year period moves by less")


def formal():
    for order in ("PCM", "PMC", "MPC"):
        c = er.chain(BOOK, order)
        print(f"order {order}: m(x0) {c['m0']:,.2f} -> " + " -> ".join(f"{s['factor']} {s['contribution']:+,.2f}" for s in c["steps"]) + f" -> m(x1) {c['m_end']:,.2f}")
    for order in ("CPM", "CMP", "MCP"):
        try:
            er.chain(BOOK, order)
        except er.EarningsError as e:
            print(f"order {order}: infeasible ({e})")


def residual():
    ch = BOOK.policy["chain"]
    external = er.m_of(BOOK, ch["x1"], ch["pair"])
    c = er.chain(BOOK, "PC")
    print(f"external close (official run, parameter set as of {ch['x1']['params_date']}): EARN_SENS_12M {external:,.2f}")
    print(f"chain P then C from m(x0) {c['m0']:,.2f}: steps " + ", ".join(f"{s['factor']} {s['contribution']:+,.2f}" for s in c["steps"]) + f"; ends at {c['m_end']:,.2f}")
    print(f"raw residual = external close - last chain state = {external - c['m_end']:+,.2f}, with every computed step exact")
    c2 = er.chain(BOOK, "PCM")
    print(f"adding the missing model-version step M: contribution {c2['steps'][-1]['contribution']:+,.2f}; residual {external - c2['m_end']:+,.2f}")


def pairs():
    tape = cf.tape(BOOK.pf, "2027-01-29", BOOK.events)
    h = hashlib.sha256(json.dumps([[f["key"], str(f["amount"])] for f in tape]).encode()).hexdigest()[:12]
    print(f"positions: Chapter 6 tape at 2027-01-29 ({len(tape)} flows, sha256 {h}) + commercial book ({len(BOOK.commercial)} position)")
    for pid, p in BOOK.pairs.items():
        try:
            r = res(pid)
            print(f"  {pid:<21} {p['base']:<9} vs {p['shock']:<16} {r['params']['versions']:<26} EARN_SENS_12M {r['consolidation']['delta']:>+11,.2f}")
        except er.EarningsError as e:
            print(f"  {pid:<21} REJECTED ({str(e)[:70]}...)")


def mutual():
    m = bh.load_json(ROOT / "data" / "ch08" / "mutual.json")
    sv, mo = m["savings"], m["mortgages"]
    b = BOOK.curve("CRV-XTS-20270129", "SCN-BASE")
    run = dt.date(2027, 1, 29)
    for sid in ("SCN-PAR-UP-200", "SCN-SHORT-UP-100", "SCN-TWIST-STEEP"):
        s = BOOK.curve("CRV-XTS-20270129", sid)
        dsav = -(bh.deposit_interest(float(sv["balance"]), bh.deposit_rates(float(sv["rate"]), float(sv["beta"]), sv["lag_months"], 0.0, b, s, run))
                 - bh.deposit_interest(float(sv["balance"]), bh.deposit_rates(float(sv["rate"]), float(sv["beta"]), sv["lag_months"], 0.0, b, b, run)))
        mb = bh.mortgage_slice(float(mo["balance"]), float(mo["rate"]), mo["remaining_months"], dt.date(2027, 2, 28), run, b, 0.0, "0.0150", BOOK.cal)
        ms = bh.mortgage_slice(float(mo["balance"]), float(mo["rate"]), mo["remaining_months"], dt.date(2027, 2, 28), run, s, 0.0, "0.0150", BOOK.cal)
        print(f"  mutual {sid:<16}: savings {dsav:>+12,.2f}  mortgage replacement {ms['total'] - mb['total']:>+11,.2f}  total {dsav + ms['total'] - mb['total']:>+12,.2f}")


def plain():
    """The earliest plain implementation: one loan, one deposit, one shock, by hand-shaped arithmetic."""
    loan, dep, shock = 600000.0, 1430000.0, 0.02
    m = loan * shock * 274 / 365 - dep * 0.2 * shock * 275 / 365
    print(f"m = 600,000 x 2% x 274/365 - 1,430,000 x 0.2 x 2% x 275/365 = {m:,.2f}")
    print("one floating loan that reprices on 29 Apr and one deposit that reprices after its lag; no curve, no floor, no transfer price")


def key_answers():
    r = res()
    print(f"G1 PAIR-PAR-UP-200 group {r['consolidation']['delta']:+,.2f}; RETAIL {sum(x['delta'] for x in r['rows'] if x['unit'] == 'RETAIL'):+,.2f}; "
          f"COMMERCIAL {sum(x['delta'] for x in r['rows'] if x['unit'] == 'COMMERCIAL'):+,.2f}; TREASURY {sum(x['delta'] for x in r['rows'] if x['unit'] == 'TREASURY'):+,.2f}")
    d = res("PAIR-PAR-DN-200")
    print(f"G2 PAIR-PAR-DN-200 group {d['consolidation']['delta']:+,.2f}; asymmetry up + down = {r['consolidation']['delta'] + d['consolidation']['delta']:+,.2f}")
    hg = next(x for x in r["rows"] if x["line_id"] == "HG-0001:HEDGE:FLT")
    print(f"G3 HG-0001 floating first change {hg['first_change']}; delta {hg['delta']:+,.2f}")
    for b in (0.4, 0.6):
        print(f"R1 PAIR-TWIST-STEEP beta {b}: {res('PAIR-TWIST-STEEP', beta=b)['consolidation']['delta']:+,.2f}")
    a28 = er.run_pair(BOOK, "PAIR-PAR-UP-200", as_of="2027-01-28", curve_id="CRV-XTS-20270128")
    dp3 = [x for x in a28["rows"] if x["position_id"] == "DP-0003" and not x["transfer_id"]]
    print("I1 28 Jan DP-0003 lines: " + "; ".join(f"{x['line_id']} delta {x['delta']:+,.2f}" for x in dp3))
    v = res(book=er.Book(D9, "ftp_variant_act360.json"), perimeter=["RETAIL", "COMMERCIAL"])
    print(f"I2 ACT/360 treasury, solo perimeter RETAIL,COMMERCIAL: base {v['consolidation']['base']:,.2f} delta {v['consolidation']['delta']:+,.2f} (broken {len(v['consolidation']['broken'])})")
    s = res("PAIR-SHORT-UP-100", beta=0.7)
    print(f"RA reassessment PAIR-SHORT-UP-100 beta 0.7: {s['consolidation']['delta']:+,.2f}")


def positions_step():
    """The P step of the chain, line by line: Thursday's tape against Friday's, both on Thursday's curve and parameters."""
    a = er.run_pair(BOOK, "PAIR-PAR-UP-200", as_of="2027-01-28", curve_id="CRV-XTS-20270128")
    b = er.run_pair(BOOK, "PAIR-PAR-UP-200", curve_id="CRV-XTS-20270128")
    da = {x["line_id"]: x["delta"] for x in a["rows"] if not x["transfer_id"]}
    db = {x["line_id"]: x["delta"] for x in b["rows"] if not x["transfer_id"]}
    print(f"{'line':<22} {'28 Jan tape':>12} {'29 Jan tape':>12} {'change':>11}")
    for k in sorted(set(da) | set(db)):
        x0, x1 = da.get(k, 0.0), db.get(k, 0.0)
        if abs(x1 - x0) >= 0.005:
            print(f"{k:<22} {x0:>+12,.2f} {x1:>+12,.2f} {x1 - x0:>+11,.2f}")
    print(f"{'group':<22} {a['consolidation']['delta']:>+12,.2f} {b['consolidation']['delta']:>+12,.2f} {b['consolidation']['delta'] - a['consolidation']['delta']:>+11,.2f}")
    print("DP-0003 matured on Friday 29 January; the swap's and LN-0005's quarters from 29 January were fixed that morning")


PROBES = {"one-loan": one_loan, "identical": identical, "same-path": same_path, "which-lines": which_lines, "spread-fixing-ftp": spread_fixing_ftp,
          "transfer": transfer, "cancel": cancel, "timing": timing, "buckets": buckets, "shock-units": shock_units, "formal": formal,
          "residual": residual, "positions-step": positions_step, "pairs": pairs, "mutual": mutual, "plain": plain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
