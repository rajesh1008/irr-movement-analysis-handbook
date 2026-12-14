#!/usr/bin/env python3
"""Chapter 29 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch29_incident.py PROBE
Probes: timeline dag freeze classify broken-register repaired-register unaffected-neighbour rollback acceptance oracle key-answers
Reads data/ch29. Synthetic throughout.
"""
from __future__ import annotations

import copy
import importlib.util
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from irr_walk import baselines as bl
from irr_walk import incident_recon as ir

D29 = ROOT / "data" / "ch29"
ENG = ir.IncidentRecon(D29)
fmt = bl.fmt


def sg(x, p=2):
    return fmt(x, p, True)


def timeline():
    q = ENG.late_quote_summary()
    print(f"incident {ENG.policy['incident_id']}: cutoff {q['cutoff_time']}, late quote {q['quote_id']} at {q['arrival_time']} (+{q['minutes_after_cutoff']} min)")
    print(f"quote move: {fmt(q['original_rate'] * 100, 2)}% -> {fmt(q['revised_rate'] * 100, 2)}% ({sg(q['rate_delta_bp'], 0)} bp)")
    for ev in ENG.timeline():
        flag = "POST-CUTOFF" if ev["after_cutoff"] else "PRE-CUTOFF "
        print(f"  {ev['event_id']} {ev['timestamp']} [{flag} {ev['minutes_from_cutoff']:+4d}m] {ev['node_id']:<25} {ev['kind']}")


def dag():
    print("dependency DAG from late quote QT-LATE-5Y")
    print(f"  downstream nodes   : {', '.join(ENG.downstream_nodes('QT-LATE-5Y'))}")
    print(f"  dependent outputs  : {', '.join(ENG.dependent_outputs('QT-LATE-5Y'))}")
    print(f"  unaffected outputs : {', '.join(ENG.unaffected_outputs('QT-LATE-5Y'))}")
    for o in sorted(ENG.outputs, key=lambda x: x["output_id"]):
        oid = o["output_id"]
        paths = ENG.dependency_paths("QT-LATE-5Y", oid)
        path_txt = "; ".join(" -> ".join(p) for p in paths) if paths else "NONE (disconnected from QT-LATE-5Y)"
        print(f"  {oid:<26} path: {path_txt}")


def freeze():
    print("attempting reissue BEFORE freeze_historical_views:")
    repaired = ENG.repair_reissue_register(ENG.broken_register)
    try:
        ENG.execute_reissue(repaired, frozen_archive=None)
    except ir.UnfrozenHistoryError as exc:
        print(f"  REJECTED as required: {exc.code} | {exc.message}")
    frozen = ENG.freeze_v1()
    print(f"immutable freeze created at {frozen['frozen_at']} by {frozen['frozen_by']}; seal={frozen['freeze_seal_sha256'][:16]}")
    for oid, snap in sorted(frozen["snapshots"].items()):
        print(f"  {oid:<26} v1 val={fmt(snap['value'], 2):>12} {snap['currency']} sha256={snap['sha256'][:16]} recipients={','.join(snap['recipients'])}")
    ok, errs = ir.verify_frozen_archive(frozen)
    print(f"archive integrity verified: {ok} (errors={len(errs)})")


def classify():
    print("strict 3-way change classification (ECONOMIC_CHANGE / CORRECTED_OBSERVATION / PRESENTATION_ONLY)")
    for cls in ENG.classify_all_changes():
        print(
            f"  {cls['change_id']} {cls['target_node']:<20} {cls['category']:<22} "
            f"economic_restatement={cls['requires_economic_restatement']} | {cls['rationale']}"
        )
    print("enforcing presentation-only guard on CHG-03:")
    try:
        ir.guard_economic_restatement(ENG.changes[2])
    except ir.PresentationRestatementError as exc:
        print(f"  BLOCKED as required: {exc.code} | {exc.message}")


def broken_register():
    audit = ENG.audit_reissue_register(ENG.broken_register)
    print(f"audit of broken register {audit['register_id']}: signoff_allowed={audit['signoff_allowed']}")
    print(f"  expected_reissue  : {', '.join(audit['expected_reissue'])}")
    print(f"  scheduled_reissue : {', '.join(audit['scheduled_reissue'])}")
    print(f"  missing_dependent : {', '.join(audit['missing_dependent'])}")
    for iss in audit["issues"]:
        print(f"  ISSUE {iss['code']}: {iss['detail']}")


def repaired_register():
    repaired = ENG.repair_reissue_register(ENG.broken_register)
    audit = ENG.audit_reissue_register(repaired)
    print(f"audit of repaired register {audit['register_id']}: signoff_allowed={audit['signoff_allowed']}")
    for e in repaired["entries"]:
        print(f"  {e['output_id']:<26} {e['action']:<10} {e['from_version']}->{e['to_version']} | {e['reason']}")
    frozen = ENG.freeze_v1()
    res = ENG.execute_reissue(repaired, frozen_archive=frozen, change=ENG.changes[0])
    print(f"controlled reissue status={res['status']}; reissued={len(res['reissued'])}, untouched={len(res['untouched'])}")
    for r in res["reissued"]:
        print(f"  REISSUED  {r['output_id']:<26} v2 val={fmt(r['value'], 2):>12} delta={sg(r['delta_vs_v1'])} sha256={r['sha256'][:16]}")
    for u in res["untouched"]:
        print(f"  UNTOUCHED {u['output_id']:<26} v1 val={fmt(u['value'], 2):>12} delta={sg(u['delta_vs_v1'])} sha256={u['sha256'][:16]}")


def unaffected_neighbour():
    tr = ENG.trace_restated_number()
    south = [o for o in tr["outputs"] if o["output_id"] == "SUB-SOUTH-LOCAL-20270211"][0]
    print(f"unaffected neighbour: {south['output_id']} (currency {south['currency']}, XTR curve only)")
    print(f"  dependent={south['dependent']} v1={fmt(south['v1_value'], 2)} v2={fmt(south['v2_value'], 2)} delta={sg(south['delta'])}")
    spurious_reg = copy.deepcopy(ENG.repair_reissue_register(ENG.broken_register))
    for e in spurious_reg["entries"]:
        if e["output_id"] == "SUB-SOUTH-LOCAL-20270211":
            e["action"] = "REISSUE"
            e["to_version"] = "v2"
    audit = ENG.audit_reissue_register(spurious_reg)
    print(f"if SUB-SOUTH-LOCAL-20270211 is erroneously added to REISSUE -> signoff_allowed={audit['signoff_allowed']}")
    for iss in audit["issues"]:
        print(f"  BLOCKED {iss['code']}: {iss['detail']}")


def rollback():
    frozen = ENG.freeze_v1()
    rb = ENG.simulate_rollback(frozen)
    print(f"rollback simulation at {rb['rolled_back_at']} after faulty v2-FAULTY reissue:")
    for f_rec in rb["faulty_reissues"]:
        print(f"  ROLLED_BACK {f_rec['output_id']:<26} faulty_val={fmt(f_rec['faulty_value'], 2):>12} faulty_sha={f_rec['faulty_sha256'][:16]}")
    print(f"  freeze_seal_intact      : {rb['freeze_seal_intact']} ({rb['pre_freeze_seal_sha256'][:16]} == {rb['post_freeze_seal_sha256'][:16]})")
    print(f"  archive_hashes_intact   : {rb['archive_hashes_intact']}")
    print(f"  recipients_intact       : {rb['recipients_intact']}")
    print(f"  active_matches_frozen_v1: {rb['active_matches_frozen_v1']}")
    for oid, recips in sorted(rb["recipient_lists"].items()):
        print(f"  {oid:<26} hash={rb['restored_hashes'][oid][:16]} recipients={', '.join(recips)}")


def acceptance():
    print("Chapter 29 acceptance challenge: follow the restated number through every affected output")
    tr = ENG.trace_restated_number()
    q = tr["trigger_quote"]
    print(f"  trigger: {q['quote_id']} {fmt(q['original_rate'] * 100, 2)}% -> {fmt(q['revised_rate'] * 100, 2)}% ({sg(q['rate_delta_bp'], 0)} bp)")
    for node in tr["intermediate_nodes"]:
        print(f"  node   {node['node_id']:<26} {node['currency']} v1={fmt(node['v1_value'], 2):>12} v2={fmt(node['v2_value'], 2):>12} delta={sg(node['delta'])}")
    for out in tr["outputs"]:
        tag = "REISSUE" if out["requires_reissue"] else "UNTOUCHED"
        print(f"  output {out['output_id']:<26} {out['currency']} v1={fmt(out['v1_value'], 2):>12} v2={fmt(out['v2_value'], 2):>12} delta={sg(out['delta'])} [{tag}]")


def oracle():
    spec = importlib.util.spec_from_file_location("o29", ROOT / "tools" / "derive_ch29_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old_argv = sys.argv
    sys.argv = ["derive_ch29_oracle.py", "--check"]
    try:
        rc = mod.main()
    finally:
        sys.argv = old_argv
    if rc != 0:
        raise SystemExit(rc)


def key_answers():
    tr = ENG.trace_restated_number()
    q = tr["trigger_quote"]
    frozen = ENG.freeze_v1()
    broken_audit = ENG.audit_reissue_register(ENG.broken_register)
    repaired = ENG.repair_reissue_register(ENG.broken_register)
    repaired_audit = ENG.audit_reissue_register(repaired)
    rb = ENG.simulate_rollback(frozen)
    print("A1 Late quote: QT-LATE-5Y arrived 2027-02-11T19:45:00 (+105 min after 18:00 cutoff), +25 bp (4.10% -> 4.35%)")
    print(f"   exact delta_bp={q['rate_delta_bp']}, minutes_after_cutoff={q['minutes_after_cutoff']}")
    print("A2 Restated EV_SENS traced through every output:")
    for out in tr["outputs"]:
        print(f"   {out['output_id']:<26} v1={fmt(out['v1_value'], 2)} v2={fmt(out['v2_value'], 2)} delta={sg(out['delta'])} dependent={out['dependent']}")
    print(f"A3 Broken register missing dependent output(s): {broken_audit['missing_dependent']}; codes={[i['code'] for i in broken_audit['issues']]}")
    print(f"A4 Repaired register signoff_allowed={repaired_audit['signoff_allowed']}; scheduled={repaired_audit['scheduled_reissue']}")
    print("A5 Change classifications: " + ", ".join(f"{c['change_id']}={c['category']}" for c in ENG.classify_all_changes()))
    print(f"A6 Freeze seal={frozen['freeze_seal_sha256'][:16]}; rollback archive_intact={rb['archive_hashes_intact']}, recipients_intact={rb['recipients_intact']}")


PROBES = {
    "timeline": timeline,
    "dag": dag,
    "freeze": freeze,
    "classify": classify,
    "broken-register": broken_register,
    "repaired-register": repaired_register,
    "unaffected-neighbour": unaffected_neighbour,
    "rollback": rollback,
    "acceptance": acceptance,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
