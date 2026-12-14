#!/usr/bin/env python3
"""Chapter 25 probes: desk adoption (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch25_adoption.py PROBE
Probes: cases unit-economics reopened-denominator surge-curve crossover capacity-wall
        four-routes rollout-gates fallback oracle key-answers
Reads data/ch25. Synthetic throughout.
"""
import importlib.util
import json
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

from irr_walk import adoption as ad
from irr_walk import baselines as bl

ROOT = Path(__file__).resolve().parents[1]
D25 = ROOT / "data" / "ch25"
DS = ad.DeskStudy(D25)
fmt = bl.fmt


def cases():
    regimes = Counter(r["regime"] for r in DS.cases if r["route"] == "manual")
    print(f"held-out daily snapshot pair study: {len(DS.pair_ids)} identical pairs across {len(DS.routes)} routes ({len(DS.cases)} rows)")
    for reg, cnt in sorted(regimes.items()):
        print(f"  regime {reg:<16} {cnt:>2} pairs ({fmt(F(cnt, len(DS.pair_ids)) * 100, 1)}%)")
    print("reopened and correctly resolved counts by route:")
    ue = DS.unit_economics()
    for rt in DS.routes:
        m = ue[rt]
        print(
            f"  {rt:<12} initial_closed={m['initial_closed']:>2} reopened={m['reopened_count']:>2} "
            f"({fmt(m['reopened_rate'] * 100, 1):>4}%) correctly_resolved={m['correctly_resolved']:>2}/{m['total_pairs']}"
        )


def unit_economics():
    ue = DS.unit_economics()
    print("exact minutes and fully loaded cost (XTS) per correctly resolved snapshot pair (honest reopened-inclusive):")
    for rt in DS.routes:
        m = ue[rt]
        print(
            f"  {rt:<12} human={fmt(m['human_min_per_resolved'], 2):>6} min/pair "
            f"elapsed={fmt(m['elapsed_min_per_resolved'], 2):>6} min/pair "
            f"cost={fmt(m['cost_xts_per_resolved'], 2):>6} XTS/pair (exact {m['cost_xts_per_resolved']})"
        )
        print(
            f"               unatt={fmt(m['unattended_per_resolved'], 2)} touch={fmt(m['touch_per_resolved'], 2)} "
            f"exc={fmt(m['exception_per_resolved'], 2)} rework={fmt(m['rework_per_resolved'], 2)} "
            f"esc={fmt(m['escalation_per_resolved'], 2)} follow={fmt(m['followup_per_resolved'], 2)} "
            f"queue={fmt(m['queue_per_resolved'], 2)}"
        )


def reopened_denominator():
    rc = DS.reopened_denominator_comparison()
    print("acceptance challenge: effect of excluding reopened investigations or double-counting them in the denominator:")
    for rt in DS.routes:
        r = rc[rt]
        print(
            f"  {rt:<12} reopened={r['reopened_count']:>2} "
            f"honest(/{r['honest_denominator']})={fmt(r['honest_cost_xts_per_resolved'], 2):>6} XTS "
            f"naive(/{r['naive_denominator']})={fmt(r['naive_cost_xts_per_resolved'], 2):>6} XTS "
            f"flattery=+{fmt(r['flattery_cost_xts_per_pair'], 2):>5} XTS ({fmt(r['flattery_cost_pct'] * 100, 1):>4}%) "
            f"dbl(/{r['double_counted_denominator']})={fmt(r['double_counted_cost_xts_per_resolved'], 2):>6} XTS"
        )
    naive_best = min(DS.routes, key=lambda r: rc[r]["naive_cost_xts_per_resolved"])
    dbl_best = min(DS.routes, key=lambda r: rc[r]["double_counted_cost_xts_per_resolved"])
    honest_best = min(DS.routes, key=lambda r: rc[r]["honest_cost_xts_per_resolved"])
    print(f"ranking flip: naive winner={naive_best}; double-counted winner={dbl_best}; HONEST winner={honest_best}")


def surge_curve():
    sw = DS.surge_sweep()
    print(
        f"surge sweep across uncertain-case fraction u = 0.05..0.60 "
        f"(V={sw['daily_volume']} pairs/day, capacity={fmt(sw['capacity_min_per_day'], 0)} min/day):"
    )
    for pt in sw["points"]:
        u_s = f"{fmt(pt['u'] * 100, 0):>2}%"
        m_r = pt["routes"]["manual"]
        r_r = pt["routes"]["rules_only"]
        s_r = pt["routes"]["statistical"]
        a_r = pt["routes"]["assisted"]
        print(
            f"  u={u_s}  manual={fmt(m_r['human_min_per_pair'], 1):>4}m ({fmt(m_r['cost_xts_per_pair'], 2):>6})  "
            f"rules={fmt(r_r['human_min_per_pair'], 1):>4}m ({fmt(r_r['cost_xts_per_pair'], 2):>6})  "
            f"stat={fmt(s_r['human_min_per_pair'], 1):>4}m ({fmt(s_r['cost_xts_per_pair'], 2):>6})  "
            f"assisted={fmt(a_r['human_min_per_pair'], 1):>4}m ({fmt(a_r['cost_xts_per_pair'], 2):>6})"
        )


def crossover():
    sw = DS.surge_sweep()
    print("exact analytical crossovers (assisted vs rules_only, assisted vs statistical, statistical vs rules_only):")
    for key, cx in sw["crossovers"].items():
        print(
            f"  {key:<27} u*_cost={str(cx['u_cost_crossover']):<6} ({fmt(cx['u_cost_crossover'] * 100, 2):>5}%) "
            f"at {fmt(cx['cost_tie_xts_per_pair'], 2):>6} XTS/pair; "
            f"u*_time={str(cx['u_time_crossover']):<6} ({fmt(cx['u_time_crossover'] * 100, 2):>5}%) "
            f"at {fmt(cx['time_tie_min_per_pair'], 2):>5} min/pair ({fmt(cx['time_tie_daily_min'], 0)} min/day)"
        )


def capacity_wall():
    sw = DS.surge_sweep()
    print(
        f"reviewer capacity walls (base={sw['base_reviewers']} reviewers x {fmt(sw['reviewer_shift_min'], 0)} min "
        f"= {fmt(sw['capacity_min_per_day'], 0)} min/day = {fmt(sw['capacity_min_per_pair'], 1)} min/pair at V={sw['daily_volume']}):"
    )
    for rt in DS.routes:
        ct = sw["capacity_thresholds"][rt]
        u_w = ct["effective_u_wall"]
        print(
            f"  {rt:<12} M(u) = {fmt(ct['human_clear_min'], 0)} + {fmt(ct['human_slope_min'], 0)}*u min/pair -> "
            f"u_cap = {str(u_w):<5} ({fmt(u_w * 100, 2):>5}%) over_at_u0={ct['over_capacity_at_u_zero']}"
        )
    print("daily overload & queue delay at u = 0.45 (45% uncertain stress day):")
    pt45 = next(p for p in sw["points"] if p["u"] == F("0.45"))
    for rt in DS.routes:
        r = pt45["routes"][rt]
        print(
            f"  {rt:<12} demand={fmt(r['daily_human_min'], 0):>4} min/day util={fmt(r['utilization'] * 100, 1):>5}% "
            f"needs_extra={str(r['needs_extra_reviewer']):<5} reviewers={r['reviewers_required']} "
            f"backlog={fmt(r['backlog_min'], 0):>3}m avg_q_delay={fmt(r['avg_queue_delay_min'], 1):>5}m"
        )


def four_routes():
    ue = DS.unit_economics()
    sw = DS.surge_sweep()
    print("four-route side-by-side summary (held-out honest study + quiet u=0.15 vs stress u=0.45):")
    pt15 = next(p for p in sw["points"] if p["u"] == F("0.15"))
    pt45 = next(p for p in sw["points"] if p["u"] == F("0.45"))
    for rt in DS.routes:
        m = ue[rt]
        q = pt15["routes"][rt]
        s = pt45["routes"][rt]
        print(
            f"  {rt:<12} study={fmt(m['cost_xts_per_resolved'], 2):>6} XTS ({fmt(m['human_min_per_resolved'], 2):>5}m, "
            f"{m['correctly_resolved']}/40) | quiet(15%)={fmt(q['cost_xts_per_pair'], 2):>6} XTS ({fmt(q['daily_human_min'], 0):>3}m) | "
            f"stress(45%)={fmt(s['cost_xts_per_pair'], 2):>6} XTS ({fmt(s['daily_human_min'], 0):>4}m, extra={s['needs_extra_reviewer']})"
        )


def rollout_gates():
    gates = DS.evaluate_all_rollout_scenarios()
    print("shadow-mode, release, rollback, and decommission decision-gate outcomes:")
    for name, res in gates.items():
        print(f"  {name:<27} {res['gate']:<18} -> {res['decision']:<24} passed={str(res['passed']):<5}")
        if res["failed_checks"]:
            print(f"    failed: {'; '.join(res['failed_checks'])}")


def fallback():
    sw = DS.surge_sweep()
    cx = sw["crossovers"]["assisted_vs_rules_only"]
    print("operational fallback policy: when automated triage increases desk work and must fall back to rules_only:")
    print(f"  cost fallback threshold:     u > {cx['u_cost_crossover']} ({fmt(cx['u_cost_crossover'] * 100, 2)}%)")
    print(f"  time/work fallback threshold: u > {cx['u_time_crossover']} ({fmt(cx['u_time_crossover'] * 100, 2)}%)")
    print(f"  capacity wall (assisted):    u > {sw['capacity_thresholds']['assisted']['effective_u_wall']} (40.00%)")
    print("  fallback regime by u:")
    for pt in sw["points"]:
        if pt["fallback_to_rules_only_advised"]:
            a_m = pt["routes"]["assisted"]
            r_m = pt["routes"]["rules_only"]
            saved_min = a_m["daily_human_min"] - r_m["daily_human_min"]
            saved_xts = a_m["daily_cost_xts"] - r_m["daily_cost_xts"]
            print(
                f"    u={fmt(pt['u'] * 100, 0):>2}%: SWITCH TO rules_only -> saves {fmt(saved_min, 0):>3} min/day "
                f"and {fmt(saved_xts, 2):>6} XTS/day (assisted extra={a_m['needs_extra_reviewer']}, rules extra={r_m['needs_extra_reviewer']})"
            )
    decom = DS.evaluate_all_rollout_scenarios()["decommission_rules_blocked"]
    print(f"  decommission guard on rules_only: {decom['decision']} ({decom['failed_checks'][0]})")


def oracle():
    spec = importlib.util.spec_from_file_location("o25", ROOT / "tools" / "derive_ch25_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fresh = mod.derive()
    stored = json.loads((D25 / "oracle.json").read_text(encoding="utf-8"))
    print(f"fresh independent oracle matches stored data/ch25/oracle.json: {fresh == stored}")
    print(f"u*_cost = {fresh['surge_capacity']['assisted_vs_rules_only_u_cost_crossover']} (tie {fresh['surge_capacity']['assisted_vs_rules_only_cost_tie_xts']} XTS)")
    print(f"u*_time = {fresh['surge_capacity']['assisted_vs_rules_only_u_time_crossover']} (tie {fresh['surge_capacity']['assisted_vs_rules_only_time_tie_min']} min)")


def key_answers():
    ue = DS.unit_economics()
    rc = DS.reopened_denominator_comparison()
    sw = DS.surge_sweep()
    cx = sw["crossovers"]["assisted_vs_rules_only"]
    print("KEY ANSWERS (Chapter 25: Desk adoption)")
    print(
        f"  Q1 held-out honest cost/resolved pair: rules_only={fmt(ue['rules_only']['cost_xts_per_resolved'], 2)} XTS, "
        f"statistical={fmt(ue['statistical']['cost_xts_per_resolved'], 2)} XTS, "
        f"assisted={fmt(ue['assisted']['cost_xts_per_resolved'], 2)} XTS, "
        f"manual={fmt(ue['manual']['cost_xts_per_resolved'], 2)} XTS"
    )
    print(
        f"  Q2 reopened-denominator flattery (assisted): naive={fmt(rc['assisted']['naive_cost_xts_per_resolved'], 2)} vs "
        f"honest={fmt(rc['assisted']['honest_cost_xts_per_resolved'], 2)} XTS (+{fmt(rc['assisted']['flattery_cost_xts_per_pair'], 2)} XTS / "
        f"{fmt(rc['assisted']['flattery_cost_pct'] * 100, 1)}% understatement); double-counted={fmt(rc['assisted']['double_counted_cost_xts_per_resolved'], 2)} XTS"
    )
    print(
        f"  Q3 exact cost crossover (assisted vs rules_only): u* = {cx['u_cost_crossover']} (25.00%) at {fmt(cx['cost_tie_xts_per_pair'], 2)} XTS/pair"
    )
    print(
        f"  Q4 exact time crossover (assisted vs rules_only): u* = {cx['u_time_crossover']} (35.00%) at {fmt(cx['time_tie_min_per_pair'], 2)} min/pair (660 min/day)"
    )
    print(
        f"  Q5 reviewer capacity walls (720 min/day, V=30): manual=0%, assisted=40.00% (2/5), statistical=42.86% (3/7), rules_only=45.00% (9/20)"
    )
    print(
        f"  Q6 rollback & decommission discipline: rollback triggers above u=35% or reopen>15%; decommission of rules_only blocked (FALLBACK-RETENTION-REQUIRED)"
    )


PROBES = {
    "cases": cases,
    "unit-economics": unit_economics,
    "reopened-denominator": reopened_denominator,
    "surge-curve": surge_curve,
    "crossover": crossover,
    "capacity-wall": capacity_wall,
    "four-routes": four_routes,
    "rollout-gates": rollout_gates,
    "fallback": fallback,
    "oracle": oracle,
    "key-answers": key_answers,
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
