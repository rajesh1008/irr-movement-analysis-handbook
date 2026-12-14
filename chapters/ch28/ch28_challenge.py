#!/usr/bin/env python3
"""Chapter 28 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch28_challenge.py PROBE
Probes: fixed-vs-shapley rank-flip invariance hybrid-infeasible dissent perfect-bridge conference-mapping acceptance oracle key-answers
Reads data/ch28.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from irr_walk import method_challenge as mc_mod

ROOT = Path(__file__).resolve().parents[1]
D28 = ROOT / "data" / "ch28"
MC = mc_mod.MethodChallenge(D28)
fmt = mc_mod.fmt


def fixed_vs_shapley():
    c = MC.compare_methods()
    print(f"Fixed-order {c['fixed_order']} vs Symmetric Shapley ({c['permutations_count']} orders)")
    print(f"  Opening {fmt(c['opening'])} -> Closing {fmt(c['closing'])} | Total {fmt(c['total'], 2, True)} | Endpoints tie: {c['endpoints_tie']}")
    print(f"  {'Driver':<12} {'Fixed':>12} {'Shapley':>12} {'Exact Shapley':>14} {'Diff (S-F)':>12}")
    for f in MC.factors:
        fx, sh, df = c["fixed_effects"][f], c["shapley_effects"][f], c["differences_shapley_minus_fixed"][f]
        print(f"  {f:<12} {fmt(fx, 4, True):>12} {fmt(sh, 4, True):>12} {str(sh):>14} {fmt(df, 4, True):>12}")
    print(f"  {'TOTAL':<12} {fmt(c['fixed_sum'], 4, True):>12} {fmt(c['shapley_sum'], 4, True):>12}")


def rank_flip():
    c = MC.compare_methods()
    print("Driver ranking flip on identical endpoints:")
    print(f"  House fixed order {c['fixed_order']}:")
    print(f"    Ranking by |effect|: {c['fixed_ranking']} -> #1 = {c['top_driver_fixed']} ({fmt(c['fixed_effects'][c['top_driver_fixed']], 2, True)})")
    print(f"  Symmetric Shapley:")
    print(f"    Ranking by |effect|: {c['shapley_ranking']} -> #1 = {c['top_driver_shapley']} ({fmt(c['shapley_effects'][c['top_driver_shapley']], 4, True)})")
    print(f"  Top driver flipped: {c['top_driver_flipped']} | Full ranking flipped: {c['ranking_flipped']}")
    print("  Mechanism: placing volume before curve assigns all +20.00 volume*curve interaction to curve.")


def invariance():
    inv = MC.classify_invariance()
    print("Invariance classification across all 24 driver permutations:")
    print(f"  Order-invariant drivers: {inv['order_invariant_drivers']}")
    print(f"  Order-dependent drivers: {inv['order_dependent_drivers']}")
    print(f"  {'Driver':<12} {'Class':<16} {'Standalone':>10} {'Min':>8} {'Max':>8} {'Spread':>8}  Interaction dividends")
    for f, d in inv["drivers"].items():
        divs_txt = ", ".join(f"{k}={v}" for k, v in d["nonzero_interaction_dividends"].items()) or "none (strictly additive)"
        print(
            f"  {f:<12} {d['classification']:<16} {fmt(d['standalone'], 2, True):>10} "
            f"{fmt(d['min'], 2, True):>8} {fmt(d['max'], 2, True):>8} {fmt(d['spread'], 2):>8}  {divs_txt}"
        )


def hybrid_infeasible():
    h = MC.analyze_hybrid_infeasible()
    print(f"Incompatible hybrid state ({h['case_id']}): new_curve cannot be priced on old_model")
    print(f"  Opening {fmt(h['opening'])} -> Closing {fmt(h['closing'])} (total {fmt(h['total'], 2, True)})")
    print(f"  Full Shapley feasible: {h['full_shapley_feasible']} | Infeasible states: {h['infeasible_states']}")
    print(f"  Admissible orders ({h['admissible_order_count']}/6): {h['admissible_orders']}")
    print(f"  Inadmissible orders ({h['inadmissible_order_count']}/6): {h['inadmissible_orders']}")
    print(
        "  Admissible-only average: "
        + ", ".join(f"{k}={fmt(v, 4, True)} ({v})" for k, v in h["admissible_only_average"].items())
    )
    print(
        "  Atomic-block feasible Shapley: "
        + ", ".join(f"{k}={fmt(v, 2, True)}" for k, v in h["atomic_block_shapley"].items())
    )
    print(f"  Distortion on 'position' from dropping infeasible orders: {h['position_admissible_bias']} ({fmt(h['position_admissible_bias'], 4, True)})")
    print(
        f"  Within model+curve (+44.00): identifiable model avg = {fmt(h['identifiable_model_component'], 2, True)}, "
        f"unidentified within-block residual = {fmt(h['unidentified_residual'], 2, True)}"
    )


def dissent():
    reg = mc_mod.DissentRegister.load(D28 / "dissent_register.json")
    print(f"Typed DissentRegister ({reg.register_id}): silent overwrite prohibited")
    for e in reg.entries:
        print(f"  [{e.entry_id}] ({e.status}) raised_by={e.raised_by} | subject={e.subject}")
        print(f"    House:    {e.house_position}")
        print(f"    Dissent:  {e.dissenting_interpretation}")
        print(f"    Diff:     {e.quantitative_difference}")
        print(f"    Evidence: {e.falsifiable_evidence_required}")
    try:
        reg.overwrite("DIS-2027-01", "Suppressed dissent")
    except mc_mod.DissentOverwriteError as exc:
        print(f"  Overwrite attempt properly blocked: {exc}")


def perfect_bridge():
    pb = MC.analyze_perfect_bridge()
    print(f"Thought Experiment: The Perfect Bridge (full): {pb['principle']}")
    print(f"  Opening {fmt(pb['opening'])} -> Closing {fmt(pb['closing'])} (total {fmt(pb['total_change'], 2, True)})")
    for c in pb["cases"]:
        print(
            f"  {c['case_id']}: residual={fmt(c['reported_residual'], 2)} (ties={c['ties_perfectly']}) | "
            f"causally_valid={c['causally_valid']} | hidden_distortion={fmt(c['hidden_distortion'], 4)}"
        )
        print(f"    {c['failure_mode']}")
    print(f"  Summary: zero_residual_necessary={pb['zero_residual_necessary']}, zero_residual_sufficient={pb['zero_residual_sufficient']}")


def conference_mapping():
    cf = MC.conference_defence()
    print(f"Expert Case Conference Defence ({cf['case_id']})")
    print(f"  Claim under review: {cf['claim_under_review']}")
    print(f"  Market SHA-256 identical:   {cf['market_hash_identical']} ({cf['market_hash_t0'][:16]})")
    print(f"  Position SHA-256 identical: {cf['position_hash_identical']} ({cf['position_hash_t0'][:16]})")
    print(f"  Mapping changed:            {cf['mapping_changed']} ({cf['mapping_hash_v1'][:12]} -> {cf['mapping_hash_v2'][:12]})")
    print(f"  Reported (MAP-V1 -> MAP-V2): {fmt(cf['reported_t0'])} -> {fmt(cf['reported_t1'])} (move {fmt(cf['reported_move'], 2, True)})")
    print(f"  Common mapping MAP-V1:       {fmt(cf['common_mapping_v1']['t0'])} -> {fmt(cf['common_mapping_v1']['t1'])} (economic move {fmt(cf['common_mapping_v1']['economic_move'], 2, True)})")
    print(f"  Common mapping MAP-V2:       {fmt(cf['common_mapping_v2']['t0'])} -> {fmt(cf['common_mapping_v2']['t1'])} (economic move {fmt(cf['common_mapping_v2']['economic_move'], 2, True)})")
    print(f"  Mapping shift effect:        {fmt(cf['mapping_shift_effect'], 2, True)}")
    print(f"  Verdict:                     {cf['verdict']}")
    ctrl = cf["minimum_independent_control"]
    print(f"  Minimum independent control: [{ctrl['control_id']}] {ctrl['name']}")
    for req in ctrl["requirements"]:
        print(f"    - {req}")


def acceptance():
    c = MC.compare_methods()
    inv = MC.classify_invariance()
    h = MC.analyze_hybrid_infeasible()
    cf = MC.conference_defence()
    print("Acceptance challenge: why both driver sequences tie identically yet tell different stories")
    print(f"  1. Endpoint tie: fixed sum={fmt(c['fixed_sum'], 2, True)} == Shapley sum={fmt(c['shapley_sum'], 2, True)} == total={fmt(c['total'], 2, True)}")
    print(f"  2. Story flip: fixed #1={c['top_driver_fixed']} (+60.00) vs Shapley #1={c['top_driver_shapley']} (+66.33)")
    print(f"  3. Invariant core: {inv['order_invariant_drivers']} (spread 0) vs order-dependent {inv['order_dependent_drivers']}")
    print(f"  4. Hybrid residual isolated: +{h['unidentified_residual']} unidentified inside atomic model+curve block (+44)")
    print(f"  5. Conference mapping defence verdict: {cf['verdict']} (0.00 economic move under common mapping)")


def oracle():
    spec = importlib.util.spec_from_file_location("ch28_oracle", ROOT / "tools" / "derive_ch28_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = ["derive_ch28_oracle.py", "--check"]
    rc = mod.main()
    if rc != 0:
        raise SystemExit(rc)


def key_answers():
    c = MC.compare_methods()
    inv = MC.classify_invariance()
    h = MC.analyze_hybrid_infeasible()
    pb = MC.analyze_perfect_bridge()
    cf = MC.conference_defence()
    print("Chapter 28 key answers:")
    print(f"  K1. Fixed vs Shapley tie to {fmt(c['total'], 2, True)} yet flip #1 driver: {c['top_driver_fixed']} (+60) -> {c['top_driver_shapley']} (199/3 = +66.3333)")
    print(f"  K2. Invariance: ORDER_INVARIANT={inv['order_invariant_drivers']} (carry=-12 in all 24 orders); ORDER_DEPENDENT={inv['order_dependent_drivers']}")
    print(f"  K3. Incompatible hybrid state: 3/6 admissible orders, admissible avg distorts position by {h['position_admissible_bias']} (70/3 vs 24), unidentified model+curve residual = +{h['unidentified_residual']}")
    print(f"  K4. DissentRegister: 2 recorded entries preserved verbatim; silent overwrite raises DissentOverwriteError")
    print(f"  K5. Perfect Bridge: all {len(pb['cases'])} cases tie to 0.00 residual yet 0 are causally valid (necessary=True, sufficient=False)")
    print(f"  K6. Conference Defence: identical market SHA-256 ({cf['market_hash_t0'][:12]}), 0.00 economic move under MAP-V1 & MAP-V2, -45.00 is 100% mapping shift -> {cf['verdict']}")


PROBES = {
    "fixed-vs-shapley": fixed_vs_shapley,
    "rank-flip": rank_flip,
    "invariance": invariance,
    "hybrid-infeasible": hybrid_infeasible,
    "dissent": dissent,
    "perfect-bridge": perfect_bridge,
    "conference-mapping": conference_mapping,
    "acceptance": acceptance,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
