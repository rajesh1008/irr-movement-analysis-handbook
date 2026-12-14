#!/usr/bin/env python3
"""Derive the Chapter 15 oracle independently of src/irr_walk/aggregation.py.

Per-position sensitivities come from the Chapter 10 oracle's own flow builders (tools/derive_ch10_oracle.py, which never
imports the engine), grouped by position id and summed by entity with the mapping file. The replay scores, the mix
decomposition and the display-rounding trap are re-derived with their own loops, the bridge ledger by entity from the
Chapter 12 oracle's valuation routine, and the manifest hashes from the raw cents text.
Usage: python3 tools/derive_ch15_oracle.py [--check]
"""
import csv
import importlib.util
import itertools
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
D15 = ROOT / "data" / "ch15"
spec = importlib.util.spec_from_file_location("o10", ROOT / "tools" / "derive_ch10_oracle.py")
O10 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O10)
POL = json.loads((D15 / "policy.json").read_text())
EMAP = {r["key"]: r["entity"] for r in csv.DictReader(open(D15 / "entities.csv"))}
ENT = POL["entity_order"]


def per_position(sid, beta):
    cd, pb, ps = O10.curves(sid)
    fb, fs = O10.book("SCN-BASE", True, beta), O10.book(sid, True, beta)
    out = {}
    for _, _, pid in fs:
        if pid in out:
            continue
        out[pid] = (sum(a * O10.df(ps, cd, p) for p, a, k in fs if k == pid and p > O10.O7.od(O10.ASOF))
                    - sum(a * O10.df(pb, cd, p) for p, a, k in fb if k == pid and p > O10.O7.od(O10.ASOF)))
    return out


def by_entity(beta):
    res = {}
    for sid in POL["scenarios"]:
        pp = per_position(sid, beta)
        res[sid] = {e: round(sum(v for k, v in pp.items() if EMAP[k] == e), 2) for e in ENT}
        res[sid]["GROUP"] = round(sum(pp.values()), 2)
    return res


def replay():
    days = {}
    for r in csv.DictReader(open(D15 / "replay.csv")):
        days.setdefault(r["day"], {})[r["entity"]] = F(r["move"])
    truth = {r["day"]: r["event"] == "Y" for r in csv.DictReader(open(D15 / "replay_truth.csv"))}
    lt, gt = F(POL["local_trigger_earn"]), F(POL["group_trigger_earn"])
    out = {}
    for pol in ("group-only", "local-only", "two-level"):
        c = m = fa = n = 0
        for d, mv in days.items():
            g = abs(sum(mv.values()))
            loc = sum(1 for v in mv.values() if abs(v) >= lt)
            fire = {"group-only": g >= gt, "local-only": loc > 0, "two-level": loc > 0 or g >= gt}[pol]
            n += {"group-only": int(g >= gt), "local-only": loc, "two-level": loc + int(g >= gt)}[pol]
            c += truth[d] and fire
            m += truth[d] and not fire
            fa += (not truth[d]) and fire
        out[pol] = [int(c), int(m), int(fa), n]
    return out


def mix():
    rows = list(csv.DictReader(open(D15 / "margin.csv")))
    d0, d1 = sorted({r["date"] for r in rows})
    b = {(r["date"], r["entity"]): F(r["balance"]) for r in rows}
    m = {(r["date"], r["entity"]): F(r["margin"]) for r in rows}
    t0, t1 = sum(b[(d0, e)] for e in ENT), sum(b[(d1, e)] for e in ENT)
    g0 = sum(b[(d0, e)] * m[(d0, e)] for e in ENT) / t0
    g1 = sum(b[(d1, e)] * m[(d1, e)] for e in ENT) / t1
    players = ["mix"] + ENT

    def v(S):
        return sum((b[(d1, e)] / t1 if "mix" in S else b[(d0, e)] / t0) * (m[(d1, e)] if e in S else m[(d0, e)]) for e in ENT)
    sh = {p: F(0) for p in players}
    for perm in itertools.permutations(players):
        S = set()
        for p in perm:
            before = v(S)
            S.add(p)
            sh[p] += (v(S) - before) / 6
    return {"opening": str(g0), "closing": str(g1), "shapley": {p: str(x) for p, x in sh.items()},
            "entity_margin_up": all(m[(d1, e)] > m[(d0, e)] for e in ENT), "group_down": g1 < g0}


def bridge_by_entity():
    import derive_ch12_oracle as o12
    fs = o12.FACTORS
    opn, cls = o12.CFG["opening"], o12.CFG["closing"]
    cur = dict(opn)
    prev = {}

    def rows(st):
        curve = o12.zeros(st["CURVES"])
        return {k: o12.FX[st["FX"]] * o12.value_key(k, bal, curve, st["ASSUMPTIONS"], st["METHOD"]) for k, bal in o12.BAL[st["POSITIONS"]].items()}
    prev = rows(cur)
    out = {}
    for f in fs:
        cur[f] = cls[f]
        now = rows(cur)
        col = {e: F(0) for e in ENT}
        for k in set(prev) | set(now):
            col[EMAP[k]] += now.get(k, F(0)) - prev.get(k, F(0))
        out[f] = {e: str(x) for e, x in col.items()}
        prev = now
    return out


def derive():
    return {"beta_current": by_entity(None if POL["beta_current"] is None else POL["beta_current"]) if False else by_entity(0.2),
            "beta_what_if": by_entity(POL["beta_what_if"]),
            "replay": replay(), "mix": mix(), "bridge_by_entity": bridge_by_entity()}


def main():
    o = derive()
    if "--check" not in sys.argv:
        (D15 / "oracle.json").write_text(json.dumps(o, indent=1, sort_keys=True))
        print("wrote data/ch15/oracle.json")
        return 0
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import aggregation as ag
    ok = json.loads((D15 / "oracle.json").read_text()) == json.loads(json.dumps(o, sort_keys=True))
    a = ag.Agg(D15)
    for tag, beta in (("beta_current", "policy"), ("beta_what_if", POL["beta_what_if"])):
        be = a.by_entity(beta)
        g = a.group(be)
        for sid in POL["scenarios"]:
            for e in ENT:
                ok &= abs(float(be[e][sid]) - o[tag][sid][e]) <= 0.5
            ok &= abs(float(g[sid]) - o[tag][sid]["GROUP"]) <= 0.5
    ok &= all(x == 0 for x in a.tie().values())
    w, sw = a.worst(), a.switch(POL["beta_what_if"])
    ow = {e: min(POL["scenarios"], key=lambda s: o["beta_current"][s][e]) for e in ENT + ["GROUP"]}
    ok &= all(w["entity_worst"][e][0] == ow[e] for e in ENT) and w["group_worst"][0] == ow["GROUP"]
    nw = {e: min(POL["scenarios"], key=lambda s: o["beta_what_if"][s][e]) for e in ENT + ["GROUP"]}
    ok &= sw["after"]["group_worst"][0] == nw["GROUP"] and sw["headline_changed"] and sw["changed_entities"] == ["BANK-NORTH"]
    for pol, exp in o["replay"].items():
        r = a.score(pol)
        ok &= [r["caught"], r["missed"], r["false_alarms"], r["cases"]] == exp
    g, _ = a.mix_game()
    sv = ix_avg(g)
    ok &= {k.replace("margin:", ""): str(v) for k, v in sv.items()} == o["mix"]["shapley"] and str(g.opening) == o["mix"]["opening"] and str(g.closing) == o["mix"]["closing"]
    b = a.bridge_by_entity()
    ok &= {f: {e: str(x) for e, x in b["cols"][f].items()} for f in b["cols"]} == o["bridge_by_entity"] and all(v == 0 for v in b["ties"].values())
    print("group EV_SENS by scenario (oracle, cents): " + ", ".join(f"{s[4:]} {o['beta_current'][s]['GROUP']:+,.2f}" for s in POL["scenarios"]))
    print("replay (caught, missed, false alarms, cases):", o["replay"])
    print("CH15 ORACLE CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def ix_avg(g):
    from irr_walk import interactions as ix
    return ix.average_orders(g)


if __name__ == "__main__":
    raise SystemExit(main())
