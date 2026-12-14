#!/usr/bin/env python3
"""Chapter 20 probes: a daily case engine (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch20_case_engine.py PROBE
Probes: morning fingerprint repeat-alert recurrence suppression owner-absent approver-absent delayed-receipt
        restart human-closure investigation4 hidden-case oracle key-answers
Reads data/ch20 and data/hidden_case. Synthetic throughout.
"""
import json
import subprocess
import sys
import tempfile
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl
from irr_walk import case_engine as ce

ROOT = Path(__file__).resolve().parents[1]
D20 = ROOT / "data" / "ch20"
HIDDEN = ROOT / "data" / "hidden_case" / "author_case_packet.json"
fmt = bl.fmt


def _fresh():
    return ce.load_morning_engine(D20)


def morning():
    eng = _fresh()
    print("Chapter 20 morning issue queue (Ch19 restatements + Ch17 triage + Ch15 Investigation 4)")
    print(f"  events logged: {len(eng.events)}; logical cases: {len(eng.cases)}; tip hash: {eng.last_hash[:16]}; state hash: {eng.state_hash()[:16]}")
    for c in eng.queue():
        print(
            f"  {c['case_id']}  {c['severity']}  {c['status']:<9} occ={c['occurrence']} notices={c['notice_count']} "
            f"perimeter={c['perimeter']:<10} type={c['incident_type']:<19} delta={c['signed_delta']:>8} owner={c['owner']}"
        )
    gb = eng.group_bridges["GB-GRP"]
    print(f"  group bridge {gb['bridge_id']}: delta={gb['signed_delta']} alert_status={gb['alert_status']} local_cases={gb['local_case_ids']}")


def fingerprint():
    print("stable 5-tuple incident fingerprint: (comparable_pair, perimeter, incident_type, source_version, consumer)")
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    for a in alerts:
        key, h = ce.make_fingerprint(a["comparable_pair"], a["perimeter"], a["incident_type"], a["source_version"], a["consumer"])
        print(f"  {a['alert_id']:<20} receipt={a['receipt_id']:<20} fp={h[:16]} case_o1={ce.make_case_id(h, 1)}")
        print(f"    key: {key}")
    # Show that changing any single tuple field changes the fingerprint
    base_key, base_h = ce.make_fingerprint("PACK-2027-02-02:F-0202v1->F-0202v2", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "SUPERVISORY-RETURN")
    alt_key, alt_h = ce.make_fingerprint("PACK-2027-02-02:F-0202v1->F-0202v2", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "ALCO")
    print(f"  consumer sensitivity: SUPERVISORY-RETURN {base_h[:12]} vs ALCO {alt_h[:12]} -> distinct={base_h != alt_h}")


def repeat_alert():
    eng = ce.CaseEngine(D20 / "policy.json")
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    r1 = eng.ingest_alert(alerts[0])
    r2 = eng.ingest_alert(alerts[1])
    # Add a third repeated delivery with a new receipt_id
    a3 = dict(alerts[0], alert_id="ALT-CH19-RST001-3", receipt_id="RCPT-2027-02-03-003", delivered_at="2027-02-03T18:45:00")
    r3 = eng.ingest_alert(a3)
    c = r3["case"]
    print("deduplication of repeated identical alerts for RST-001")
    for idx, res in enumerate((r1, r2, r3), start=1):
        print(f"  delivery {idx}: action={res['action']:<12} case_id={res['case']['case_id']} occ={res['case']['occurrence']} notices={res['case']['notice_count']}")
    print(f"  final logical cases: {len(eng.cases)}; receipts preserved: {c['receipt_ids']}")


def recurrence():
    eng = _fresh()
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    _, fp_h = ce.make_fingerprint(alerts[0]["comparable_pair"], alerts[0]["perimeter"], alerts[0]["incident_type"], alerts[0]["source_version"], alerts[0]["consumer"])
    cid1 = ce.make_case_id(fp_h, 1)
    eng.close_case(cid1, "R.MAHA-REVIEWER", "HUMAN", "EV-RST001-FILING-01", "SUPERVISORY-RETURN resubmitted PACK-2027-02-02", True, "2027-02-04T11:00:00")
    rec_alert = dict(alerts[0], alert_id="ALT-CH19-RST001-RECUR", receipt_id="RCPT-2027-02-06-001", delivered_at="2027-02-06T09:00:00")
    r = eng.ingest_alert(rec_alert)
    c2 = r["case"]
    print("recurrence after verified human closure + fix opens a distinct logical occurrence")
    print(f"  closed occurrence 1: {cid1} status={eng.cases[cid1]['status']} closed_by={eng.cases[cid1]['closed_by']} receipt={eng.cases[cid1]['evidence_receipt']}")
    print(f"  new occurrence 2:    {c2['case_id']} status={c2['status']} occ={c2['occurrence']} notices={c2['notice_count']} flags={c2['control_flags']}")
    print(f"  distinct case_ids: {cid1 != c2['case_id']}; same fingerprint: {eng.cases[cid1]['fingerprint_hash'] == c2['fingerprint_hash']}")


def suppression():
    eng = _fresh()
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    _, fp_h = ce.make_fingerprint(alerts[2]["comparable_pair"], alerts[2]["perimeter"], alerts[2]["incident_type"], alerts[2]["source_version"], alerts[2]["consumer"])
    cid = ce.make_case_id(fp_h, 1)
    eng.suppress_case(cid, "R.MAHA-REVIEWER", "HUMAN", "2027-02-10T10:30:00", "awaiting curve confirmation from treasury", "2027-02-10T09:00:00")
    print(f"suppression control on {cid}")
    print(f"  at 09:00: status={eng.cases[cid]['status']} suppressed_until={eng.cases[cid]['suppressed_until']} by={eng.cases[cid]['suppressed_by']}")
    before = eng.evaluate_expirations("2027-02-10T10:29:59")
    print(f"  check at 10:29:59: re-armed={len(before)} status={eng.cases[cid]['status']}")
    after = eng.evaluate_expirations("2027-02-10T10:30:00")
    print(f"  check at 10:30:00: re-armed={len(after)} status={eng.cases[cid]['status']} rearm_count={eng.cases[cid]['rearm_count']} flags={eng.cases[cid]['control_flags']}")


def owner_absent():
    eng = ce.CaseEngine(D20 / "policy.json")
    r_missing = eng.ingest_alert({
        "receipt_id": "RCPT-OWN-MISSING",
        "comparable_pair": "2027-02-10:DEP-SIGHT",
        "perimeter": "GROUP",
        "incident_type": "TRIAGE-REVIEW",
        "source_version": "POS-DEP-2027-02-10",
        "consumer": "DAILY-WALK",
        "severity": "P2",
        "signed_delta": "35000",
        "delivered_at": "2027-02-10T09:15:00",
        "owner": "",
    })
    r_absent = eng.ingest_alert({
        "receipt_id": "RCPT-OWN-ABSENT",
        "comparable_pair": "2027-02-10:SME-LOAN",
        "perimeter": "GROUP",
        "incident_type": "TRIAGE-HARD-BLOCK",
        "source_version": "CRV-XTS-2027-02-10",
        "consumer": "DAILY-WALK",
        "severity": "P1",
        "signed_delta": "-52000",
        "delivered_at": "2027-02-10T09:20:00",
        "owner": "ABSENT-OWNER-1",
    })
    print("missing/absent owner escalation control")
    for label, res in (("missing owner", r_missing), ("absent owner on roster", r_absent)):
        c = res["case"]
        print(f"  {label:<24} {c['case_id']} status={c['status']} assigned_owner={c['owner']} flags={c['control_flags']}")


def approver_absent():
    eng = _fresh()
    cid = eng.queue()[0]["case_id"]
    rel = eng.request_release(cid, "IRR-ANALYST-1", "HEAD-OF-ALM", "2027-02-10T10:00:00", roster_override={"HEAD-OF-ALM": "ABSENT"})
    print("absent approver blocks release and routes to deputy")
    print(f"  case={cid} blocked={rel['blocked']} code={rel['code']} release_status={rel['case']['release_status']} routed_to={rel['routed_to']}")
    app = eng.approve_release(cid, rel["routed_to"], "HUMAN", "EV-DEPUTY-SIGN-01", "2027-02-10T10:15:00")
    print(f"  after deputy approval: release_status={app['case']['release_status']} by={rel['routed_to']}")


def delayed_receipt():
    eng = _fresh()
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    _, fp_h = ce.make_fingerprint(alerts[0]["comparable_pair"], alerts[0]["perimeter"], alerts[0]["incident_type"], alerts[0]["source_version"], alerts[0]["consumer"])
    cid = ce.make_case_id(fp_h, 1)
    r1 = eng.record_delayed_receipt(cid, "RCPT-2027-02-03-LATE", "2027-02-03T18:36:00", "2027-02-04T08:00:00")
    r2 = eng.record_delayed_receipt(cid, "RCPT-2027-02-03-LATE", "2027-02-03T18:36:00", "2027-02-04T08:05:00")
    print("delayed receipt idempotency control")
    print(f"  first arrival:  action={r1['action']:<16} receipts={r1['case']['receipt_ids']} occ={r1['case']['occurrence']}")
    print(f"  repeat arrival: action={r2['action']:<16} receipts={r2['case']['receipt_ids']} occ={r2['case']['occurrence']}")


def restart():
    eng = _fresh()
    with tempfile.TemporaryDirectory() as td:
        lp = Path(td) / "crash_recovery.jsonl"
        tip = eng.save_log(lp)
        replayed = ce.CaseEngine.replay_log(D20 / "policy.json", lp)
        print("crash/restart replay from append-only hash-chained JSONL log")
        print(f"  original: events={len(eng.events)} cases={len(eng.cases)} tip={tip[:16]} state={eng.state_hash()[:16]}")
        print(f"  replayed: events={len(replayed.events)} cases={len(replayed.cases)} tip={replayed.last_hash[:16]} state={replayed.state_hash()[:16]}")
        print(f"  exact state match: {eng.state_hash() == replayed.state_hash()}; hash chain match: {tip == replayed.last_hash}")
        # Verify committed golden log too
        gold = ce.CaseEngine.replay_log(D20 / "policy.json", D20 / "event_log.jsonl")
        print(f"  committed event_log.jsonl matches live morning engine: {gold.state_hash() == eng.state_hash()}")


def human_closure():
    eng = _fresh()
    cid = eng.queue()[0]["case_id"]
    print("human closure control: automated closure strictly forbidden")
    for actor, atype, receipt in (
        ("AUTO-CLOSER", "AUTOMATED", "EV-AUTO-01"),
        ("BOT-REMEDIATOR", "HUMAN", "EV-BOT-01"),
        ("R.MAHA-REVIEWER", "HUMAN", ""),
    ):
        try:
            eng.close_case(cid, actor, atype, receipt, "attempted close", True, "2027-02-10T11:00:00")
            print(f"  UNEXPECTED SUCCESS for {actor}")
        except ce.CaseEngineError as exc:
            print(f"  rejected ({actor}/{atype}, receipt='{receipt}'): {exc.code}")
    res = eng.close_case(cid, "R.MAHA-REVIEWER", "HUMAN", "EV-HUMAN-VERIFIED-01", "feed reloaded and reconciled", True, "2027-02-10T11:05:00")
    c = res["case"]
    print(f"  accepted human closure: {c['case_id']} status={c['status']} closed_by={c['closed_by']} receipt={c['evidence_receipt']}")


def investigation4():
    eng = ce.CaseEngine(D20 / "policy.json")
    inv4 = json.loads((D20 / "investigation4.json").read_text(encoding="utf-8"))
    res = eng.ingest_two_level_routing(
        group_id=inv4["group_id"],
        local_moves=inv4["local_moves"],
        local_trigger=inv4["local_trigger"],
        group_trigger=inv4["group_trigger"],
        suppress_group_alert=inv4["suppress_group_alert"],
        business_date=inv4["business_date"],
        timestamp=inv4["timestamp"],
        source_version=inv4["source_version"],
        consumer=inv4["consumer"],
        receipt_prefix=inv4["receipt_prefix"],
    )
    gb = res["group_bridge"]
    print("Chapter 15 Investigation 4 two-level routing in the case engine")
    print(f"  bridge={gb['bridge_id']} lines={gb['lines']} group_delta={gb['signed_delta']} alert_status={gb['alert_status']}")
    print(f"  local_trigger={gb['local_trigger']} (inclusive); local cases opened={len(res['local_cases'])}")
    for c in res["local_cases"]:
        print(f"  {c['case_id']}  entity={c['perimeter']:<12} delta={c['signed_delta']:>4} status={c['status']} ref={c['group_bridge_ref']} flags={c['control_flags']}")


def hidden_case():
    pkt = json.loads(HIDDEN.read_text(encoding="utf-8"))
    eng = ce.CaseEngine(D20 / "policy.json")
    for sup in (False, True):
        e = ce.CaseEngine(D20 / "policy.json")
        res = e.ingest_two_level_routing(
            group_id=pkt["group_id"],
            local_moves=pkt["local_moves"],
            local_trigger=pkt["local_trigger"],
            group_trigger=pkt["group_trigger"],
            suppress_group_alert=sup,
            business_date=pkt["business_date"],
            timestamp=f"{pkt['business_date']}T10:00:00",
            source_version="HC-AUTHOR-V1",
            consumer="DAILY-WALK",
            receipt_prefix="RCPT-HC",
        )
        gb = res["group_bridge"]
        print(f"hidden case {pkt['case_id']} (suppress_group_alert={sup}): group_delta={gb['signed_delta']} group_status={gb['alert_status']} local_cases={len(res['local_cases'])}")
        for c in res["local_cases"]:
            print(f"  {c['case_id']} entity={c['perimeter']} delta={c['signed_delta']} status={c['status']} ref={c['group_bridge_ref']}")


def oracle():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch20_oracle.py"), "--check"], capture_output=True, text=True)
    print(p.stdout.rstrip())
    print(f"exit code {p.returncode}")


def key_answers():
    eng = _fresh()
    print("Chapter 20 key answers")
    print(f"  1. Morning logical cases: {len(eng.cases)} (from 5 alert deliveries + 2 Investigation 4 local breaches; RST-001 duplicate collapsed)")
    print(f"  2. Inclusive trigger boundary check: BANK-NORTH=+10 and BANK-SOUTH=-10 at local_trigger=10 ->")
    e_bnd = ce.CaseEngine(D20 / "policy.json")
    r_bnd = e_bnd.ingest_two_level_routing("BND", {"BANK-NORTH": "10", "BANK-SOUTH": "-10"}, "10", "10", suppress_group_alert=True)
    print(f"     group_delta={r_bnd['group_bridge']['signed_delta']} local_cases={len(r_bnd['local_cases'])} (both opened because |±10| >= 10)")
    print(f"  3. Committed log tip hash: {eng.last_hash[:16]}; state hash: {eng.state_hash()[:16]}")
    print(f"  4. Automated closure policy: allowed={eng.policy['automated_closure_allowed']} (code AUTOMATED-CLOSURE-FORBIDDEN, CLI exit 2)")


PROBES = {
    "morning": morning,
    "fingerprint": fingerprint,
    "repeat-alert": repeat_alert,
    "recurrence": recurrence,
    "suppression": suppression,
    "owner-absent": owner_absent,
    "approver-absent": approver_absent,
    "delayed-receipt": delayed_receipt,
    "restart": restart,
    "human-closure": human_closure,
    "investigation4": investigation4,
    "hidden-case": hidden_case,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
