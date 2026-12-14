#!/usr/bin/env python3
"""Chapter 27 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch27_currency_bridge.py PROBE
Probes: simple reciprocal pure-translation entity-transfer central-hedge three-views buckets-vs-reval acceptance oracle key-answers
Reads data/ch27.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from irr_walk import currency_bridge as cb_mod

ROOT = Path(__file__).resolve().parents[1]
D27 = ROOT / "data" / "ch27"
CB = cb_mod.CurrencyBridge(D27)
fmt = cb_mod.fmt


def simple():
    c = CB.canonical()
    print("Canonical currency bridge: V_rep = V_loc * FX (100 -> 120, FX 1.00 -> 1.10)")
    print(f"  V_rep: {fmt(c['v_rep_0'])} -> {fmt(c['v_rep_1'])} (total {fmt(c['total'], 2, True)})")
    print(
        f"  Exact standalone + interaction: local {fmt(c['local_standalone'], 2, True)}, "
        f"translation {fmt(c['translation_standalone'], 2, True)}, "
        f"interaction {fmt(c['interaction'], 2, True)}"
    )
    print(
        f"  Forward (local-first): local {fmt(c['forward_local_first']['local'], 2, True)}, "
        f"translation {fmt(c['forward_local_first']['translation'], 2, True)}"
    )
    print(
        f"  Reverse (FX-first):    local {fmt(c['reverse_fx_first']['local'], 2, True)}, "
        f"translation {fmt(c['reverse_fx_first']['translation'], 2, True)}"
    )
    print(
        f"  Shapley (symmetric):   local {fmt(c['shapley']['local'], 2, True)}, "
        f"translation {fmt(c['shapley']['translation'], 2, True)}"
    )


def reciprocal():
    r = CB.reciprocal()
    print("Reciprocal quote bridge: V_rep = V_loc / q (q = 1/FX: 1 -> 10/11)")
    print(f"  Direct % move in FX: {fmt(r['pct_fx_move'] * 100, 4, True)}% ({r['pct_fx_move']})")
    print(f"  Reciprocal % move in q: {fmt(r['pct_q_move'] * 100, 4, True)}% ({r['pct_q_move']})")
    print(f"  Asymmetry gap (pct_FX + pct_q): {r['nonlinearity_asymmetry_gap']} (proves 1/q is nonlinear)")
    print(
        f"  Naive linear translation -V0*(dq/q0): {fmt(r['naive_linear_translation'], 4, True)} "
        f"({r['naive_linear_translation']})"
    )
    print(f"  Exact translation V0*(1/q1 - 1/q0):   {fmt(r['translation_standalone'], 4, True)} ({r['translation_standalone']})")
    print(f"  Convexity error (exact - naive):      {fmt(r['convexity_error'], 4, True)} ({r['convexity_error']})")
    print(
        f"  Exact reconciliation to direct (+20, +10, +2): local={fmt(r['local_standalone'], 2, True)}, "
        f"trans={fmt(r['translation_standalone'], 2, True)}, inter={fmt(r['interaction'], 2, True)}, "
        f"reconciles={r['reconciles_to_direct']}"
    )


def pure_translation():
    p = CB.pure_fx()
    print("Pure translation (unchanged local risk: V_loc 100 -> 100, FX 1.00 -> 1.10)")
    print(f"  V_rep: {fmt(p['v_rep_0'])} -> {fmt(p['v_rep_1'])} (total {fmt(p['total'], 2, True)})")
    print(
        f"  local={fmt(p['local_standalone'], 2, True)}, translation={fmt(p['translation_standalone'], 2, True)}, "
        f"interaction={fmt(p['interaction'], 2, True)}"
    )
    print(
        f"  Forward={p['forward_local_first']} == Reverse={p['reverse_fx_first']} == Shapley={p['shapley']} "
        f"(order_invariant={p['order_invariant']})"
    )


def entity_transfer():
    et = CB.entity_transfer_summary()
    print("Cross-border entity transfer (XFER-001: -50 XTR loan moved BANK-OVERSEAS -> BANK-HOME)")
    for tag, row in (("OUT (BANK-OVERSEAS)", et["out_book"]), ("IN  (BANK-HOME)    ", et["in_book"])):
        print(
            f"  {tag}: local {fmt(row['v_loc_0'])} -> {fmt(row['v_loc_1'])} XTR | "
            f"reported {fmt(row['v_rep_0'])} -> {fmt(row['v_rep_1'])} XTS "
            f"(total {fmt(row['total'], 2, True)} = loc {fmt(row['local_standalone'], 2, True)} + "
            f"trans {fmt(row['translation_standalone'], 2, True)} + inter {fmt(row['interaction'], 2, True)})"
        )
    gn = et["group_net"]
    print(
        f"  GROUP NET: total {fmt(gn['total'], 2, True)} XTS = loc {fmt(gn['local_standalone'], 2, True)} + "
        f"trans {fmt(gn['translation_standalone'], 2, True)} + inter {fmt(gn['interaction'], 2, True)}"
    )
    print(f"  Identical to holding the -50 XTR loan stationary (zero transfer artifact at group): {et['group_invariant_to_transfer']}")


def central_hedge():
    ch = CB.central_hedge_summary()
    print("Centrally booked hedge (HDG-CENTRAL-XTR in BANK-HOME offsetting OVS-CORP in BANK-OVERSEAS)")
    u, h, comb = ch["underlying"], ch["hedge"], ch["combined"]
    print(
        f"  Underlying {u['book_id']} ({u['entity']}): {fmt(u['v_loc_0'])} -> {fmt(u['v_loc_1'])} XTR "
        f"(d_loc {fmt(u['d_loc'], 2, True)} XTR, const-FX {fmt(u['local_standalone'], 2, True)} XTS)"
    )
    print(
        f"  Central hedge {h['book_id']} ({h['entity']}): {fmt(h['v_loc_0'])} -> {fmt(h['v_loc_1'])} XTR "
        f"(d_loc {fmt(h['d_loc'], 2, True)} XTR, const-FX {fmt(h['local_standalone'], 2, True)} XTS)"
    )
    print(
        f"  Group combined: net d_loc {fmt(ch['net_d_loc'], 2, True)} XTR, "
        f"const-FX {fmt(comb['local_standalone'], 2, True)} XTS, "
        f"translation {fmt(comb['translation_standalone'], 2, True)} XTS, "
        f"interaction {fmt(comb['interaction'], 2, True)} XTS (offset={ch['local_risk_fully_offset']})"
    )


def three_views():
    gv = CB.group_views()
    print("Three-view reconciliation (Local, Constant-FX, Translated) for BANK-HOME + BANK-OVERSEAS")
    print("  1) Local view (native currency):")
    for ccy, agg in gv["local_view"].items():
        print(f"     {ccy}: {fmt(agg['v_loc_0'])} -> {fmt(agg['v_loc_1'])} (move {fmt(agg['d_loc'], 2, True)} {ccy})")
    cfx = gv["constant_fx_view"]
    print(
        f"  2) Constant-FX view (XTS @ opening FX_0): "
        f"{fmt(cfx['v_rep_0_at_fx0'])} -> {fmt(cfx['v_rep_1_at_fx0'])} (move {fmt(cfx['constant_fx_move'], 2, True)} XTS)"
    )
    tv = gv["translated_view"]
    print(
        f"  3) Translated view (XTS @ spot FX):       "
        f"{fmt(tv['v_rep_0'])} -> {fmt(tv['v_rep_1'])} (move {fmt(tv['total'], 2, True)} XTS)"
    )
    print(
        f"     Bridge: constant-FX {fmt(tv['local_standalone'], 2, True)} + "
        f"translation {fmt(tv['translation_standalone'], 2, True)} + "
        f"interaction {fmt(tv['interaction'], 2, True)} = {fmt(tv['total'], 2, True)} XTS"
    )
    print("  Entity totals (reported XTS):")
    for ent, agg in gv["entities"].items():
        print(
            f"     {ent:<14} {fmt(agg['v_rep_0']):>8} -> {fmt(agg['v_rep_1']):>8} "
            f"(tot {fmt(agg['total'], 2, True):>7} = loc {fmt(agg['local_standalone'], 2, True):>7} + "
            f"trans {fmt(agg['translation_standalone'], 2, True):>7} + inter {fmt(agg['interaction'], 2, True):>6})"
        )
    print(f"  Reconciliation checks: {gv['reconciliation_checks']}")


def buckets_vs_reval():
    bk = CB.buckets_vs_revaluation()
    print("RBI-style repricing-bucket gap approximation vs exact discounted full revaluation (+200 bp from 5.00%)")
    print(f"  {'Bucket':<8} {'RSA':>6} {'RSL':>6} {'Gap':>7} {'MidY':>6} {'ActY':>5} {'Bucket dEVE':>12} {'Reval(act)':>12} {'Diff':>10} {'Timing':>10} {'Conv/PV':>10}")
    for r in bk["buckets"]:
        print(
            f"  {r['label']:<8} {fmt(r['rsa'], 0):>6} {fmt(r['rsl'], 0):>6} {fmt(r['gap'], 0, True):>7} "
            f"{fmt(r['midpoint_years'], 3):>6} {fmt(r['actual_years'], 2):>5} "
            f"{fmt(r['deve_bucket'], 4, True):>12} {fmt(r['deve_reval_actual'], 4, True):>12} "
            f"{fmt(r['diff_total'], 4, True):>10} {fmt(r['diff_timing_skew'], 4, True):>10} "
            f"{fmt(r['diff_convexity_and_pv'], 4, True):>10}"
        )
    print(
        f"  {'TOTAL':<8} {fmt(bk['total_rsa'], 0):>6} {fmt(bk['total_rsl'], 0):>6} {fmt(bk['total_gap'], 0, True):>7} "
        f"{'':>12} {fmt(bk['total_deve_bucket'], 4, True):>12} {fmt(bk['total_deve_reval_actual'], 4, True):>12} "
        f"{fmt(bk['total_diff'], 4, True):>10} {fmt(bk['total_diff_timing_skew'], 4, True):>10} "
        f"{fmt(bk['total_diff_convexity_and_pv'], 4, True):>10}"
    )


def acceptance():
    p = CB.pure_fx()
    r = CB.reciprocal()
    gv = CB.group_views()
    print("Acceptance challenge: isolate pure FX translation when local risk is unchanged")
    print(
        f"  1. Pure FX (100 -> 100, FX 1.00 -> 1.10): local={fmt(p['local_standalone'], 2, True)}, "
        f"translation={fmt(p['translation_standalone'], 2, True)}, interaction={fmt(p['interaction'], 2, True)}, "
        f"order_invariant={p['order_invariant']}"
    )
    print(f"  2. Reciprocal quote reconciles identically (+20, +10, +2): {r['reconciles_to_direct']}")
    print(f"  3. Group 3-view reconciliation all pass: {all(gv['reconciliation_checks'].values())}")
    print(f"  4. Engine verify clean: {CB.verify() == []}")


def oracle():
    spec = importlib.util.spec_from_file_location("ch27_oracle", ROOT / "tools" / "derive_ch27_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = ["derive_ch27_oracle.py", "--check"]
    rc = mod.main()
    if rc != 0:
        raise SystemExit(rc)


def key_answers():
    c = CB.canonical()
    r = CB.reciprocal()
    p = CB.pure_fx()
    gv = CB.group_views()
    bk = CB.buckets_vs_revaluation()
    print("Chapter 27 key answers:")
    print(f"  K1. Canonical (100->120, 1.00->1.10): total={fmt(c['total'], 2, True)} (loc +20, trans +10, inter +2; fwd +20/+12; rev +22/+10; Shapley +21/+11)")
    print(f"  K2. Reciprocal q=1/FX (1->10/11): naive linear={r['naive_linear_translation']} ({fmt(r['naive_linear_translation'], 4, True)}), exact=+10, convexity error={r['convexity_error']} ({fmt(r['convexity_error'], 4, True)})")
    print(f"  K3. Pure translation acceptance (100->100, 1.00->1.10): local=0.00, translation=+10.00, interaction=0.00")
    print(
        f"  K4. Group 3-view tie-out: local XTS={fmt(gv['local_view']['XTS']['d_loc'], 2, True)}, "
        f"local XTR={fmt(gv['local_view']['XTR']['d_loc'], 2, True)}, "
        f"constant-FX={fmt(gv['constant_fx_view']['constant_fx_move'], 2, True)} XTS, "
        f"translated={fmt(gv['translated_view']['total'], 2, True)} XTS "
        f"(loc {fmt(gv['translated_view']['local_standalone'], 2, True)} + trans {fmt(gv['translated_view']['translation_standalone'], 2, True)})"
    )
    print(
        f"  K5. Repricing buckets vs full reval (+200 bp): bucket={fmt(bk['total_deve_bucket'], 4, True)}, "
        f"reval={fmt(bk['total_deve_reval_actual'], 4, True)}, diff={fmt(bk['total_diff'], 4, True)} "
        f"(timing {fmt(bk['total_diff_timing_skew'], 4, True)}, conv/PV {fmt(bk['total_diff_convexity_and_pv'], 4, True)})"
    )


PROBES = {
    "simple": simple,
    "reciprocal": reciprocal,
    "pure-translation": pure_translation,
    "entity-transfer": entity_transfer,
    "central-hedge": central_hedge,
    "three-views": three_views,
    "buckets-vs-reval": buckets_vs_reval,
    "acceptance": acceptance,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
