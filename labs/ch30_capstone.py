#!/usr/bin/env python3
"""Chapter 30 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch30_capstone.py PROBE
Probes: cold-intake benchmark-reprice dual-metric transfer-reconcile floor-nonlinearity quiet-group
        residual-hold vary-beta post-approval-vintage signed-pack oracle key-answers
Reads data/ch30. Synthetic throughout.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from irr_walk import baselines as bl
from irr_walk import capstone as cap

D30 = ROOT / "data" / "ch30"
ENG = cap.CapstoneEngine(D30)
PACK = ENG.build_pack()
fmt = bl.fmt


def sg(x, p=2):
    return fmt(x, p, True)


def cold_intake():
    print(f"cold daily close intake: {PACK['open_date']} -> {PACK['close_date']} (reporting currency {PACK['reporting_currency']})")
    print(f"  currencies  : {', '.join(PACK['currencies'])} (FX XTR->XTS: {ENG.fx_rates[PACK['open_date']]['XTR']} -> {ENG.fx_rates[PACK['close_date']]['XTR']})")
    print(f"  perimeters  : {', '.join(PACK['perimeters'])}")
    print(f"  curve rev   : {ENG.policy['xts_curve_close_v1']} -> {ENG.policy['xts_curve_close_v2']} (supersedes={ENG.curves[ENG.policy['xts_curve_close_v2']]['supersedes']})")
    print(f"  positions   : t0={len(ENG.positions_t0)}, t1={len(ENG.positions_t1)}; transfer={ENG.policy['transfer_position_id']}, floor={ENG.policy['floored_position_id']}")
    print(f"  vintage hash: {PACK['snapshot_vintage_hash'][:16]}")
    for m in cap.METRICS:
        print(f"  [{m}] observed close-minus-open:")
        for per in cap.ALL_PERIMETERS:
            row = PACK["ledger"]["metrics"][m][per]
            print(f"    {per:<11} open={fmt(row['opening'], 2):>11} close={fmt(row['closing'], 2):>11} move={sg(row['observed_total_move']):>10}")


def benchmark_reprice():
    bm = PACK["benchmark"]
    print(f"independent benchmark repricer ({bm['benchmark_method']})")
    print(f"  tolerance={fmt(bm['tolerance_kxts'], 2)} kXTS | max_abs_diff={fmt(bm['max_abs_diff'], 4)} | exact_zero_diff={bm['exact_zero_diff']} | within_tolerance={bm['all_within_tolerance']}")
    for c in bm["comparisons"]:
        print(
            f"  {c['metric']:<14} {c['perimeter']:<11} "
            f"open prod={fmt(c['prod_open'], 2):>11} bench={fmt(c['bench_open'], 2):>11} diff={fmt(c['diff_open'], 4, True)} | "
            f"close prod={fmt(c['prod_modelled_close'], 2):>11} bench={fmt(c['bench_modelled_close'], 2):>11} diff={fmt(c['diff_close'], 4, True)}"
        )


def dual_metric():
    print(f"dual-metric exact signed driver ledger ({PACK['open_date']} -> {PACK['close_date']})")
    for m in cap.METRICS:
        meta = ENG.policy["metrics"][m]
        print(f"  {m} (unit={meta['unit']}, horizon={meta['horizon']}, owner={meta['owner']})")
        for per in cap.ALL_PERIMETERS:
            row = PACK["ledger"]["metrics"][m][per]
            steps_s = "  ".join(f"{s['driver']}={sg(s['signed_delta'])}" for s in row["steps"])
            print(f"    {per:<11} open={fmt(row['opening'], 2):>11}  {steps_s}  UNEXPLAINED={sg(row['unexplained'])}  close={fmt(row['closing'], 2):>11}  tie={row['exact_tie_out']}")


def transfer_reconcile():
    tfr = PACK["transfer_reconciliation"]
    print(f"entity product transfer: {tfr['position_id']} ({tfr['from_entity']} -> {tfr['to_entity']})")
    for m in cap.METRICS:
        row = tfr["by_metric"][m]
        print(
            f"  {m:<14} BANK-NORTH={sg(row['BANK-NORTH']):>11}  BANK-SOUTH={sg(row['BANK-SOUTH']):>11}  "
            f"GROUP={sg(row['GROUP']):>7}  nets_to_zero={row['nets_to_zero']}"
        )


def floor_nonlinearity():
    fl = PACK["floor_analysis"]
    print(f"nonlinear floored exposure: {fl['position_id']} (beta={fl['beta']}, margin={fmt(fl['margin']*100, 2)}%, floor={fmt(fl['floor_rate']*100, 2)}%)")
    for tag, d in fl["dates"].items():
        print(
            f"  {tag:<9} ({d['curve_id']}) r0={fmt(d['market_r0']*100, 2)}% unc={fmt(d['unconstrained_base_rate']*100, 3)}% "
            f"eff_base={fmt(d['effective_base_rate']*100, 3)}% binds={d['floor_binds_base']} "
            f"eff_shock={fmt(d['effective_shock_rate']*100, 3)}% | "
            f"EARN floored={fmt(d['earn_floored'], 2)} linear={fmt(d['earn_linear'], 2)} nonlin={sg(d['earn_nonlinearity'])}"
        )
    print(
        f"  curve-move EARN impact: floored={sg(fl['curve_move_earn_floored'])} vs linear={sg(fl['curve_move_earn_linear'])} "
        f"(XTS v1->v2 revision EARN={sg(fl['curve_revision_v1_to_v2_earn'])})"
    )


def quiet_group():
    rt = PACK["routing"]
    print(f"quiet group headline vs opposing local breaches (dispositions={', '.join(rt['dispositions_observed'])})")
    for m in cap.METRICS:
        mr = rt["by_metric"][m]
        print(
            f"  {m:<14} GROUP move={sg(mr['group_observed_move']):>10} vs trigger={fmt(mr['group_trigger'], 2)} -> {mr['group_headline_routing']} "
            f"(quiet_group_hiding_local={mr['quiet_group_hiding_local_breaches']})"
        )
        for ent, lc in mr["local_routing"].items():
            print(
                f"    {ent:<11} move={sg(lc['observed_move']):>10} vs trigger={fmt(lc['local_trigger'], 2)} -> {lc['routing']} (open={lc['investigation_open']})"
            )


def residual_hold():
    res = PACK["residuals"]
    print(f"residual register: disposition={res['disposition']} causal_closure_withheld={res['causal_closure_withheld']} open_material={res['open_material_count']}")
    for e in res["entries"]:
        print(
            f"  {e['residual_id']} {e['metric']:<14} {e['perimeter']:<11} amount={sg(e['signed_amount']):>9} "
            f"tol={fmt(e['tolerance'], 2)} esc={fmt(e['escalation_threshold'], 2)} "
            f"status={e['status']} owner={e['owner']} due={e['due_date']}"
        )


def vary_beta():
    vb = ENG.vary_deposit_beta("0.55")
    print(f"mid-defence assumption shift: DEP-FLOOR-01 beta {vb['original_beta']} -> {vb['revised_beta']}")
    print(f"  original_pack={vb['original_pack_id']} ({vb['original_signature_sha256'][:16]}) -> revised_pack={vb['revised_pack_id']} ({vb['revised_signature_sha256'][:16]})")
    print(f"  floor_binds_open: {vb['floor_binds_open_orig']} -> {vb['floor_binds_open_revised']} | floor_binds_close: {vb['floor_binds_close_orig']} -> {vb['floor_binds_close_revised']}")
    for m in cap.METRICS:
        dm = vb["diff_by_metric"][m]
        print(
            f"  {m:<14} GROUP open: {fmt(dm['group_opening_orig'], 2)} -> {fmt(dm['group_opening_revised'], 2)} (diff {sg(dm['group_opening_diff'])}) | "
            f"close: {fmt(dm['group_closing_orig'], 2)} -> {fmt(dm['group_closing_revised'], 2)} (diff {sg(dm['group_closing_diff'])}) | "
            f"move_diff={sg(dm['group_move_diff'])}"
        )
    print(f"  disposition: original={vb['original_disposition']} -> revised={vb['revised_disposition']}")


def post_approval_vintage():
    pv = ENG.simulate_post_approval_vintage_change()
    print(f"post-approval vintage change test: code={pv['error_code']} release_allowed={pv['release_allowed']}")
    print(f"  blocked draft      : {pv['blocked_draft_pack_id']} (approved vintage={pv['approved_vintage_hash'][:16]})")
    print(f"  post-approval curve: {pv['mutated_curve_id']} (live vintage={pv['current_vintage_hash'][:16]})")
    print(f"  new evidence pack  : {pv['new_evidence_pack_id']} (supersedes={pv['new_evidence_pack_supersedes']}, sig={pv['new_evidence_pack_signature'][:16]})")
    print(f"  original decision  : intact={pv['original_decision_intact']} sha256={pv['original_decision_sha256'][:16]}")


def signed_pack():
    print(f"signed capstone pack {PACK['pack_id']}")
    print(f"  dates              : {PACK['open_date']} -> {PACK['close_date']}")
    print(f"  disposition        : {PACK['disposition']} (causal_closure_withheld={PACK['causal_closure_withheld']})")
    print(f"  snapshot_vintage   : {PACK['snapshot_vintage_hash'][:16]}")
    print(f"  signature_sha256   : {PACK['signature_sha256'][:16]}")
    print(f"  benchmark_verified : {PACK['benchmark']['all_within_tolerance']} (exact_zero_diff={PACK['benchmark']['exact_zero_diff']})")
    print(f"  routing_observed   : {', '.join(PACK['routing']['dispositions_observed'])}")


def oracle():
    spec = importlib.util.spec_from_file_location("o30", ROOT / "tools" / "derive_ch30_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old_argv = sys.argv
    sys.argv = ["derive_ch30_oracle.py", "--check"]
    try:
        rc = mod.main()
    finally:
        sys.argv = old_argv
    if rc != 0:
        raise SystemExit(rc)


def key_answers():
    vb = ENG.vary_deposit_beta("0.55")
    pv = ENG.simulate_post_approval_vintage_change()
    fl = PACK["floor_analysis"]
    print("A1 Dual-metric GROUP summary (2027-03-04 -> 2027-03-05):")
    for m in cap.METRICS:
        g = PACK["ledger"]["metrics"][m]["GROUP"]
        print(f"   {m:<14} open={fmt(g['opening'], 2)} close={fmt(g['closing'], 2)} move={sg(g['observed_total_move'])} unexplained={sg(g['unexplained'])}")
    print(
        f"A2 Transfer LN-TFR-01 EV_SENS: BANK-NORTH={sg(PACK['transfer_reconciliation']['by_metric']['EV_SENS']['BANK-NORTH'])}, "
        f"BANK-SOUTH={sg(PACK['transfer_reconciliation']['by_metric']['EV_SENS']['BANK-SOUTH'])}, GROUP=0.00"
    )
    print(
        f"A3 Floor DEP-FLOOR-01 (2.50% floor, beta=0.35): open nonlin={sg(fl['dates']['open']['earn_nonlinearity'])}, "
        f"close nonlin={sg(fl['dates']['close_v2']['earn_nonlinearity'])}, XTS v1->v2 EARN={sg(fl['curve_revision_v1_to_v2_earn'])}"
    )
    print(
        f"A4 Quiet group vs local triggers: EARN_SENS_12M quiet={PACK['routing']['by_metric']['EARN_SENS_12M']['quiet_group_hiding_local_breaches']}, "
        f"EV_SENS quiet={PACK['routing']['by_metric']['EV_SENS']['quiet_group_hiding_local_breaches']}; "
        f"dispositions={', '.join(PACK['routing']['dispositions_observed'])}"
    )
    print(f"A5 Open material residuals force disposition={PACK['disposition']} (owner={ENG.policy['residual_owner']})")
    print(
        f"A6 Mid-defence beta 0.35->0.55: EARN move_diff={sg(vb['diff_by_metric']['EARN_SENS_12M']['group_move_diff'])}, "
        f"EV move_diff={sg(vb['diff_by_metric']['EV_SENS']['group_move_diff'])}, revised_pack={vb['revised_pack_id']}"
    )
    print(
        f"A7 Post-approval vintage gate: {pv['error_code']} (release_allowed={pv['release_allowed']}, "
        f"new_pack={pv['new_evidence_pack_id']}, original_decision_intact={pv['original_decision_intact']})"
    )


PROBES = {
    "cold-intake": cold_intake,
    "benchmark-reprice": benchmark_reprice,
    "dual-metric": dual_metric,
    "transfer-reconcile": transfer_reconcile,
    "floor-nonlinearity": floor_nonlinearity,
    "quiet-group": quiet_group,
    "residual-hold": residual_hold,
    "vary-beta": vary_beta,
    "post-approval-vintage": post_approval_vintage,
    "signed-pack": signed_pack,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
