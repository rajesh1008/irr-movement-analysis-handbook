#!/usr/bin/env python3
"""Chapter 11 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch11_lineage.py {anatomy,key-shapes,four-joins,inner-loss,duplicate-key,sunday,refinance,split,merge,
       entrants,left-join-trap,break-successor,feed-b,migration,fan-out,tolerance,chain,key-answers}
Reads data/ch11 and the Chapter 6 portfolio. Synthetic.
"""
import csv
import re
import sys
from decimal import Decimal as D
from pathlib import Path

from irr_walk import lineage as ln

ROOT = Path(__file__).resolve().parents[1]
D11 = ROOT / "data" / "ch11"
BK = ln.Book(D11)
D0, D1 = BK.policy["main_pair"]


def f(x, w=13):
    return f"{float(x):>{w},.2f}"


def A(rows, key=lambda r: r["balance"]):
    return sum(key(r) for r in rows if r["side"] == "asset")


def anatomy():
    for d in (D0, D1):
        rows = ln.snapshot(BK, d)
        a = sum(r["balance"] for r in rows if r["side"] == "asset")
        l = sum(r["balance"] for r in rows if r["side"] == "liability")
        h = sum(r["balance"] for r in rows if r["side"] == "hedge")
        by = {}
        for r in rows:
            by[r["source"]] = by.get(r["source"], 0) + 1
        print(f"{d}: {len(rows)} rows; asset {f(a)} liability {f(l)} hedge notional {f(h)}; sources {dict(sorted(by.items()))}")
    prior = {r["key"] for r in ln.snapshot(BK, D0)}
    cur = {r["key"] for r in ln.snapshot(BK, D1)}
    print(f"keys on both dates {len(prior & cur)}; prior only {len(prior - cur)}; current only {len(cur - prior)}")


def key_shapes():
    for d in (D0, D1, "2027-02-01"):
        rows = ln.snapshot(BK, d)
        fam = {}
        for r in rows:
            shape = re.sub(r"\d", "9", r["key"])
            fam[shape] = fam.get(shape, 0) + 1
        print(f"{d}: key shapes {dict(sorted(fam.items()))}")
    print("a key that changes shape between dates is a signal for the mapping step, not for the join")


def four_joins():
    p, c = ln.snapshot(BK, D0), ln.snapshot(BK, D1)
    for how in ("inner", "left", "right", "full"):
        js = ln.join(p, c, how)
        both = sum(1 for j in js if j["prior"] and j["current"])
        op = sum(j["prior"]["balance"] for j in js if j["prior"] and j["prior"]["side"] == "asset")
        cl = sum(j["current"]["balance"] for j in js if j["current"] and j["current"]["side"] == "asset")
        print(f"{how:<5} rows {len(js):>2} matched {both:>2} asset balance prior {f(op)} current {f(cl)}")
    print(f"asset snapshots: prior {f(A(p))} current {f(A(c))}")


def inner_loss():
    res = ln.classify(BK, D0, D1)
    cls = {}
    for x in res["lines"]:
        cls.setdefault(x["class"], []).append(x)
    for k in ("CONTINUING", "SUCCEEDED", "SPLIT", "MERGED", "INCEPTION", "RUNOFF", "REMOVED"):
        xs = [x for x in cls.get(k, []) if x["side"] == "asset"]
        print(f"{k:<11} {len(xs):>2} lines prior {f(sum(x['prior'] for x in xs))} current {f(sum(x['current'] for x in xs))} in an inner join: {'yes' if k == 'CONTINUING' else 'no'}")
    iv = ln.inner_join_view(res)
    gross_in = sum(x["current"] for x in res["lines"] if x["class"] == "INCEPTION" and x["side"] == "asset")
    gross_out = sum(x["prior"] for x in res["lines"] if x["class"] in ("RUNOFF", "REMOVED") and x["side"] == "asset")
    print(f"asset side: inner-join movement {f(iv['movement'])}; inception {f(gross_in)}; runoff and removals {f(gross_out)}; the inner join reports a change of {f(iv['movement'])} where the population changed by {f(iv['closing'] - iv['opening'])}")


def duplicate_key():
    p, c = ln.snapshot(BK, D0), ln.snapshot(BK, D1)
    dup = dict(next(r for r in c if r["key"] == "LN-0002"))
    dirty = c + [dup]
    rows = {r["key"]: r for r in p}
    n = 0
    tot = D(0)
    for r in dirty:
        if r["key"] in rows and r["side"] == "asset":
            n += 1
            tot += r["balance"]
    clean = sum(r["balance"] for r in c if r["key"] in rows and r["side"] == "asset")
    print(f"full join without a check, current snapshot with LN-0002 delivered twice: {len(dirty)} current rows, {n} matched asset rows, matched balance {f(tot)} against {f(clean)} clean")
    try:
        ln.join(p, dirty, "full")
    except ln.LineageError as e:
        print(f"with the uniqueness check: REJECTED: {e}")


def sunday():
    pos = next(p for p in BK.pf["positions"] if p["position_id"] == "DP-0003")
    cal = BK.pf["calendar"]
    m = ln.cf._date(pos["maturity"])
    for bdc in ("unadjusted", "following", "modified_following"):
        adj = m if bdc == "unadjusted" else ln.cf.adjust(cal, m, bdc)
        print(f"DP-0003 contractual maturity {m} {m.strftime('%A')}; {bdc:<19} -> {adj} {adj.strftime('%A')}; matured by 2027-01-29: {adj <= ln._d(D1)}")


def refinance():
    res = ln.classify(BK, D0, D1)
    x = next(x for x in res["lines"] if x["key"] == "LN-0101")
    r = next(r for r in res["successors"] if r["old_key"] == "LN-0101")
    print(f"{x['key']} prior {f(x['prior'])} -> {r['new_key']} current {f(x['current'])}: movement {f(x['current'] - x['prior'])}; reason: {r['reason']}")
    old = D("250000.00")
    print(f"as two unrelated lines the same facility reads as runoff {f(old)} plus inception {f(x['current'])}: gross activity {f(old + x['current'])} against a true movement of {f(x['current'] - old)}")


def split():
    res = ln.classify(BK, D0, D1)
    x = next(x for x in res["lines"] if x["key"] == "LN-0102")
    cur = {r["key"]: r for r in res["current"]}
    print(f"{x['key']} prior {f(x['prior'])} -> " + " + ".join(f"{k} {f(cur[k]['balance'])}" for k in x["children"]) + f" = {f(sum(cur[k]['balance'] for k in x['children']))}")
    rows = [r for r in ln.snapshot(BK, D1) if r["key"].startswith("LN-0202")]
    for r in rows:
        print(f"  {r['key']} rate {next(e for e in BK.extras if e['key'] == r['key'])['rate']} maturity {r['maturity']}")


def merge():
    res = ln.classify(BK, D0, D1)
    cur = {r["key"]: r for r in res["current"]}
    ms = [x for x in res["lines"] if x["class"] == "MERGED"]
    tot = sum(x["prior"] for x in ms)
    print(f"parents {', '.join(x['key'] for x in ms)} prior {f(tot)}; child LN-0203 current {f(cur['LN-0203']['balance'])}")
    for x in ms:
        print(f"  {x['key']} share of child {f(x['current'])} ({float(x['prior'] / tot) * 100:.1f} per cent), movement {f(x['current'] - x['prior'])}")
    kids = [r for r in BK.extras if r["key"] == "LN-0203"]
    print(f"child rate {kids[0]['rate']}; parents' rates " + ", ".join(f"{e['key']} {e['rate']}" for e in BK.extras if e["key"] in ("LN-0103", "LN-0104")))


def entrants():
    res = ln.classify(BK, D0, D1)
    for x in res["lines"]:
        if x["class"] == "INCEPTION":
            r = next(e for e in BK.extras if e["key"] == x["key"])
            print(f"{x['key']:<9} {x['side']:<9} {f(x['current'])} rate {r['rate']} borrower {r['borrower'] or '-'} note: {r['note']}")
    print(f"entrants {sum(1 for x in res['lines'] if x['class'] == 'INCEPTION')}; none has a prior-day key")


def left_join_trap():
    p, c = ln.snapshot(BK, D0), ln.snapshot(BK, D1)
    left = ln.join(p, c, "left")
    full = ln.join(p, c, "full")
    cl_left = sum(j["current"]["balance"] for j in left if j["current"] and j["current"]["side"] == "asset")
    cl_full = sum(j["current"]["balance"] for j in full if j["current"] and j["current"]["side"] == "asset")
    print(f"asset balance seen on the current date by a left join {f(cl_left)}; by a full join {f(cl_full)}; entrants dropped {f(cl_full - cl_left)}")
    right = ln.join(p, c, "right")
    op_right = sum(j["prior"]["balance"] for j in right if j["prior"] and j["prior"]["side"] == "asset")
    print(f"asset balance seen on the prior date by a right join {f(op_right)}; leavers dropped {f(A(p) - op_right)}")


def break_successor():
    book = ln.Book(D11)
    book.successors = [r for r in book.successors if r["old_key"] != "LN-0102"]
    res = ln.classify(book, D0, D1)
    rec = ln.reconcile(res)
    un = [x for x in res["lines"] if x["class"] == "UNEXPLAINED"]
    inc = [x for x in res["lines"] if x["class"] == "INCEPTION"]
    print(f"successor row for LN-0102 removed: unexplained {[x['key'] for x in un]}, inceptions {[x['key'] for x in inc]}")
    print(f"asset residual {f(rec['asset']['residual'])} ok={rec['asset']['ok']}; unexplained exits {f(rec['asset']['parts']['unexplained exits'])}; the 400,000 appears twice, once as a hole and once as a new facility")


def feed_b():
    for label, feed in (("source A (system closes)", None), ("source B (warehouse extract)", {r['position_id']: D(r['balance']) for r in ln._csv(ROOT / 'data/ch06/closing_balances_feed_b.csv')})):
        b = ln.Book(D11)
        b.feed = feed
        rows = [r for r in ln.snapshot(b, D1) if r["source"] in ("CH06", "FEED-B")]
        res = ln.classify(b, D0, D1)
        rec = ln.reconcile(res)
        print(f"{label:<30} chapter-6 rows {len(rows)}; liability closing {f(rec['liability']['closing'])}; residual {f(rec['liability']['residual'], 6)}; DP-0003 {next(x['class'] for x in res['lines'] if x['key'] == 'DP-0003')}")
    print("each source reconciles to zero against itself; the populations differ by one liability of 800,000 that source B has rolled to the next business day")


def migration():
    km = ln.load_keymap(D11 / "key_map.csv")
    old = ln.snapshot(BK, "2027-01-29")
    new = ln.snapshot(BK, "2027-02-01")
    print(f"2027-01-29: {len(old)} keys, shape LN-nnnn/DP-nnnn/HG-nnnn/NT-nnnn; 2027-02-01: {len(new)} keys, shape PK-nnnn")
    print(f"key map {km['rows']} rows, {len(km['forward'])} old keys, {len(km['reverse'])} new keys, log {km['log'] or 'none'}")
    print(f"raw key overlap between the dates: {len({r['key'] for r in old} & {r['key'] for r in new})} of {len(old)}")
    res = ln.classify(BK, "2027-01-29", "2027-02-01", km)
    cnt = {}
    for x in res["lines"]:
        cnt[x["class"]] = cnt.get(x["class"], 0) + 1
    print(f"with the map: {dict(sorted(cnt.items()))}")


def fan_out():
    rows = ln._csv(D11 / "key_map_duplicate.csv")
    clean = ln._csv(D11 / "key_map.csv")
    new = ln.snapshot(BK, "2027-02-01")
    for label, m in (("clean map", clean), ("dirty map", rows)):
        n, tot = ln.fan_out_join(None, new, m)
        print(f"{label:<10} {len(m)} rows: {n} joined rows, balance {tot:>14,.2f} against snapshot {float(sum(r['balance'] for r in new)):>14,.2f}")
    seen = {}
    for r in rows:
        seen.setdefault(r["old_key"], []).append(r["new_key"])
    for k, v in seen.items():
        if len(v) > 1:
            print(f"  {k} appears {len(v)} times: {v}")
    rev = {}
    for r in rows:
        rev.setdefault(r["new_key"], []).append(r["old_key"])
    for k, v in rev.items():
        if len(v) > 1:
            print(f"  {k} is claimed by {v}")


def tolerance():
    res = ln.classify(BK, D0, D1)
    rec = ln.reconcile(res)
    for side, r in rec.items():
        print(f"{side:<9} residual {f(r['residual'], 8)} tolerance {BK.tol} ok={r['ok']}")
    book = ln.Book(D11)
    book.extras = [dict(e, balance=("250001.00" if e["key"] == "LN-0201" else e["balance"])) for e in book.extras]
    res2 = ln.classify(book, D0, D1)
    rec2 = ln.reconcile(res2)
    print(f"LN-0201 delivered at 250,001.00 instead of 260,000.00 changes the succession movement to {f(rec2['asset']['parts']['succession movement'])} and the residual stays {f(rec2['asset']['residual'], 6)}: a reconciliation proves completeness, not accuracy")


def chain():
    res = ln.classify(BK, D0, D1)
    ch9 = {"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001", "LN-0005"}
    for x in res["lines"]:
        if x["key"] in ch9 or x["key"] in ("NT-0006", "DP-0003"):
            print(f"{x['key']:<8} {x['class']:<11} prior {f(x['prior'])} current {f(x['current'])}")
    print("the Chapter 9 chain compares the same seven positions on 28 and 29 January; the lineage pair adds the commercial population around them")


def key_answers():
    print("A1 main pair classes:")
    inner_loss()
    print("A2 Sunday maturity:")
    sunday()
    print("A3 migration:")
    migration()
    print("A4 fan-out:")
    fan_out()


PROBES = {"anatomy": anatomy, "key-shapes": key_shapes, "four-joins": four_joins, "inner-loss": inner_loss, "duplicate-key": duplicate_key,
          "sunday": sunday, "refinance": refinance, "split": split, "merge": merge, "entrants": entrants, "left-join-trap": left_join_trap,
          "break-successor": break_successor, "feed-b": feed_b, "migration": migration, "fan-out": fan_out, "tolerance": tolerance,
          "chain": chain, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print("usage: ch11_lineage.py {" + ",".join(PROBES) + "}")
        sys.exit(2)
    PROBES[sys.argv[1]]()
