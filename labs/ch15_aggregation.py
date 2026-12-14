#!/usr/bin/env python3
"""Chapter 15 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch15_aggregation.py PROBE
Probes: flat entities matrix worst nonadditive switch heat drill offsets bridge rounding mix transfer manifests motionless
        hidden replay scoring boundary suppress capacity key-answers
Reads data/ch15, data/ch10 and data/ch12. Synthetic.
"""
import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

from irr_walk import aggregation as ag
from irr_walk import bridge as br
from irr_walk import interactions as ix
from irr_walk import routing as rt

ROOT = Path(__file__).resolve().parents[1]
D15 = ROOT / "data" / "ch15"
A = ag.Agg(D15)
M = ag.money
S = ag.sg


def flat():
    s = A.route_day("D02")
    gb = s["group_bridge"]
    print("Day D02, EARN_SENS_12M in XTS_mn (synthetic replay):")
    for e, v in gb["lines"].items():
        print(f"  {e:<12}{v:>6}")
    print(f"  group delta {gb['signed_delta']}; group alert {gb['alert_status']}; local cases {len(s['local_investigations'])}")
    for c in s["local_investigations"]:
        print(f"    {c['case_id']}  delta {c['signed_delta']}  trigger {c['trigger']}  bridge {c['group_bridge_ref']}  status {c['status']}")


def entities():
    counts = {}
    for k, e in A.emap.items():
        counts.setdefault(e, []).append(k)
    for e, ks in counts.items():
        print(f"  {e}: {len(ks)} positions: {', '.join(ks[:8])}{' ...' if len(ks) > 8 else ''}")
    ch10 = [x for x in A.vbook.params().keys()] if False else None
    keys10 = sorted({x["position_id"] for x in __import__("irr_walk.value", fromlist=["x"]).sensitivity(A.vbook, "SCN-PAR-UP-200", behavioural=True)["rows"]})
    print("  Chapter 10 positions:", ", ".join(keys10), "| all mapped:", all(k in A.emap for k in keys10))
    t = A.tie()
    print("  group by entity minus sum of positions, per scenario:", {s[4:]: str(x) for s, x in t.items()})


def matrix():
    be = A.by_entity()
    g = A.group(be)
    print("entity".ljust(14) + "".join(s[4:].rjust(18) for s in A.scen))
    for e in A.entities + ["GROUP"]:
        v = g if e == "GROUP" else be[e]
        print(e.ljust(14) + "".join(S(v[s], 18) for s in A.scen))
    print("positions per cell are cents; each cell is an exact sum")


def worst():
    w = A.worst()
    for e, (s, v) in w["entity_worst"].items():
        print(f"  {e:<12} worst scenario {s:<18}{S(v, 14)}")
    print(f"  GROUP        worst scenario {w['group_worst'][0]:<18}{S(w['group_worst'][1], 14)}")
    print(f"  sum of the separate worsts {S(w['sum_of_worsts'], 14)}")
    print(f"  group worst minus sum of worsts {S(w['benefit'], 14)}  (a positive number means the entities offset each other)")


def nonadditive():
    be = A.by_entity()
    g = A.group(be)
    print("scenario".ljust(20) + "north".rjust(14) + "south".rjust(14) + "group".rjust(14) + "gross".rjust(14) + "net/gross".rjust(11))
    for s in A.scen:
        n, so = be["BANK-NORTH"][s], be["BANK-SOUTH"][s]
        gross = abs(n) + abs(so)
        print(s.ljust(20) + S(n, 14) + S(so, 14) + S(g[s], 14) + M(gross).rjust(14) + f"{float(abs(g[s]) / gross):11.2f}")
    print("the worst of the sums is the minimum of the group row; the sum of the worsts takes each entity's own minimum")
    sums = {}
    for pair in ((0, 0), (1, 0), (0, 1)):
        pass
    w = A.worst()
    print(f"  group row minimum {S(min(g.values()), 14)} against sum of row minima {S(w['sum_of_worsts'], 14)}")
    print("  the sum of the worsts is not a figure for any single scenario: ", all(w["sum_of_worsts"] != g[s] for s in A.scen))


def switch():
    r = A.switch(A.pol["beta_what_if"])
    for tag in ("before", "after"):
        w = r[tag]
        print(f"{tag}: headline (group worst) {w['group_worst'][0]} {S(w['group_worst'][1], 12)}")
        for e in A.entities:
            print(f"    {e:<12} " + "  ".join(f"{s[4:]} {S(w['by_entity'][e][s], 11)}" for s in A.scen))
    print("entities with a changed figure:", r["changed_entities"], "| headline scenario changed:", r["headline_changed"])
    south_same = r["before"]["by_entity"]["BANK-SOUTH"] == r["after"]["by_entity"]["BANK-SOUTH"]
    print("BANK-SOUTH row identical in both runs:", south_same)
    print("positions that changed:", end=" ")
    m0, m1 = A.matrix(), A.matrix(A.pol["beta_what_if"])
    ch = sorted({k for s in A.scen for k in m0[s] if m0[s][k] != m1[s][k]})
    print(ch)


def heat():
    print(A.heat())
    print("unit of shading:", A.pol["heat_unit"], "; symbols from worst to best:", " ".join(A.pol["heat_symbols"]))
    print()
    print("after the what-if beta of 0.10:")
    print(A.heat(A.pol["beta_what_if"]))


def drill():
    for sc in ("SCN-PAR-DN-200",):
        d = A.drill(sc)
        tot = F(0)
        print(sc)
        for e, rows in d.items():
            sub = sum((v for _, v in rows), F(0))
            tot += sub
            print(f"  {e}  subtotal {S(sub, 14)}")
            for k, v in rows:
                print(f"      {k:<9}{S(v, 14)}")
        print(f"  group {S(tot, 14)}")
        flat_rows = sorted(((k, v) for rows in d.values() for k, v in rows), key=lambda kv: -abs(kv[1]))
        print("  largest two positions by absolute size:", flat_rows[0][0], S(flat_rows[0][1], 0), "and", flat_rows[1][0], S(flat_rows[1][1], 0))


def offsets():
    for s in A.scen:
        o = A.offsets(s)
        print(f"{s:<18} group {S(o['group'], 12)} gross {M(o['gross']):>10} group alert {str(o['group_alert']):<5} local cases {o['local_cases']} pairs {[(p[0], p[2]) for p in o['pairs']]}")
    o = A.offsets("SCN-PAR-DN-200")
    p = o["pairs"][0]
    print(f"hidden in the consolidated result: {p[0]} {S(p[1], 12)} against {p[2]} {S(p[3], 12)}; net {S(p[4], 12)} is below the group trigger {o['group_trigger']}")
    d = A.drill("SCN-PAR-DN-200")
    for e in (p[0], p[2]):
        top = d[e][0]
        print(f"  largest position in {e}: {top[0]} {S(top[1], 14)}")


def bridge():
    b = A.bridge_by_entity()
    print("entity".ljust(10), "factor".ljust(14) + "".join(e.rjust(16) for e in A.entities) + "            step  difference")
    for f in b["order"]:
        print(" " * 11 + f.ljust(14) + "".join(S(b["cols"][f][e], 16) for e in A.entities) + S(b["steps"][f], 16) + f"  {b['ties'][f]}")
    print(f"opening {M(b['opening'])}; closing {M(b['closing'])}; steps add to {M(sum(b['steps'].values(), F(0)))}")
    tot = {e: sum((b["cols"][f][e] for f in b["order"]), F(0)) for e in A.entities}
    print("entity movements:", {e: M(x) for e, x in tot.items()}, "sum", M(sum(tot.values(), F(0))))


def lineage():
    out = A.positions_by_class_entity()
    print("positions step by lineage class and entity (Chapter 12 valuation, other four factors frozen)")
    print("  class".ljust(16) + "".join(e.rjust(16) for e in A.entities) + "           group")
    tot = {e: F(0) for e in A.entities}
    for c, row in out.items():
        print("  " + c.ljust(14) + "".join(S(row[e], 16) for e in A.entities) + S(sum(row.values(), F(0)), 16))
        for e in A.entities:
            tot[e] += row[e]
    print("  " + "positions step".ljust(14) + "".join(S(tot[e], 16) for e in A.entities) + S(sum(tot.values(), F(0)), 16))
    succ = [(k, e) for k, e in A.emap.items() if k in ("LN-0101", "LN-0102", "LN-0201", "LN-0202A", "LN-0202B")]
    print("  mapped entities of the succession keys:", succ)


def rounding():
    for sc in ("SCN-PAR-DN-200", "SCN-PAR-UP-200"):
        for places in (0, 1):
            r = A.rounding(sc, places=places)
            print(f"{sc} thousands to {places} place(s): " + ", ".join(f"{e} {ix.fmt(x, places)}" for e, x in r["shown"].items()) +
                  f"; sum of shown {ix.fmt(r['sum_of_shown'], places)}; group shown {ix.fmt(r['group_shown'], places)}; difference {ix.fmt(r['difference'], places)}")
    mat = A.matrix()
    ex = json.loads((ROOT / "data" / "ch10" / "oracle.json").read_text())["behavioural"]
    print("per-position rounding to cents before summing against the engine total (float) rounded once:")
    r = __import__("irr_walk.value", fromlist=["x"]).sensitivity(A.vbook, "SCN-PAR-DN-200", behavioural=True)
    cents_sum = sum(mat["SCN-PAR-DN-200"].values(), F(0))
    print(f"  sum of rounded positions {M(cents_sum)}; engine total rounded once {r['ev_sens']:,.2f}; stored Chapter 10 oracle {ex['SCN-PAR-DN-200']['ev_sens']:,.2f}")
    m = A.matrix()["SCN-PAR-UP-200"]
    r = __import__("irr_walk.value", fromlist=["x"]).sensitivity(A.vbook, "SCN-PAR-UP-200", behavioural=True)
    print(f"  SCN-PAR-UP-200: sum of rounded positions {M(sum(m.values(), F(0)))} against engine total {r['ev_sens']:,.2f}")


def mix():
    g, (d0, d1, m, tb0, tb1) = A.mix_game()
    print("balance and margin by entity:")
    for d in (d0, d1):
        print("  " + d + "  " + "  ".join(f"{e} balance {m[d][e][0]} margin {ix.fmt(m[d][e][1], 3)}" for e in A.entities))
    print(f"group margin: {ix.fmt(g.opening, 5)} -> {ix.fmt(g.closing, 5)}  (change {ix.sfmt(g.total, 5)})")
    print("every entity margin rose:", all(m[d1][e][1] > m[d0][e][1] for e in A.entities), "| group margin fell:", g.closing < g.opening)
    sh = ix.average_orders(g)
    oat = ix.oat(g)
    for f in g.factors:
        print(f"  {f:<20} one-at-a-time {ix.sfmt(oat[f], 5, 11)}  order average {ix.sfmt(sh[f], 5, 11)}")
    print(f"  sum of order averages {ix.sfmt(sum(sh.values(), F(0)), 5)}")
    print(f"  weights: {', '.join(f'{e} {ix.fmt(m[d0][e][0] / tb0, 3)} -> {ix.fmt(m[d1][e][0] / tb1, 3)}' for e in A.entities)}")


def transfer():
    key, to = "LN-0003", "BANK-SOUTH"
    emap = A.transfer(key, to)
    be0, be1 = A.by_entity(), A.by_entity(emap=emap)
    g0, g1 = A.group(be0), A.group(be1)
    print(f"transfer of {key} (revolving facility) from {A.emap[key]} to {to}")
    for s in A.scen:
        print(f"  {s:<18} north {S(be0['BANK-NORTH'][s], 12)} -> {S(be1['BANK-NORTH'][s], 12)}  south {S(be0['BANK-SOUTH'][s], 12)} -> {S(be1['BANK-SOUTH'][s], 12)}  group unchanged {g0[s] == g1[s]}")
    h0, hs0 = A.group_manifest()
    h1, hs1 = A.group_manifest(emap=emap)
    print("entity manifests changed:", {e: hs0[e][:8] + " -> " + hs1[e][:8] for e in A.entities})
    print("group manifest:", h0[:12], "->", h1[:12])
    w0, w1 = A.worst(), ag.Agg(D15).by_entity(emap=emap)
    wk, wv = min(w1["BANK-NORTH"].items(), key=lambda kv: kv[1])
    print("worst scenario of BANK-NORTH after the transfer:", wk, S(wv, 12).strip())
    sw = sum((min(w1[e].values()) for e in A.entities), F(0))
    print("sum of the entities' worst figures after the transfer:", S(sw, 12).strip())


def manifests():
    h, hs = A.group_manifest()
    for e, x in hs.items():
        print(f"  {e:<12} {x[:16]} rows {A.entity_manifest(e)[1]}")
    print(f"  group {h[:16]}")
    be = A.by_entity()
    g = A.group(be)["SCN-PAR-DN-200"]
    fig = {e: be[e]["SCN-PAR-DN-200"] for e in A.entities}
    r = A.reperform(g, "SCN-PAR-DN-200", fig)
    print("re-performance of the group DN figure from the entity figures:", r["ok"], M(r["sum"]))
    r2 = A.reperform(g, "SCN-PAR-DN-200", {"BANK-NORTH": fig["BANK-NORTH"]})
    print("with one entity missing:", r2)
    print("a changed group beta changes the manifests:", A.group_manifest(A.pol["beta_what_if"])[0][:12], "against", h[:12])
    print("only the northern entity manifest changes:", [e for e in A.entities if A.entity_manifest(e, A.pol["beta_what_if"])[0] != hs[e]])


def motionless():
    s = A.route_day("D02")
    s2 = A.route_day("D02", suppress=True)
    print("D02 without suppression:", s["group_bridge"]["alert_status"], [c["case_id"] for c in s["local_investigations"]])
    print("D02 with the group alert suppressed:", s2["group_bridge"]["alert_status"], [c["case_id"] for c in s2["local_investigations"]])
    print("local cases identical under suppression:", s["local_investigations"] == s2["local_investigations"])
    t = A.route_day("D09")
    print("D09 (north moves 25, south -2):", t["group_bridge"]["signed_delta"], t["group_bridge"]["alert_status"], [c["case_id"] for c in t["local_investigations"]])
    days, truth = A.replay()
    flat_days = [d for d, mv in days.items() if abs(sum(F(v) for v in mv.values())) < F(A.pol["group_trigger_earn"]) and any(abs(F(v)) >= F(A.pol["local_trigger_earn"]) for v in mv.values())]
    print("days with a flat group but at least one local trigger:", flat_days)
    print("of those, days with a real event:", [d for d in flat_days if truth[d][0]])


def hidden():
    packet = json.loads((ROOT / "data" / "hidden_case" / "author_case_packet.json").read_text())
    s = rt.route_movements(packet["group_id"], packet["local_moves"], packet["local_trigger"], packet["group_trigger"])
    s2 = rt.route_movements(packet["group_id"], packet["local_moves"], packet["local_trigger"], packet["group_trigger"], True)
    print("packet:", packet["case_id"], packet["local_moves"], "trigger", packet["local_trigger"])
    print("normal : group", s["group_bridge"]["signed_delta"], s["group_bridge"]["alert_status"], "cases", [(c["case_id"], str(c["signed_delta"]), c["group_bridge_ref"]) for c in s["local_investigations"]])
    print("suppressed: group", s2["group_bridge"]["alert_status"], "cases", [(c["case_id"], str(c["signed_delta"]), c["group_bridge_ref"]) for c in s2["local_investigations"]])
    one_bridge = {c["group_bridge_ref"] for c in s["local_investigations"]} == {s["group_bridge"]["bridge_id"]}
    print("two local investigations reference one group bridge:", len(s["local_investigations"]) == 2 and one_bridge)
    blind = json.loads((ROOT / "data" / "hidden_case" / "retest_1215_packet.json").read_text())
    print("blind retest packet:", blind["case_id"], blind["local_moves"], "local trigger", blind["local_trigger"], "group trigger", blind["group_trigger"])
    for flag in (False, True):
        r = rt.route_movements(blind["group_id"], blind["local_moves"], blind["local_trigger"], blind["group_trigger"], flag)
        print(f"  suppress={flag}: group {r['group_bridge']['signed_delta']} {r['group_bridge']['alert_status']}; cases {[c['entity_id'] for c in r['local_investigations']]}")


def replay():
    days, truth = A.replay()
    print("day   north  south  group  local>=10  group alert  event  cause")
    for d, mv in days.items():
        n, so = F(mv["BANK-NORTH"]), F(mv["BANK-SOUTH"])
        g = n + so
        loc = [e[5:] for e, v in mv.items() if abs(F(v)) >= 10]
        print(f"{d}  {mv['BANK-NORTH']:>5}  {mv['BANK-SOUTH']:>5}  {str(g):>5}  {','.join(loc) or '-':<9}  {str(abs(g) >= 10):<11}  {'Y' if truth[d][0] else 'N'}      {truth[d][1]}")


def scoring():
    print("policy            caught missed false-alarms cases-opened")
    for p in ("group-only", "local-only", "two-level"):
        r = A.score(p)
        print(f"{p:<16}{r['caught']:>7}{r['missed']:>7}{r['false_alarms']:>13}{r['cases']:>14}")
    days, truth = A.replay()
    print("missed by group-only:", [d for d, (fire, n, ev) in A.score("group-only")["detail"].items() if ev and not fire])
    print("missed by local-only:", [d for d, (fire, n, ev) in A.score("local-only")["detail"].items() if ev and not fire])
    print("false alarms of two-level:", [d for d, (fire, n, ev) in A.score("two-level")["detail"].items() if fire and not ev])


def boundary():
    for d in ("D10", "D08"):
        s = A.route_day(d)
        print(d, {e: str(v) for e, v in s["group_bridge"]["lines"].items()}, "group", s["group_bridge"]["alert_status"], "cases", [c["entity_id"] for c in s["local_investigations"]])
    print("trigger rule: a case opens when the absolute move is greater than or equal to the trigger; 9.5 does not open at 10, 10 does")
    for t in ("9", "9.5", "10", "10.5"):
        r = rt.route_movements("GRP", {"BANK-NORTH": "-9.5", "BANK-SOUTH": "9.5"}, t, "10")
        print(f"  trigger {t:>4}: cases {len(r['local_investigations'])}")


def suppress():
    for d in ("D02", "D06", "D10"):
        a, b = A.route_day(d), A.route_day(d, True)
        print(d, "alert", a["group_bridge"]["alert_status"], "->", b["group_bridge"]["alert_status"], "| cases", len(a["local_investigations"]), "->", len(b["local_investigations"]))
    r = A.score("group-suppressed")
    print("scoring a policy that suppresses the group alert and keeps local cases:", r["caught"], r["missed"], r["false_alarms"], r["cases"])


def capacity():
    print("analyst capacity: cases per day opened by each policy")
    for p in ("group-only", "local-only", "two-level"):
        r = A.score(p)
        per = {d: n for d, (f, n, e) in r["detail"].items()}
        print(f"  {p:<12} total {r['cases']:>2}  busiest day {max(per.values())}  days with two or more {sum(1 for v in per.values() if v >= 2)}")
    r = A.score("two-level")
    print(f"  cost per caught event if one case costs 1 unit: {r['cases'] / r['caught']:.2f} (two-level), {A.score('local-only')['cases'] / A.score('local-only')['caught']:.2f} (local-only), {A.score('group-only')['cases'] / A.score('group-only')['caught']:.2f} (group-only)")


def sweep():
    days, truth = A.replay()
    print("local-only policy over the replay at different local triggers (inclusive rule)")
    print("  trigger  caught missed false-alarms cases-opened days-with-2-or-more")
    for t in ("5", "6", "8", "9", "9.5", "10", "11", "12", "15"):
        lt = F(t)
        caught = missed = false_alarm = cases = two = 0
        for d, mv in days.items():
            n = sum(1 for v in mv.values() if abs(F(v)) >= lt)
            cases += n
            two += 1 if n >= 2 else 0
            ev = truth[d][0]
            if ev and n:
                caught += 1
            elif ev:
                missed += 1
            elif n:
                false_alarm += 1
        print(f"  {t:>7}  {caught:>6} {missed:>6} {false_alarm:>12} {cases:>12} {two:>20}")


def key_answers():
    worst()
    switch()
    scoring()


PROBES = {k: v for k, v in globals().items() if k in {"flat", "entities", "matrix", "worst", "nonadditive", "switch", "heat", "drill", "offsets",
                                                       "bridge", "lineage", "rounding", "mix", "transfer", "manifests", "motionless", "hidden", "replay",
                                                       "scoring", "boundary", "suppress", "capacity", "sweep"}}
PROBES["key-answers"] = key_answers

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        raise SystemExit(2)
    PROBES[sys.argv[1]]()
