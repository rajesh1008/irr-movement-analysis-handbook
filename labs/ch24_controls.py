#!/usr/bin/env python3
"""Chapter 24 probes: operating controls (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch24_controls.py PROBE
Probes: precheck stale-after-precheck exception-breach lost-ack role-change dependency-fail
        recovery-log rcsa process-change governance-sr26-2 oracle key-answers
Reads data/ch24. Synthetic throughout.
"""
import importlib.util
import json
import sys
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl
from irr_walk import controls as ctl

ROOT = Path(__file__).resolve().parents[1]
D24 = ROOT / "data" / "ch24"
CP = ctl.ControlPlane(D24)
fmt = bl.fmt


def precheck():
    pre = CP.run_precheck()
    print(f"precheck {pre['pack_id']} ({pre['release_version']}) at {pre['precheck_time']}: {pre['status']}")
    print(
        f"  opening {fmt(pre['opening_xts'], 0)} + drivers {fmt(pre['drivers_total_xts'], 0, True)} "
        f"= closing {fmt(pre['closing_xts'], 0)} XTS (residual {fmt(pre['residual_xts'], 0)})"
    )
    print(f"  limit {fmt(pre['limit_xts'], 0)} XTS; breach excess {fmt(pre['breach_excess_xts'], 0)} XTS; suspected_breach={pre['suspected_breach']}")
    print(f"  manifest_hash = {pre['manifest_hash']}")
    for slot, h in sorted(pre["slot_hashes"].items()):
        print(f"  {slot:<12} {h}")
    rel = CP.approve_and_release(pre)
    print(f"clean independent approval by {pre['approver_id']}: {rel['status']} (exit={rel['exit_code']}, published={rel['published_official_pack']})")


def stale_after_precheck():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    print("stale market feed arrives at 14:42 after 14:20 precheck passes, before 14:45 approval")
    print(f"  precheck manifest: {rel['precheck_manifest_hash'][:16]}")
    print(f"  live manifest:     {rel['live_manifest_hash'][:16]}")
    print(f"  mutated slots:     {', '.join(rel['mutated_slots'])}")
    print(f"  outcome:           {rel['status']} / {rel['block_code']} (exit={rel['exit_code']}, published={rel['published_official_pack']})")
    for code, msg in rel["live_freshness_issues"]:
        print(f"  freshness alert:   {code} - {msg}")


def exception_breach():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    exc = rel["exception_breach_route"]
    print("exception breach notification route while official release is blocked:")
    print(f"  official pack blocked by: {rel['block_code']} (published_official_pack={rel['published_official_pack']})")
    print(f"  exception route code:     {exc['code']} (provisional={exc['provisional']})")
    print(f"  recipient:                {exc['recipient']}")
    print(f"  breach excess:            {fmt(exc['breach_excess_xts'], 0)} XTS (closing {fmt(exc['closing_xts'], 0)} vs limit {fmt(exc['limit_xts'], 0)})")
    print(f"  notified at {exc['notified_at']} <= breach cutoff {exc['breach_cutoff']}: {exc['within_breach_cutoff']}")
    print(f"  idempotency_key:          {exc['idempotency_key']}")
    print(f"  banner:                   {exc['banner']}")


def lost_ack():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    exc = rel["exception_breach_route"]
    idemp = ctl.deliver_escalation(exc, lost_ack_attempts=(1,), idempotent=True)
    naive = ctl.deliver_escalation(exc, lost_ack_attempts=(1,), idempotent=False)
    print("acceptance challenge: attempt 1 commits on receiver, ACK lost in transit, retry on attempt 2")
    print(
        f"  idempotent delivery:     attempts={idemp['attempts']} logical_count={idemp['logical_escalation_count']} "
        f"exactly_one={idemp['exactly_one_retained']} receipt={idemp['receipt_id']}"
    )
    for st in idemp["attempt_trace"]:
        print(f"    attempt {st['attempt']}: receiver={st['receiver_status']:<16} ack_lost={str(st['ack_lost_in_transit']):<5} sender={st['sender_outcome']}")
    print(
        f"  naive non-idempotent:    attempts={naive['attempts']} logical_count={naive['logical_escalation_count']} "
        f"exactly_one={naive['exactly_one_retained']} (creates duplicate breach alert!)"
    )


def role_change():
    pre = CP.run_precheck()
    print("segregation of duties and mid-day role changes at 14:45:")
    for label, approver in [
        ("independent approver M.CHEN", "M.CHEN"),
        ("author A.PATEL acting as mid-day cover", "A.PATEL"),
        ("R.GOMEZ whose approver authority was revoked at 14:00", "R.GOMEZ"),
        ("S.OKAFOR risk control officer without approval authority", "S.OKAFOR"),
    ]:
        rel = CP.approve_and_release(pre, approver_id=approver)
        print(f"  {label:<56} -> {rel['status']:<8} code={rel['block_code'] or 'OK':<22} exit={rel['exit_code']}")


def dependency_fail():
    print("downstream/upstream dependency failure and deterministic fallback policy (max prior age 24h):")
    for d in CP.evaluate_dependencies():
        print(
            f"  {d['dependency_id']:<20} status={d['live_status']:<15} action={d['action']:<23} "
            f"code={d['code']:<21} age={fmt(d['prior_signed_age_hours'], 0):>2}h blocked={d['blocked']}"
        )
        if d["banner"]:
            print(f"    banner: {d['banner']} -> escalate to {d['escalation_target']}")
        if d.get("reason"):
            print(f"    stop reason: {d['reason']} -> escalate to {d['escalation_target']}")


def recovery_log():
    rec = CP.reconcile_recovery_log()
    print(f"crash recovery journal ({rec['total_events']} events, all_hash_chains_intact={rec['all_hash_chains_intact']}):")
    for r in rec["releases"]:
        print(
            f"  {r['release_version']:<18} state={r['final_state']:<30} "
            f"hash={r['manifest_hash'][:16]} receipt={r['receiver_receipt_id'] or '-'}"
        )
    print(f"aborted mid-crash versions: {', '.join(rec['aborted_versions'])}")
    live_v2 = CP.run_precheck(release_version="REL-2027-03-15-v2")["manifest_hash"]
    for pk, info in rec["latest_delivered_by_pack"].items():
        match = info["manifest_hash"] == live_v2 if pk == "PACK-2027-03-15" else None
        extra = f" matches_live_clean_v2={match}" if match is not None else ""
        print(f"  confirmed delivered head for {pk}: {info['release_version']} hash={info['manifest_hash'][:16]} receipt={info['receiver_receipt_id']}{extra}")


def rcsa():
    res = CP.evaluate_rcsa()
    print(f"RCSA control workpaper ({res['control_count']} controls):")
    for c in res["controls"]:
        print(
            f"  {c['control_id']} {c['control_type']:<10} {c['status']:<14} "
            f"inh={fmt(c['inherent_exposure_xts'], 0):>9} red={fmt(c['reduction_factor'] * 100, 0):>2}% "
            f"nom_res={fmt(c['nominal_residual_xts'], 0):>8} adj_res={fmt(c['adjusted_residual_xts'], 0):>9}  {c['risk_name']}"
        )
    print(
        f"totals: inherent={fmt(res['total_inherent_xts'], 0)} XTS; nominal_residual={fmt(res['total_nominal_residual_xts'], 0)} XTS; "
        f"adjusted_residual={fmt(res['total_adjusted_residual_xts'], 0)} XTS; stale_gap={fmt(res['total_stale_exposure_gap_xts'], 0)} XTS"
    )


def process_change():
    res = CP.evaluate_rcsa()
    print("process-change stale-evidence detector (evidence_date < last_process_change_date):")
    for c in res["controls"]:
        if c["stale_evidence"]:
            print(
                f"  {c['control_id']} ({c['risk_name']}): evidence {c['evidence_date']} < process change {c['last_process_change_date']}; "
                f"uncredited gap = {fmt(c['stale_exposure_gap_xts'], 0)} XTS; note: {c['process_change_note']}"
            )
    print(
        f"summary: {len(res['stale_controls'])} of {res['control_count']} controls stale ({', '.join(res['stale_controls'])}); "
        f"residual exposure rises from {fmt(res['total_nominal_residual_xts'], 0)} to {fmt(res['total_adjusted_residual_xts'], 0)} XTS "
        f"(+{fmt(res['total_stale_exposure_gap_xts'], 0)} XTS)"
    )


def governance_sr26_2():
    gov = CP.classify_governance()
    print(f"SR 26-2 governance scope classification ({gov['reference']}):")
    for cat, cnt in gov["counts_by_category"].items():
        print(f"  {cat:<33} {cnt}")
    print(f"in SR 26-2 scope: {gov['in_sr_26_2_count']}; excluded by footnote 3: {gov['excluded_footnote_3_count']}; clean={gov['clean']}")
    for c in gov["components"]:
        print(
            f"  {c['component_id']} {c['category']:<31} regime={c['expected_regime']:<36} {c['component_name']}"
        )
    # Demonstrate boundary violation detection if assistant is wrongly given release approval rights
    bad_rows = [dict(r) for r in CP.gov_rows]
    for r in bad_rows:
        if r["component_id"] == "COMP-09":
            r["can_approve_release"] = "Y"
    bad_gov = CP.classify_governance(bad_rows)
    print(f"boundary test (granting COMP-09 release approval): clean={bad_gov['clean']} violations={bad_gov['violations']}")


def oracle():
    spec = importlib.util.spec_from_file_location("o24", ROOT / "tools" / "derive_ch24_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fresh = mod.derive()
    stored = json.loads((D24 / "oracle.json").read_text(encoding="utf-8"))
    print(f"fresh independent oracle matches stored data/ch24/oracle.json: {fresh == stored}")
    print(f"v1_manifest_hash = {fresh['v1_manifest_hash']}")
    print(f"v2_manifest_hash = {fresh['v2_manifest_hash']}")
    print(f"stale_manifest   = {fresh['stale_manifest_hash']}")


def key_answers():
    pre = CP.run_precheck()
    stale = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    esc = ctl.deliver_escalation(stale["exception_breach_route"], lost_ack_attempts=(1,), idempotent=True)
    rec = CP.reconcile_recovery_log()
    rcsa_res = CP.evaluate_rcsa()
    gov = CP.classify_governance()
    print("KEY ANSWERS (Chapter 24: Operating controls)")
    print(f"  Q1 precheck manifest hash (v1):       {pre['manifest_hash'][:16]} (5 slots hashed, residual {fmt(pre['residual_xts'], 0)} XTS)")
    print(f"  Q2 post-check stale curve mutation:   {stale['block_code']} (exit {stale['exit_code']}), mutated={stale['mutated_slots']}")
    print(f"  Q3 exception breach route:            {stale['exception_breach_route']['code']} ({fmt(pre['breach_excess_xts'], 0)} XTS excess, within cutoff={stale['exception_breach_route']['within_breach_cutoff']})")
    print(f"  Q4 lost-ACK acceptance challenge:     {esc['logical_escalation_count']} logical escalation retained across {esc['attempts']} attempts (key {esc['idempotency_key']})")
    print(f"  Q5 crash recovery delivered head:     {rec['latest_delivered_by_pack']['PACK-2027-03-15']['release_version']} (aborted {rec['aborted_versions']})")
    print(f"  Q6 RCSA stale-evidence exposure gap:  +{fmt(rcsa_res['total_stale_exposure_gap_xts'], 0)} XTS ({', '.join(rcsa_res['stale_controls'])}; adjusted residual {fmt(rcsa_res['total_adjusted_residual_xts'], 0)} XTS)")
    print(f"  Q7 SR 26-2 (Apr 2026 fn. 3) split:    {gov['in_sr_26_2_count']} in-scope models, {gov['excluded_footnote_3_count']} footnote-3 excluded assistants, {gov['counts_by_category']['DETERMINISTIC_WORKFLOW']} workflows, {gov['counts_by_category']['END_USER_TOOL']} EUCs")


PROBES = {
    "precheck": precheck,
    "stale-after-precheck": stale_after_precheck,
    "exception-breach": exception_breach,
    "lost-ack": lost_ack,
    "role-change": role_change,
    "dependency-fail": dependency_fail,
    "recovery-log": recovery_log,
    "rcsa": rcsa,
    "process-change": process_change,
    "governance-sr26-2": governance_sr26_2,
    "oracle": oracle,
    "key-answers": key_answers,
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
