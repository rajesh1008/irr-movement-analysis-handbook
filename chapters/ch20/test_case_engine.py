"""Chapter 20 tests: a daily case engine (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from irr_walk import case_engine as ce

ROOT = Path(__file__).resolve().parents[1]
D20 = ROOT / "data" / "ch20"
OR = json.loads((D20 / "oracle.json").read_text(encoding="utf-8"))


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "irr_walk.case_engine", *args],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )


def test_morning_engine_matches_oracle_counts_and_invariants():
    eng = ce.load_morning_engine(D20)
    assert len(eng.cases) == OR["morning_total_case_count"] == 6
    assert eng.verify_invariants() == []
    assert eng.last_hash == OR["event_log"]["tip_hash"]


def test_fingerprint_determinism_and_field_sensitivity():
    k1, h1 = ce.make_fingerprint("P1", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "SUPERVISORY-RETURN")
    k2, h2 = ce.make_fingerprint("P1", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "SUPERVISORY-RETURN")
    assert k1 == k2 and h1 == h2 and len(h1) == 64
    for idx, args in enumerate([
        ("P2", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "SUPERVISORY-RETURN"),
        ("P1", "BANK-NORTH", "RESTATEMENT-NOTICE", "F-0202v2", "SUPERVISORY-RETURN"),
        ("P1", "GROUP", "TRIAGE-REVIEW", "F-0202v2", "SUPERVISORY-RETURN"),
        ("P1", "GROUP", "RESTATEMENT-NOTICE", "F-0202v3", "SUPERVISORY-RETURN"),
        ("P1", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "ALCO"),
    ]):
        _, hi = ce.make_fingerprint(*args)
        assert hi != h1, f"field {idx} change must alter fingerprint"


def test_fingerprint_rejects_empty_field():
    with pytest.raises(ce.CaseEngineError) as exc:
        ce.make_fingerprint("P1", "", "RESTATEMENT-NOTICE", "F-0202v2", "ALCO")
    assert exc.value.code == "INVALID-FINGERPRINT"


def test_duplicate_alert_collapses_into_one_case_preserving_receipts():
    eng = ce.CaseEngine(D20 / "policy.json")
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    r1 = eng.ingest_alert(alerts[0])
    r2 = eng.ingest_alert(alerts[1])
    assert r1["action"] == "OPENED" and r2["action"] == "DEDUPLICATED"
    assert len(eng.cases) == 1
    c = r2["case"]
    assert c["case_id"] == OR["dedup_rst001"]["case_id"]
    assert c["occurrence"] == 1
    assert c["notice_count"] == 2
    assert c["receipt_ids"] == ["RCPT-2027-02-03-001", "RCPT-2027-02-03-002"]


def test_same_receipt_redelivery_is_strictly_idempotent():
    eng = ce.CaseEngine(D20 / "policy.json")
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    eng.ingest_alert(alerts[0])
    r_dup = eng.ingest_alert(alerts[0])
    assert r_dup["action"] == "IDEMPOTENT-RECEIPT-IGNORED"
    assert r_dup["case"]["notice_count"] == 1
    assert r_dup["case"]["receipt_ids"] == ["RCPT-2027-02-03-001"]


def test_recurrence_after_human_closure_opens_new_occurrence():
    eng = ce.load_morning_engine(D20)
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    cid1 = OR["dedup_rst001"]["case_id"]
    eng.close_case(cid1, "R.MAHA-REVIEWER", "HUMAN", "EV-RST001-01", "reloaded and verified", True, "2027-02-04T10:00:00")
    recur = dict(alerts[0], receipt_id="RCPT-2027-02-06-RECUR", delivered_at="2027-02-06T09:00:00")
    res = eng.ingest_alert(recur)
    assert res["action"] == "RECURRENCE-OPENED"
    c2 = res["case"]
    assert c2["case_id"] == OR["dedup_rst001"]["recurrence_case_id"]
    assert c2["case_id"] != cid1
    assert c2["occurrence"] == 2
    assert c2["notice_count"] == 1
    assert "RECURRENCE-AFTER-CLOSURE" in c2["control_flags"]


def test_automated_closure_is_rejected_with_specific_code():
    eng = ce.load_morning_engine(D20)
    cid = OR["dedup_rst001"]["case_id"]
    for actor, atype in [("AUTO-BOT", "AUTOMATED"), ("SYSTEM-JOB", "HUMAN"), ("UNKNOWN-USER", "HUMAN")]:
        with pytest.raises(ce.CaseEngineError) as exc:
            eng.close_case(cid, actor, atype, "EV-01", "auto fix", True, "2027-02-04T09:00:00")
        assert exc.value.code == "AUTOMATED-CLOSURE-FORBIDDEN"
    assert eng.cases[cid]["status"] == "OPEN"


def test_human_closure_requires_evidence_receipt_and_verified_fix():
    eng = ce.load_morning_engine(D20)
    cid = OR["dedup_rst001"]["case_id"]
    with pytest.raises(ce.CaseEngineError) as exc1:
        eng.close_case(cid, "R.MAHA-REVIEWER", "HUMAN", "", "fixed", True, "2027-02-04T09:00:00")
    assert exc1.value.code == "EVIDENCE-RECEIPT-REQUIRED"
    with pytest.raises(ce.CaseEngineError) as exc2:
        eng.close_case(cid, "R.MAHA-REVIEWER", "HUMAN", "EV-01", "not yet checked", False, "2027-02-04T09:00:00")
    assert exc2.value.code == "FIX-UNVERIFIED"
    res = eng.close_case(cid, "R.MAHA-REVIEWER", "HUMAN", "EV-01", "verified", True, "2027-02-04T09:05:00")
    assert res["case"]["status"] == "CLOSED" and res["case"]["closed_by"] == "R.MAHA-REVIEWER"


def test_suppression_window_holds_until_expiry_then_auto_rearms():
    eng = ce.load_morning_engine(D20)
    cid = OR["rst002"]["case_id"]
    eng.suppress_case(cid, "R.MAHA-REVIEWER", "HUMAN", "2027-02-10T10:30:00", "waiting on curve team", "2027-02-10T09:00:00")
    assert eng.cases[cid]["status"] == "SUPPRESSED"
    assert eng.evaluate_expirations("2027-02-10T10:29:59") == []
    assert eng.cases[cid]["status"] == "SUPPRESSED"
    rearmed = eng.evaluate_expirations("2027-02-10T10:30:00")
    assert len(rearmed) == 1 and rearmed[0]["case_id"] == cid
    assert eng.cases[cid]["status"] == "OPEN"
    assert eng.cases[cid]["rearm_count"] == 1
    assert "SUPPRESSION-EXPIRED-REARMED" in eng.cases[cid]["control_flags"]


def test_alert_arriving_after_expired_suppression_rearms_automatically():
    eng = ce.load_morning_engine(D20)
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    cid = OR["rst002"]["case_id"]
    eng.suppress_case(cid, "R.MAHA-REVIEWER", "HUMAN", "2027-02-10T10:00:00", "hold", "2027-02-10T09:00:00")
    later = dict(alerts[2], receipt_id="RCPT-2027-02-10-LATE", delivered_at="2027-02-10T10:01:00")
    res = eng.ingest_alert(later)
    assert res["action"] == "REARMED-AND-DEDUPED"
    assert res["case"]["status"] == "OPEN"
    assert res["case"]["notice_count"] == 2
    assert "SUPPRESSION-EXPIRED-REARMED" in res["case"]["control_flags"]


def test_invalid_suppression_windows_and_automated_suppression_rejected():
    eng = ce.load_morning_engine(D20)
    cid = OR["rst002"]["case_id"]
    with pytest.raises(ce.CaseEngineError) as exc1:
        eng.suppress_case(cid, "AUTO-BOT", "AUTOMATED", "2027-02-10T11:00:00", "hold", "2027-02-10T09:00:00")
    assert exc1.value.code == "AUTOMATED-SUPPRESSION-FORBIDDEN"
    with pytest.raises(ce.CaseEngineError) as exc2:
        eng.suppress_case(cid, "R.MAHA-REVIEWER", "HUMAN", "2027-02-10T08:00:00", "past", "2027-02-10T09:00:00")
    assert exc2.value.code == "INVALID-SUPPRESSION-WINDOW"


def test_missing_or_absent_owner_escalates_to_desk_lead():
    eng = ce.CaseEngine(D20 / "policy.json")
    r1 = eng.ingest_alert({
        "receipt_id": "RCPT-NO-OWN",
        "comparable_pair": "2027-02-10:BOND-HTM",
        "perimeter": "GROUP",
        "incident_type": "TRIAGE-REVIEW",
        "source_version": "V1",
        "consumer": "DAILY-WALK",
        "severity": "P2",
        "signed_delta": "15000",
        "delivered_at": "2027-02-10T09:00:00",
        "owner": "",
    })
    assert r1["case"]["owner"] == "IRRBB-DESK-LEAD"
    assert r1["case"]["status"] == "ESCALATED"
    assert "OWNER-ABSENT-ESCALATED" in r1["case"]["control_flags"]

    r2 = eng.ingest_alert({
        "receipt_id": "RCPT-ABS-OWN",
        "comparable_pair": "2027-02-10:MTG-FIXED",
        "perimeter": "GROUP",
        "incident_type": "TRIAGE-HARD-BLOCK",
        "source_version": "V1",
        "consumer": "DAILY-WALK",
        "severity": "P1",
        "signed_delta": "-50000",
        "delivered_at": "2027-02-10T09:05:00",
        "owner": "ABSENT-OWNER-1",
    })
    assert r2["case"]["owner"] == "IRRBB-DESK-LEAD"
    assert r2["case"]["status"] == "ESCALATED"
    assert "OWNER-ABSENT-ESCALATED" in r2["case"]["control_flags"]


def test_absent_approver_blocks_release_and_routes_to_deputy():
    eng = ce.load_morning_engine(D20)
    cid = OR["dedup_rst001"]["case_id"]
    rel = eng.request_release(cid, "IRR-ANALYST-1", "HEAD-OF-ALM", "2027-02-10T10:00:00", roster_override={"HEAD-OF-ALM": "ABSENT"})
    assert rel["blocked"] is True
    assert rel["code"] == "APPROVER-ABSENT-BLOCKED"
    assert rel["routed_to"] == "DEPUTY-HEAD-OF-ALM"
    assert eng.cases[cid]["release_status"] == "BLOCKED"
    # Wrong approver refused
    with pytest.raises(ce.CaseEngineError) as exc:
        eng.approve_release(cid, "HEAD-OF-ALM", "HUMAN", "EV-1", "2027-02-10T10:05:00")
    assert exc.value.code == "WRONG-APPROVER"
    # Deputy approves
    app = eng.approve_release(cid, "DEPUTY-HEAD-OF-ALM", "HUMAN", "EV-DEP-1", "2027-02-10T10:10:00")
    assert app["case"]["release_status"] == "RELEASED"


def test_delayed_receipt_is_attached_once_and_idempotent():
    eng = ce.load_morning_engine(D20)
    cid = OR["dedup_rst001"]["case_id"]
    r1 = eng.record_delayed_receipt(cid, "RCPT-DELAYED-99", "2027-02-03T18:36:00", "2027-02-04T08:00:00")
    r2 = eng.record_delayed_receipt(cid, "RCPT-DELAYED-99", "2027-02-03T18:36:00", "2027-02-04T08:05:00")
    assert r1["action"] == "ATTACHED" and r2["action"] == "IDEMPOTENT-NOOP"
    assert eng.cases[cid]["receipt_ids"].count("RCPT-DELAYED-99") == 1
    assert eng.cases[cid]["occurrence"] == 1


def test_investigation4_two_level_routing_preserves_local_cases_when_group_suppressed():
    eng = ce.CaseEngine(D20 / "policy.json")
    res = eng.ingest_two_level_routing(
        group_id="GRP",
        local_moves={"BANK-NORTH": "12", "BANK-SOUTH": "-12"},
        local_trigger="10",
        group_trigger="10",
        suppress_group_alert=True,
    )
    gb = res["group_bridge"]
    assert Decimal(gb["signed_delta"]) == Decimal("0")
    assert gb["alert_status"] == "suppressed"
    assert len(res["local_cases"]) == 2
    by_ent = {c["perimeter"]: c for c in res["local_cases"]}
    assert by_ent["BANK-NORTH"]["signed_delta"] == "12"
    assert by_ent["BANK-SOUTH"]["signed_delta"] == "-12"
    assert all(c["status"] == "OPEN" and c["group_bridge_ref"] == "GB-GRP" for c in res["local_cases"])


def test_inclusive_local_trigger_boundary():
    eng = ce.CaseEngine(D20 / "policy.json")
    res = eng.ingest_two_level_routing("B", {"BANK-NORTH": "10", "BANK-SOUTH": "-9.99"}, "10", "10", suppress_group_alert=True)
    assert [c["perimeter"] for c in res["local_cases"]] == ["BANK-NORTH"]


def test_crash_restart_replay_restores_exact_state_and_hash_chain(tmp_path):
    eng = ce.load_morning_engine(D20)
    cid1 = OR["dedup_rst001"]["case_id"]
    cid2 = OR["rst002"]["case_id"]
    eng.suppress_case(cid2, "R.MAHA-REVIEWER", "HUMAN", "2027-02-10T10:00:00", "hold", "2027-02-10T09:00:00")
    eng.evaluate_expirations("2027-02-10T10:00:00")
    eng.record_delayed_receipt(cid1, "RCPT-DELAYED-1", "2027-02-03T18:37:00", "2027-02-04T08:00:00")
    eng.request_release(cid1, "IRR-ANALYST-1", "HEAD-OF-ALM", "2027-02-04T08:30:00", roster_override={"HEAD-OF-ALM": "ABSENT"})
    eng.approve_release(cid1, "DEPUTY-HEAD-OF-ALM", "HUMAN", "EV-DEP-OK", "2027-02-04T08:45:00")
    eng.close_case(cid1, "R.MAHA-REVIEWER", "HUMAN", "EV-CLOSE-1", "verified", True, "2027-02-04T09:00:00")

    log_path = tmp_path / "full.jsonl"
    tip = eng.save_log(log_path)
    replayed = ce.CaseEngine.replay_log(D20 / "policy.json", log_path)
    assert replayed.last_hash == tip
    assert replayed.state_hash() == eng.state_hash()
    assert replayed.cases == eng.cases
    assert replayed.verify_invariants() == []


def test_tampered_event_log_fails_verification_and_replay(tmp_path):
    lines = (D20 / "event_log.jsonl").read_text(encoding="utf-8").splitlines()
    tampered = tmp_path / "tampered.jsonl"
    rec = json.loads(lines[2])
    rec["payload"]["alert"]["signed_delta"] = "0"
    lines[2] = json.dumps(rec, sort_keys=True, separators=(",", ":"))
    tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, issues, _ = ce.CaseEngine.verify_log(tampered)
    assert not ok and any(code == "HASH-CHAIN-BROKEN" for code, _ in issues)
    with pytest.raises(ce.CaseEngineError) as exc:
        ce.CaseEngine.replay_log(D20 / "policy.json", tampered)
    assert exc.value.code == "HASH-CHAIN-BROKEN"


def test_cli_verify_replay_ingest_route_eval_and_trace():
    p_ver = run_cli("data/ch20", "--verify")
    assert p_ver.returncode == 0 and "PASS" in p_ver.stdout
    p_rep = run_cli("data/ch20", "--replay", "event_log.jsonl", "--trace")
    assert p_rep.returncode == 0 and "replayed 6 events -> 6 cases" in p_rep.stdout
    p_ing = run_cli("data/ch20", "--ingest", "alerts.json")
    assert p_ing.returncode == 0 and "DEDUPLICATED" in p_ing.stdout
    p_rt = run_cli("data/ch20", "--route-eval", "investigation4.json")
    assert p_rt.returncode == 0 and "alert_status=suppressed" in p_rt.stdout and "BANK-NORTH" in p_rt.stdout and "BANK-SOUTH" in p_rt.stdout


def test_cli_automated_closure_exits_2_and_human_closure_exits_0():
    cid = OR["dedup_rst001"]["case_id"]
    p_bad = run_cli("data/ch20", "--close", cid, "--actor", "AUTO-BOT", "--actor-type", "AUTOMATED", "--receipt", "EV-1")
    assert p_bad.returncode == 2 and "AUTOMATED-CLOSURE-FORBIDDEN" in p_bad.stderr
    p_norec = run_cli("data/ch20", "--close", cid, "--actor", "R.MAHA-REVIEWER", "--actor-type", "HUMAN")
    assert p_norec.returncode == 2 and "EVIDENCE-RECEIPT-REQUIRED" in p_norec.stderr
    p_ok = run_cli("data/ch20", "--close", cid, "--actor", "R.MAHA-REVIEWER", "--actor-type", "HUMAN", "--receipt", "EV-SIGNED-1")
    assert p_ok.returncode == 0 and "status=CLOSED" in p_ok.stdout


def test_cli_suppress_with_expiry_check():
    cid = OR["rst002"]["case_id"]
    p = run_cli("data/ch20", "--suppress", cid, "--actor", "R.MAHA-REVIEWER", "--at", "2027-02-10T09:00:00", "--until", "2027-02-10T10:00:00", "--check-at", "2027-02-10T10:00:00")
    assert p.returncode == 0 and "re-armed 1 case(s)" in p.stdout


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch20_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH20 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", [
    "morning", "fingerprint", "repeat-alert", "recurrence", "suppression", "owner-absent",
    "approver-absent", "delayed-receipt", "restart", "human-closure", "investigation4",
    "hidden-case", "oracle", "key-answers",
])
def test_ch20_lab_probe_runs(probe):
    p = subprocess.run(
        [sys.executable, "labs/ch20_case_engine.py", probe],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0 and p.stdout.strip()
