#!/usr/bin/env python3
"""Chapter 12 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch12_bridge.py {one-position,states,gate,mapping,curves,fx,assumptions,orders,derivation,
       two-factor,conference,oat-sum,rounding,acceptance,ledger,defects,chain,display,key-answers}
Reads data/ch12 (and data/ch07, data/ch11). Synthetic.
"""
import io
import sys
from contextlib import redirect_stdout
from fractions import Fraction as F
from pathlib import Path

from irr_walk import bridge as br

ROOT = Path(__file__).resolve().parents[1]
D12 = ROOT / "data" / "ch12"
BK = br.Book(D12)
M = br.money
S = br.signed


def one_position():
    key = "LN-0301"
    t = BK.terms[key]
    bal = BK.population("2027-01-29")[key]
    print(f"{key}: class {t['cls']}, coupon {float(t['coupon']):.4f}, tenor {t['years']} years, balance {M(bal)} XTS on 2027-01-29")
    for label, st in (("opening factors", BK.opening), ("closing factors", BK.closing)):
        curve = BK.zero_curve(st["CURVES"])
        cpr, accr = BK.class_params(t["cls"], st["ASSUMPTIONS"], st["METHOD"])
        print(f"-- {label}: curve {st['CURVES']}, assumptions v{st['ASSUMPTIONS']} (cpr {float(cpr):.2f}), method v{st['METHOD']} (accrual {float(accr):.6f})")
        s, pv = bal, F(0)
        for k in range(1, t["years"] + 1):
            interest = s * t["coupon"] * accr
            if k < t["years"]:
                pre = s * cpr
                cash, s = interest + pre, s - pre
            else:
                cash = interest + s
            df = 1 / (1 + curve[k]) ** k
            pv += cash * df
            print(f"   year {k}: zero {float(curve[k]) * 100:.4f}%  cash {M(cash):>12}  discount factor {float(df):.6f}  present value {M(cash * df):>12}")
        print(f"   present value in XTS {M(pv)}; engine {M(BK.value_position(key, bal, curve, st['ASSUMPTIONS'], st['METHOD']))}")


def states():
    print("Value of the asset book (XTR) in selected states; one factor at its closing version, the rest at opening:")
    v0 = BK.value(BK.opening)
    print(f"  {'state':<22}{'value':>16}{'minus opening':>16}")
    print(f"  {'all opening':<22}{M(v0):>16}{M(F(0)):>16}")
    for f in BK.factors:
        st = BK.with_factor(BK.opening, f, BK.closing[f])
        v = BK.value(st)
        print(f"  {f + ' closing':<22}{M(v):>16}{S(v - v0, 16)}")
    v1 = BK.value(BK.closing)
    print(f"  {'all closing':<22}{M(v1):>16}{S(v1 - v0, 16)}")
    print("An impossible hybrid would be a state with closing positions and an opening curve dated for a different day; the bridge allows it only as a stated intermediate.")


def gate():
    for args in ([], ["--drop-successor", "LN-0101"]):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = br.main([str(D12), "--gate"] + args)
        print("$ irr_walk bridge data/ch12 --gate " + " ".join(args) + f"   -> exit {rc}")
        print(buf.getvalue().rstrip())
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = br.main([str(D12), "--drop-successor", "LN-0101"])
    print(f"bridge on the same broken lineage -> exit {rc}: " + buf.getvalue().strip())


def mapping():
    res = BK.gate()[0]
    base = dict(BK.opening)
    v0 = BK.state_rows(base)
    v1 = BK.state_rows(BK.with_factor(base, "POSITIONS", BK.closing["POSITIONS"]))
    pop0, pop1 = BK.population(BK.opening["POSITIONS"]), BK.population(BK.closing["POSITIONS"])
    groups = {}
    for x in res["lines"]:
        if x["side"] == "asset" and x["class"] in ("SUCCEEDED", "SPLIT", "MERGED"):
            groups.setdefault(tuple(sorted(x["children"])), []).append(x["key"])
    print(f"{'parents':<20}{'children':<20}{'balance':>12}{'balance':>12}{'value':>14}{'value':>14}{'difference':>13}")
    print(f"{'':<20}{'':<20}{'before':>12}{'after':>12}{'before':>14}{'after':>14}{'':>13}")
    tot = F(0)
    for kids, parents in sorted(groups.items()):
        # a parent may split into several children: gather the whole family
        fam_p = set(parents)
        fam_k = set(kids)
        for k2, p2 in groups.items():
            if set(p2) & fam_p:
                fam_p |= set(p2)
                fam_k |= set(k2)
        key = (tuple(sorted(fam_p)), tuple(sorted(fam_k)))
        groups[kids] = key
    seen = set()
    for kids, key in sorted(groups.items(), key=lambda kv: kv[1]):
        if not isinstance(key, tuple) or key in seen:
            continue
        seen.add(key)
        p, k = key
        b0, b1 = sum(pop0[x] for x in p), sum(pop1[x] for x in k)
        a0, a1 = sum(v0[x] for x in p), sum(v1[x] for x in k)
        tot += a1 - a0
        print(f"{','.join(x[3:] for x in p):<20}{','.join(x[3:] for x in k):<20}{M(b0):>12}{M(b1):>12}{M(a0):>14}{M(a1):>14}{S(a1 - a0, 13)}")
    print(f"{'total':<62}{S(tot, 28)}")
    new_money = F(10000) / F(260000) * v1["LN-0201"]
    carried = F(250000) / F(260000) * v1["LN-0201"] - v0["LN-0101"]
    print(f"LN-0101 -> LN-0201: new money {M(F(10000))} carries value {M(new_money)}; the carried 250,000.00 changes value by {S(carried)} when the tenor lengthens from three to five years and the coupon falls from 6.20 to 5.90 per cent")


def curves():
    a, b = BK.zero_curve(BK.opening["CURVES"]), BK.zero_curve(BK.closing["CURVES"])
    print(f"{'tenor':>6}{'opening zero %':>16}{'closing zero %':>16}{'change bp':>12}")
    for k in sorted(a):
        print(f"{k:>5}Y{float(a[k]) * 100:>16.4f}{float(b[k]) * 100:>16.4f}{float(b[k] - a[k]) * 10000:>12.2f}")
    lg = BK.ledger(["CURVES", "POSITIONS", "FX", "ASSUMPTIONS", "METHOD"])
    print("Curve step with the curves moved first (the population still the opening one), by position, top five by size:")
    col = lg["cols"]["CURVES"]
    for k in sorted(col, key=lambda x: -abs(col[x]))[:5]:
        print(f"  {k:<9}{S(col[k], 14)}  tenor {BK.terms[k]['years']} years")
    print(f"  all positions {S(sum(col.values(), F(0)), 14)}")


def fx():
    v = BK.sequential()
    pre = v["steps"][1]["after"]
    r0, r1 = BK.fx[BK.opening["FX"]], BK.fx[BK.closing["FX"]]
    print(f"FX moved from {float(r0):.4f} to {float(r1):.4f} XTR per XTS ({float(r1 / r0 - 1) * 100:.4f}%).")
    print(f"Value before the FX step {M(pre)}; times (rate ratio - 1) = {M(pre * (r1 / r0 - 1))}; engine step {M(v['steps'][2]['delta'])}")
    loc0 = BK.value(BK.opening) / r0
    loc1 = BK.value(BK.closing) / r1
    print(f"Local-currency (XTS) value: opening {M(loc0)}, closing {M(loc1)}, change {S(loc1 - loc0)}")
    print(f"Reporting-currency change {S(BK.value(BK.closing) - BK.value(BK.opening))}; constant-FX view (closing at the opening rate) {S(loc1 * r0 - BK.value(BK.opening))}")


def assumptions():
    print("Assumption and method steps by class (other factors at the closing versions of earlier steps, order as the bridge):")
    lg = BK.ledger()
    for f in ("ASSUMPTIONS", "METHOD"):
        by = {}
        for k, x in lg["cols"][f].items():
            by[BK.terms[k]["cls"]] = by.get(BK.terms[k]["cls"], F(0)) + x
        print(f"  {f}:")
        for c in sorted(by):
            print(f"    {c:<10}{S(by[c], 14)}")
        print(f"    {'total':<10}{S(sum(by.values(), F(0)), 14)}")
    print("Classes with no change in cpr or accrual contribute exactly zero to these two steps, but they still move through the curve and FX steps.")


ORDERS = [["POSITIONS", "CURVES", "FX", "ASSUMPTIONS", "METHOD"], ["CURVES", "FX", "ASSUMPTIONS", "METHOD", "POSITIONS"],
          ["METHOD", "ASSUMPTIONS", "FX", "CURVES", "POSITIONS"], ["FX", "POSITIONS", "CURVES", "METHOD", "ASSUMPTIONS"]]


def orders():
    print(f"{'order':<48}" + "".join(f"{br.CODE[f]:>13}" for f in BK.factors) + f"{'residual':>10}")
    for o in ORDERS:
        r = BK.sequential(o)
        by = {s["factor"]: s["delta"] for s in r["steps"]}
        print(f"{','.join(br.CODE[f] for f in o):<48}" + "".join(f"{M(by[f]):>13}" for f in BK.factors) + f"{M(r['residual']):>10}")
    print("Columns are in factor order, not step order. Every row sums to the same closing minus opening.")


def derivation():
    r = BK.sequential()
    v = [r["opening"]] + [s["after"] for s in r["steps"]]
    print("Values along the path (XTR):")
    for i, x in enumerate(v):
        print(f"  V{i} = {M(x):>16}" + ("   opening" if i == 0 else f"   after {r['steps'][i - 1]['factor']}"))
    print("Steps d_i = V_i - V_{i-1}; the sum of d_1 .. d_5 collapses term by term:")
    acc = F(0)
    for i in range(1, 6):
        acc += v[i] - v[i - 1]
        print(f"  d{i} = {S(v[i] - v[i - 1])}   running sum {S(acc)}   V{i} - V0 = {S(v[i] - v[0])}")
    print(f"  V5 - V0 - (d1 + ... + d5) = {r['residual']}")


def two_factor():
    o = BK.opening
    c = BK.closing
    a, b = "CURVES", "ASSUMPTIONS"
    v00 = BK.value(o)
    v10 = BK.value(BK.with_factor(o, a, c[a]))
    v01 = BK.value(BK.with_factor(o, b, c[b]))
    v11 = BK.value(BK.with_factor(BK.with_factor(o, a, c[a]), b, c[b]))
    print(f"Two factors, curves (a) and assumptions (b), everything else at the opening:")
    print(f"  V00 {M(v00)}  V10 {M(v10)}  V01 {M(v01)}  V11 {M(v11)}")
    print(f"  effect of a alone {S(v10 - v00)}, effect of b alone {S(v01 - v00)}, sum of the two {S(v10 - v00 + v01 - v00)}")
    print(f"  joint move V11 - V00 = {S(v11 - v00)}; interaction (V11 - V10 - V01 + V00) = {S(v11 - v10 - v01 + v00)}")
    print(f"  order a then b gives b the share {S(v11 - v10)}; order b then a gives b the share {S(v01 - v00)}; the gap between them is the interaction")


def conference():
    r = BK.sequential()
    o = BK.one_at_a_time()
    ro = br.rounded_state_bridge(BK, 2)
    sh = BK.shapley()
    n, worst = BK.all_orders_close()
    print("Claims put to the panel, each tested on the same states:")
    print(f"  Claim 1 (one at a time is enough): residual {S(o['residual'])}")
    print(f"  Claim 2 (sequential substitution telescopes): residual {r['residual']} in {n} of {n} orders; worst {worst}")
    print(f"  Claim 3 (the intermediate values may be rounded to the cent): residual {float(ro['residual']):+.6f}")
    print(f"  Claim 4 (the order does not matter): POSITIONS {S(r['steps'][0]['delta'])} first; curves step {S(r['steps'][1]['delta'])} second, "
          f"{S(BK.sequential(ORDERS[1])['steps'][0]['delta'])} first")
    print(f"  Claim 5 (an average over orders removes the choice): CURVES {S(sh['CURVES'])}, sum {S(sum(sh.values(), F(0)))}")


def oat_sum():
    o = BK.one_at_a_time()
    print("Each factor moved alone, from the opening state:")
    for f in BK.factors:
        print(f"  {f:<14}{S(o['effects'][f])}")
    print(f"  sum of the five {S(sum(o['effects'].values(), F(0)))}; closing - opening {S(o['closing'] - o['opening'])}; leftover {S(o['residual'])}")
    dv = BK.dividends()["dividends"]
    inter = sum((d for k, d in dv.items() if len(k) > 1), F(0))
    print(f"  all interaction dividends added up {S(inter)} (equal to the leftover: {inter == o['residual']})")


def rounding():
    for pl in (2, 0):
        print(f"-- places {pl}")
        buf = io.StringIO()
        with redirect_stdout(buf):
            br.main([str(D12), "--rounded", "--places", str(pl)])
        print(buf.getvalue().rstrip())
    for pl in (2, 0):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = br.main([str(D12), "--rounded-state", str(pl)])
        print(f"-- rounded-state bridge, {pl} places: exit {rc}")
        print(buf.getvalue().rstrip().splitlines()[-1])


def acceptance():
    print("Acceptance challenge: enforce closing minus opening at unrounded grain.")
    r = BK.sequential()
    print(f"  Unrounded: residual {r['residual']} (a Fraction; zero means numerator zero)")
    print(f"  Displayed closing - opening {M(r['closing'] - r['opening'])}; displayed steps sum {M(sum((br.money_r(s['delta']) for s in r['steps']), F(0)))}")
    cells = {f: sum((br.money_r(x) for x in c.values()), F(0)) for f, c in BK.ledger()["cols"].items()}
    gaps = {f: cells[f] - br.money_r(sum(BK.ledger()['cols'][f].values(), F(0))) for f in cells}
    print("  Ledger cells rounded then added, minus rounded column totals: " + ", ".join(f"{br.CODE[f]} {M(g)}" for f, g in gaps.items()))
    print("  A test that compares displayed values with a tolerance of 0.005 passes only if the rounding gap of the largest column is below it.")
    print(f"  Largest gap {M(max(abs(g) for g in gaps.values()))}; tolerance 0.005; displayed test: {'PASS' if max(abs(g) for g in gaps.values()) <= F(5, 1000) else 'FAIL'}; raw test: {'PASS' if r['residual'] == 0 else 'FAIL'}")


def ledger():
    buf = io.StringIO()
    with redirect_stdout(buf):
        br.main([str(D12), "--csv"])
    print("$ irr_walk bridge data/ch12 --csv   (driver ledger as it would be stored)")
    print(buf.getvalue().rstrip())
    lg = BK.ledger()
    cls = {k: BK.terms[k]["cls"] for k in lg["keys"]}
    by = {}
    for k in lg["keys"]:
        by[cls[k]] = by.get(cls[k], F(0)) + sum((lg["cols"][f].get(k, F(0)) for f in lg["order"]), F(0))
    print("Row totals by product class:")
    for c in sorted(by):
        print(f"  {c:<10}{S(by[c], 14)}")
    print(f"  {'all':<10}{S(sum(by.values(), F(0)), 14)}")


def defects():
    print("Planted defects, each run through the verification checks:")
    cases = [("none", []), ("closing curve is yesterday's", ["--closing-curve", "CRV-XTS-20270128"])]
    for name, args in cases:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = br.main([str(D12), "--verify"] + args)
        fails = [l.strip() for l in buf.getvalue().splitlines() if l.strip().startswith("FAIL")]
        print(f"  {name:<32} exit {rc}; failed checks: {fails or 'none'}")
    bk = br.Book(D12)
    bk.override[("2027-01-29", "LN-0302")] = F(54000)
    res = bk.gate()[0]
    r = bk.sequential()
    print(f"  {'LN-0302 balance 54,000.00':<32} raw residual {r['residual']} (telescoping cannot see a wrong input); tie gap {tuple(M(x) for x in bk.tie(res))}")
    bk2 = br.Book(D12)
    bk2.closing["FX"] = "FXR-XTS-XTR-20270128"
    r2 = bk2.sequential()
    print(f"  {'closing FX is yesterday\'s':<32} raw residual {r2['residual']}; FX step {S(r2['steps'][2]['delta'])}; date check: {bk2.dates_consistent()}")


def chain():
    print("The Chapter 11 reconciliation of the asset side and the Chapter 12 positions step, class by class:")
    res = BK.gate()[0]
    rec = br.ln.reconcile(res)["asset"]["parts"]
    cl = BK.positions_by_class(res)
    rows = [("inceptions", rec["inceptions"], cl.get("INCEPTION")), ("runoff", rec["runoff"], cl.get("RUNOFF")), ("removals", rec["removals"], cl.get("REMOVED")),
            ("succession", rec["succession movement"], cl.get("SUCCESSION")), ("continuing", rec["continuing movement"], cl.get("CONTINUING"))]
    print(f"  {'line':<12}{'balance (XTS)':>16}{'value in the opening state (XTR)':>36}")
    for n, b, v in rows:
        print(f"  {n:<12}{float(b):>16,.2f}{M(v):>36}")
    print(f"  ratio of value change to balance change, inceptions {float(cl['INCEPTION'] / F(str(rec['inceptions']))):.4f}, removals {float(cl['REMOVED'] / F(str(rec['removals']))):.4f}")


def display():
    for o in (None, ["CURVES", "FX", "ASSUMPTIONS", "METHOD", "POSITIONS"]):
        cat, r = BK.display_categories(o)
        print(f"order {','.join(br.CODE[f] for f in r['order'])}")
        for k, v in cat.items():
            print(f"  {k:<22}{S(v, 14)}")
    dv = BK.dividends()["dividends"]
    mk = sum((d for k, d in dv.items() if set(k) & {"CURVES", "FX"} and not set(k) - {"CURVES", "FX"}), F(0))
    print(f"Market regrouped from the dividends alone (curves, FX and their interaction): {S(mk, 14)}")
    cross = sum((d for k, d in dv.items() if set(k) & {"CURVES", "FX"} and set(k) - {"CURVES", "FX"}), F(0))
    print(f"Dividends that mix a market factor with a non-market factor: {S(cross, 14)}")


def hedged_case():
    """The two-factor structure of Flaig and Junike's partially hedged example (their Example 1, equation 9), on invented numbers:
    P(X, Y) = X*Y + Y0*(X0 - X): a holding Y (XTS) translated at X (XTR per XTS), with a forward sale of the opening quantity Y0 at X0."""
    X0, X1, Y0, Y1 = F("0.8180"), F("0.8135"), F(1000000), F(1100000)
    P = lambda x, y: x * y + Y0 * (X0 - x)
    tot = P(X1, Y1) - P(X0, Y0)
    oat_x, oat_y = P(X1, Y0) - P(X0, Y0), P(X0, Y1) - P(X0, Y0)
    su_xy = (P(X1, Y0) - P(X0, Y0), P(X1, Y1) - P(X1, Y0))
    su_yx = (P(X1, Y1) - P(X0, Y1), P(X0, Y1) - P(X0, Y0))
    asu_x = (su_xy[0] + su_yx[0]) / 2
    asu_y = (su_xy[1] + su_yx[1]) / 2
    print(f"Invented inputs: rate {float(X0):.4f} -> {float(X1):.4f}, holding {M(Y0)} -> {M(Y1)} XTS, forward sale of {M(Y0)} XTS at {float(X0):.4f}")
    print(f"Total movement P(1) - P(0) = {S(tot)}")
    print(f"{'method':<28}{'rate (X)':>14}{'holding (Y)':>14}{'residual':>12}")
    for name, a, b in (("one at a time", oat_x, oat_y), ("sequential, X first", su_xy[0], su_xy[1]), ("sequential, Y first", su_yx[0], su_yx[1]),
                       ("average of the two orders", asu_x, asu_y)):
        print(f"{name:<28}{M(a):>14}{M(b):>14}{M(tot - a - b):>12}")
    print("The rate contribution is exactly zero in two of the four rows although the rate moved and the book is hedged only on the opening quantity.")


def key_answers():
    r = BK.sequential()
    o = BK.one_at_a_time()
    print(f"opening {M(r['opening'])}; closing {M(r['closing'])}; movement {S(r['closing'] - r['opening'])}")
    print("sequential: " + "; ".join(f"{s['factor']} {S(s['delta'])}" for s in r["steps"]))
    print("one at a time: " + "; ".join(f"{f} {S(v)}" for f, v in o["effects"].items()) + f"; leftover {S(o['residual'])}")
    sh = BK.shapley()
    print("average of all orders: " + "; ".join(f"{f} {S(v)}" for f, v in sh.items()))
    print(f"rounded to 0 decimals, step sum {M(sum((br.money_r(s['delta'], 0) for s in r['steps']), F(0)), 0)} against {M(br.money_r(r['closing'], 0) - br.money_r(r['opening'], 0), 0)}")


PROBES = {"one-position": one_position, "states": states, "gate": gate, "mapping": mapping, "curves": curves, "fx": fx, "assumptions": assumptions, "orders": orders,
          "derivation": derivation, "two-factor": two_factor, "conference": conference, "oat-sum": oat_sum, "rounding": rounding,
          "acceptance": acceptance, "ledger": ledger, "defects": defects, "chain": chain, "hedged-case": hedged_case, "display": display, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print("usage: ch12_bridge.py {" + ",".join(PROBES) + "}")
        raise SystemExit(2)
    PROBES[sys.argv[1]]()
