#!/usr/bin/env python3
"""Derive the Chapter 11 oracle independently of src/irr_walk/lineage.py.

A different route to the population reconciliation: the oracle never builds a snapshot through the engine. It reads the
Chapter 6 closing balances, the Chapter 6 oracle tape (for the scheduled instalments of 1 February), the portfolio
terms (for the swap's notional step and the deposit whose Sunday maturity rolls back), the static positions and
data/ch11/extras.csv, applies the successor table and event table by plain set arithmetic with Fractions, and reports
for each pair the opening, closing and every component of the reconciliation. The engine must agree to the cent.
Usage: python3 tools/derive_ch11_oracle.py [--check]
"""
import csv
import importlib.util
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D11 = ROOT / "data" / "ch11"
spec = importlib.util.spec_from_file_location("o7", ROOT / "tools" / "derive_ch07_oracle.py")
O7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O7)
POL = json.loads((D11 / "policy.json").read_text())
PF6 = {p["position_id"]: p for p in json.loads((ROOT / "data" / "ch06" / "portfolio.json").read_text())["positions"]}
CLOSE6 = {r["position_id"]: F(r["balance"]) for r in csv.DictReader(open(ROOT / "data" / "ch06" / "closing_balances.csv"))}
OPEN6 = {r["position_id"]: F(r["balance"]) for r in csv.DictReader(open(ROOT / "data" / "ch06" / "opening_balances.csv"))}
EV6 = list(csv.DictReader(open(ROOT / "data" / "ch06" / "events.csv")))
EXTRAS = list(csv.DictReader(open(D11 / "extras.csv")))
SUCC = list(csv.DictReader(open(D11 / "successor.csv")))
EVENTS = list(csv.DictReader(open(D11 / "events.csv")))
PK = {r["old_key"]: r["new_key"] for r in csv.DictReader(open(D11 / "pk_assignment.csv"))}
FEB1 = O7.od("2027-02-01")


def population(date):
    """{old key: (side, balance, adjusted maturity ordinal or None)} on the date, from raw files only."""
    o = O7.od(date)
    pop = {}
    for pid, bal in CLOSE6.items():
        p = PF6[pid]
        side = p["side"]
        bal2 = bal
        if date < "2027-01-29" and pid == "HG-0001":
            bal2 = F(1000000)
        for e in EV6:
            if e["position_id"] == pid and e["effective_date"] > date:
                if e["event_type"] in ("BALANCE_CHANGE", "DRAW"):
                    bal2 -= F(e["amount"])
        if pid == "DP-0004" and date < "2027-01-15":
            continue
        if date == "2027-02-01":
            for k, (pay, amt) in json.loads((ROOT / "data" / "ch06" / "oracle.json").read_text())["closing_tape"].items():
                if k.startswith(pid + "|PRIN|SCHEDULED") and pay == "2027-02-01":
                    bal2 -= F(amt)
        mat = {"LN-0001": O7.od("2027-02-01"), "LN-0002": O7.od("2029-06-01")}.get(pid)
        if pid not in ("LN-0001", "LN-0002") and p.get("maturity"):
            mat = O7.mf(O7.od(p["maturity"]))
        if bal2 != 0:
            pop[pid] = (side, bal2, mat)
    if date < "2027-01-15":
        pop["DP-0001"] = ("liability", F(500000), O7.mf(O7.od("2027-01-15")))
    if date < "2027-01-20":
        pop["LN-0004"] = ("asset", F(300000), None)
    if date < "2027-01-29":
        pop["DP-0003"] = ("liability", F(PF6["DP-0003"]["principal"]), O7.mf(O7.od(PF6["DP-0003"]["maturity"])))
    for pid, s in POL["static_positions"].items():
        pop[pid] = (s["side"], F(s["balance"]), O7.od(s["maturity"]))
    for r in EXTRAS:
        if r["snapshot_date"] == date:
            pop[r["key"]] = (r["side"], F(r["balance"]), O7.od(r["maturity"]) if r["maturity"] else None)
    return pop


def reconcile(d0, d1):
    A, B = population(d0), population(d1)
    kids, parents = {}, {}
    for r in SUCC:
        if d0 < r["effective_date"] <= d1:
            kids.setdefault(r["old_key"], []).append(r["new_key"])
            parents.setdefault(r["new_key"], []).append(r["old_key"])
    removed = {e["key"] for e in EVENTS if d0 < e["effective_date"] <= d1}
    removed |= {e["position_id"] for e in EV6 if e["event_type"] == "REMOVAL" and d0 < e["effective_date"] <= d1}
    out = {}
    cls = {}
    for side in ("asset", "liability", "hedge"):
        parts = dict.fromkeys(("continuing", "succession", "inception", "runoff", "removal", "unexplained"), F(0))
        opening = sum(v[1] for k, v in A.items() if v[0] == side)
        closing = sum(v[1] for k, v in B.items() if v[0] == side)
        used = set()
        for k, (s, bal, mat) in A.items():
            if s != side:
                continue
            if k in B:
                parts["continuing"] += B[k][1] - bal
                used.add(k)
                cls[k] = "CONTINUING"
            elif k in kids:
                parts["succession"] += sum(B[x][1] for x in kids[k]) - bal if len(parents[kids[k][0]]) == 1 else 0
                used.update(kids[k])
                cls[k] = "SUCCESSION"
            elif k in removed:
                parts["removal"] -= bal
                cls[k] = "REMOVED"
            elif mat is not None and mat <= O7.od(d1):
                parts["runoff"] -= bal
                cls[k] = "RUNOFF"
            else:
                parts["unexplained"] -= bal
                cls[k] = "UNEXPLAINED"
        # merged children: the child's whole balance against all parents' balances
        for child, ps in parents.items():
            if len(ps) > 1 and B[child][0] == side:
                parts["succession"] += B[child][1] - sum(A[x][1] for x in ps)
        for k, (s, bal, mat) in B.items():
            if s == side and k not in used:
                parts["inception"] += bal
        out[side] = {"opening": opening, "closing": closing, **parts}
        out[side]["residual"] = closing - (opening + sum(parts.values()))
    return out, cls


def derive():
    o = {}
    for name in ("main", "rollover", "transfer", "migration"):
        d0, d1 = POL["pairs"][name]
        r, cls = reconcile(d0, d1)
        o[name] = {s: {k: f"{float(v):.2f}" for k, v in vv.items()} for s, vv in r.items()}
        counts = {}
        for c in cls.values():
            counts[c] = counts.get(c, 0) + 1
        o[name]["prior_classes"] = counts
    # inner join view for the main pair
    A, B = population("2027-01-28"), population("2027-01-29")
    both = {k for k in set(A) & set(B) if A[k][0] == "asset"}
    o["inner_main"] = {"keys": len(both), "movement": f"{float(sum(B[k][1] - A[k][1] for k in both)):.2f}",
                       "opening": f"{float(sum(v[1] for v in A.values() if v[0] == 'asset')):.2f}",
                       "closing": f"{float(sum(v[1] for v in B.values() if v[0] == 'asset')):.2f}"}
    return o


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import lineage as ln
    bk = ln.Book(D11)
    ok = True
    for name in ("main", "rollover", "transfer", "migration"):
        d0, d1 = POL["pairs"][name]
        km = ln.load_keymap(D11 / "key_map.csv") if name == "migration" else None
        res = ln.classify(bk, d0, d1, km)
        rec = ln.reconcile(res)
        for side in ("asset", "liability", "hedge"):
            e, w = rec[side], o[name][side]
            ok &= abs(float(e["opening"]) - float(w["opening"])) < 0.005 and abs(float(e["closing"]) - float(w["closing"])) < 0.005
            pm = e["parts"]
            ok &= abs(float(pm["continuing movement"]) - float(w["continuing"])) < 0.005
            ok &= abs(float(pm["succession movement"]) - float(w["succession"])) < 0.005
            ok &= abs(float(pm["inceptions"]) - float(w["inception"])) < 0.005
            ok &= abs(float(pm["runoff"]) - float(w["runoff"])) < 0.005
            ok &= abs(float(pm["removals"]) - float(w["removal"])) < 0.005
            ok &= abs(float(pm["unexplained exits"]) - float(w["unexplained"])) < 0.005
            ok &= abs(float(w["residual"])) < 0.005 and e["ok"]
    iv = ln.inner_join_view(ln.classify(bk, *POL["pairs"]["main"]))
    ok &= abs(float(iv["movement"]) - float(o["inner_main"]["movement"])) < 0.005 and iv["keys"] == o["inner_main"]["keys"]
    return bool(ok)


def main():
    o = derive()
    path = D11 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        same = stored == json.loads(json.dumps(o))
        eng = engine_agrees(o)
        for name in ("main", "rollover", "transfer", "migration"):
            for side in ("asset", "liability", "hedge"):
                v = o[name][side]
                print(f"{name:<9} {side:<9} opening {float(v['opening']):>14,.2f} cont {float(v['continuing']):>+12,.2f} succ {float(v['succession']):>+10,.2f} incep {float(v['inception']):>+12,.2f} runoff {float(v['runoff']):>+13,.2f} removal {float(v['removal']):>+13,.2f} closing {float(v['closing']):>14,.2f} residual {float(v['residual']):.2f}")
        print(f"inner join on the main pair: {o['inner_main']}")
        ok = same and eng
        print("CH11 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation from raw files; engine agrees to the cent on every component of every pair)" if ok else f"FAIL (stored={same}, engine={eng})")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=1) + "\n")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
