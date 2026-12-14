"""Chapter 24 tests: operating controls (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import json
import shutil
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import controls as ctl

ROOT = Path(__file__).resolve().parents[1]
D24 = ROOT / "data" / "ch24"
CP = ctl.ControlPlane(D24)
OR = json.loads((D24 / "oracle.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ precheck & cryptographic release binding
def test_precheck_passes_cleanly_and_hashes_all_five_slots():
    pre = CP.run_precheck()
    assert pre["status"] == "PRECHECK_PASS"
    assert pre["issues"] == []
    assert set(pre["slot_hashes"]) == {"POSITIONS", "CURVES", "ASSUMPTIONS", "FX", "METHOD"}
    assert pre["slot_hashes"] == OR["slot_hashes"]
    assert pre["manifest_hash"] == OR["v1_manifest_hash"]


def test_walk_identity_and_breach_detection_exact_fraction():
    pre = CP.run_precheck()
    assert pre["opening_xts"] == F(-1850000)
    assert pre["drivers_total_xts"] == F(-600000)
    assert pre["closing_xts"] == F(-2450000)
    assert pre["residual_xts"] == F(0)
    assert pre["breach_excess_xts"] == F(450000)
    assert pre["suspected_breach"] is True


def test_clean_independent_approval_releases_pack():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre)
    assert rel["status"] == "RELEASED"
    assert rel["block_code"] is None
    assert rel["exit_code"] == 0
    assert rel["published_official_pack"] is True
    assert rel["mutated_slots"] == []
    assert rel["live_manifest_hash"] == pre["manifest_hash"]
    assert rel["exception_breach_route"] is None


def test_stale_curve_after_precheck_blocks_release_with_exit_2():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    assert rel["status"] == "BLOCKED"
    assert rel["block_code"] == "STALE-SIGN-OFF-BLOCKED"
    assert rel["exit_code"] == 2
    assert rel["published_official_pack"] is False
    assert rel["mutated_slots"] == ["CURVES"]
    assert rel["live_manifest_hash"] == OR["stale_manifest_hash"]
    assert any(code == "STALE-CURVE" for code, _ in rel["live_freshness_issues"])


def test_raise_on_block_raises_release_blocked_error():
    pre = CP.run_precheck()
    with pytest.raises(ctl.ReleaseBlockedError) as exc_info:
        CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"}, raise_on_block=True)
    assert exc_info.value.code == "STALE-SIGN-OFF-BLOCKED"
    assert exc_info.value.record["exit_code"] == 2


def test_exception_breach_route_preserved_when_release_blocked():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    exc = rel["exception_breach_route"]
    assert exc is not None
    assert exc["code"] == "EXCEPTION-BREACH-NOTIFIED"
    assert exc["provisional"] is True
    assert exc["published_official_pack"] is False
    assert exc["within_breach_cutoff"] is True
    assert exc["breach_excess_xts"] == F(450000)
    assert exc["recipient"] == "CRO-LIMIT-DESK"
    assert exc["idempotency_key"] == OR["stale_mutation"]["idempotency_key"]
    assert "PROVISIONAL" in exc["banner"]


@pytest.mark.parametrize("slot", ["POSITIONS", "CURVES", "ASSUMPTIONS", "FX", "METHOD"])
def test_mutating_any_of_the_five_input_slots_blocks_release(tmp_path, slot):
    pre = CP.run_precheck()
    src = D24 / ctl.SLOT_FILES[slot]
    dst = tmp_path / ctl.SLOT_FILES[slot]
    lines = src.read_text(encoding="utf-8").splitlines()
    parts = lines[-1].split(",")
    parts[-1] = parts[-1] + "-DRIFT"
    lines[-1] = ",".join(parts)
    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")

    rel = CP.approve_and_release(pre, live_slot_overrides={slot: dst})
    assert rel["status"] == "BLOCKED"
    assert rel["block_code"] == "STALE-SIGN-OFF-BLOCKED"
    assert rel["mutated_slots"] == [slot]
    assert rel["exit_code"] == 2


def test_canonical_hash_is_invariant_to_numeric_trailing_zeros(tmp_path):
    src = D24 / "fx.csv"
    dst = tmp_path / "fx_reformatted.csv"
    # 1.0000 -> 1, 0.8250 -> 0.825, 0.9100 -> 0.91 (mathematically identical)
    dst.write_text(
        "pair,rate,published_at,version_id\n"
        "EUR/XTS,0.91,2027-03-15T14:00:00,FX-20270315-1400\n"
        "USD/XTS,0.825,2027-03-15T14:00:00,FX-20270315-1400\n"
        "XTS/XTS,1,2027-03-15T14:00:00,FX-20270315-1400\n",
        encoding="utf-8",
    )
    assert ctl.hash_csv_slot(src) == ctl.hash_csv_slot(dst)


def test_stale_curve_at_precheck_fails_precheck_and_blocks_approval():
    pre = CP.run_precheck(slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    assert pre["status"] == "PRECHECK_FAIL"
    assert any(code == "STALE-CURVE" for code, _ in pre["issues"])
    rel = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    assert rel["block_code"] == "PRECHECK-FAILED"
    assert rel["exit_code"] == 2


def test_cutoff_missed_blocks_release_while_still_routing_breach():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, approval_time="2027-03-15T15:05:00")
    assert rel["status"] == "BLOCKED"
    assert rel["block_code"] == "CUTOFF-MISSED"
    assert rel["within_alco_cutoff"] is False
    assert rel["exception_breach_route"]["within_breach_cutoff"] is True


# ------------------------------------------------------------------ idempotent escalation delivery
def test_lost_ack_idempotent_retry_retains_exactly_one_logical_escalation():
    pre = CP.run_precheck()
    stale = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    esc = ctl.deliver_escalation(stale["exception_breach_route"], lost_ack_attempts=(1,), idempotent=True)
    assert esc["attempts"] == 2
    assert esc["logical_escalation_count"] == 1
    assert esc["exactly_one_retained"] is True
    assert esc["ack_confirmed"] is True
    assert esc["final_status"] == "DELIVERED-CONFIRMED"
    assert esc["attempt_trace"][0]["receiver_status"] == "COMMITTED"
    assert esc["attempt_trace"][0]["ack_lost_in_transit"] is True
    assert esc["attempt_trace"][1]["receiver_status"] == "DUPLICATE-ACK-OK"
    assert esc["attempt_trace"][1]["deduplicated"] is True


def test_lost_ack_two_consecutive_drops_still_retains_exactly_one():
    incident = {
        "business_date": "2027-03-15",
        "pack_id": "PACK-2027-03-15",
        "breach_type": "EVE_LIMIT_BREACH",
        "incident_id": "INC-001",
    }
    esc = ctl.deliver_escalation(incident, lost_ack_attempts=(1, 2), idempotent=True, max_retries=3)
    assert esc["attempts"] == 3
    assert esc["logical_escalation_count"] == 1
    assert esc["exactly_one_retained"] is True
    assert esc["ack_confirmed"] is True


def test_naive_non_idempotent_retry_creates_duplicate_escalations():
    pre = CP.run_precheck()
    stale = CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
    esc = ctl.deliver_escalation(stale["exception_breach_route"], lost_ack_attempts=(1,), idempotent=False)
    assert esc["attempts"] == 2
    assert esc["logical_escalation_count"] == 2
    assert esc["exactly_one_retained"] is False


def test_deliver_escalation_invalid_max_retries_raises():
    with pytest.raises(ctl.ControlError):
        ctl.deliver_escalation({"business_date": "2027-03-15", "pack_id": "P", "breach_type": "B"}, max_retries=0)


# ------------------------------------------------------------------ segregation of duties & role changes
def test_self_approval_after_midday_role_cover_blocked_as_sod_violation():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, approver_id="A.PATEL")
    assert rel["status"] == "BLOCKED"
    assert rel["block_code"] == "SOD-VIOLATION"
    assert rel["exit_code"] == 2
    assert "SOD-VIOLATION" in rel["sod"]["codes"]


def test_revoked_approver_blocked_as_authority_revoked():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, approver_id="R.GOMEZ")
    assert rel["status"] == "BLOCKED"
    assert rel["block_code"] == "AUTHORITY-REVOKED"
    assert rel["exit_code"] == 2


def test_unauthorized_role_blocked():
    pre = CP.run_precheck()
    rel = CP.approve_and_release(pre, approver_id="S.OKAFOR")
    assert rel["status"] == "BLOCKED"
    assert rel["block_code"] == "APPROVER-UNAUTHORIZED"
    assert rel["exit_code"] == 2


def test_independent_approver_passes_sod_check():
    sod = CP.check_sod_and_authority("A.PATEL", "M.CHEN", at="2027-03-15T14:45:00")
    assert sod["ok"] is True
    assert sod["active_approver_roles"] == ["ALM_DESK_APPROVER"]


# ------------------------------------------------------------------ dependency failure & deterministic fallback
def test_dependency_fallback_and_hard_stop():
    deps = {d["dependency_id"]: d for d in CP.evaluate_dependencies()}
    assert deps["BEHAVIOUR_ENGINE"]["action"] == "NORMAL_LIVE"
    assert deps["BEHAVIOUR_ENGINE"]["blocked"] is False

    assert deps["MARKET_CURVE_FEED"]["action"] == "DETERMINISTIC_FALLBACK"
    assert deps["MARKET_CURVE_FEED"]["code"] == "FALLBACK-ACTIVE"
    assert deps["MARKET_CURVE_FEED"]["provisional"] is True
    assert "FALLBACK-ACTIVE" in deps["MARKET_CURVE_FEED"]["banner"]
    assert deps["MARKET_CURVE_FEED"]["blocked"] is False

    assert deps["LEGACY_CURVE_BACKUP"]["action"] == "HARD_STOP"
    assert deps["LEGACY_CURVE_BACKUP"]["code"] == "DEPENDENCY-HARD-STOP"
    assert deps["LEGACY_CURVE_BACKUP"]["blocked"] is True


# ------------------------------------------------------------------ crash recovery log
def test_crash_recovery_proves_exact_delivered_version_and_hash():
    rec = CP.reconcile_recovery_log()
    assert rec["total_events"] == 13
    assert rec["all_hash_chains_intact"] is True
    assert rec["aborted_versions"] == ["REL-2027-03-15-v1"]
    head_15 = rec["latest_delivered_by_pack"]["PACK-2027-03-15"]
    assert head_15["release_version"] == "REL-2027-03-15-v2"
    assert head_15["receiver_receipt_id"] == "RCPT-20270315-002"
    live_v2 = CP.run_precheck(release_version="REL-2027-03-15-v2")["manifest_hash"]
    assert head_15["manifest_hash"] == live_v2


def test_crash_recovery_detects_hash_chain_conflict():
    rows = [dict(r) for r in CP.recovery_rows]
    rows[-1]["manifest_hash"] = "0" * 64
    rec = CP.reconcile_recovery_log(rows)
    assert rec["all_hash_chains_intact"] is False


# ------------------------------------------------------------------ RCSA & process-change stale-evidence detector
def test_rcsa_exact_totals_and_stale_evidence_detector():
    rcsa = CP.evaluate_rcsa()
    assert rcsa["control_count"] == 8
    assert rcsa["stale_controls"] == ["CTRL-04", "CTRL-06"]
    assert rcsa["total_inherent_xts"] == F(5600000)
    assert rcsa["total_nominal_residual_xts"] == F(1150000)
    assert rcsa["total_adjusted_residual_xts"] == F(2100000)
    assert rcsa["total_stale_exposure_gap_xts"] == F(950000)
    assert rcsa["by_control_type"]["PREVENTIVE"]["count"] == 4
    assert rcsa["by_control_type"]["DETECTIVE"]["count"] == 3
    assert rcsa["by_control_type"]["CORRECTIVE"]["count"] == 1


def test_rcsa_re_evidencing_stale_control_eliminates_gap():
    rows = [dict(r) for r in CP.rcsa_rows]
    for r in rows:
        if r["control_id"] in ("CTRL-04", "CTRL-06"):
            r["evidence_date"] = "2027-03-14"
    rcsa = CP.evaluate_rcsa(rows)
    assert rcsa["stale_controls"] == []
    assert rcsa["total_stale_exposure_gap_xts"] == F(0)
    assert rcsa["total_adjusted_residual_xts"] == rcsa["total_nominal_residual_xts"]


# ------------------------------------------------------------------ SR 26-2 (April 2026, footnote 3) governance
def test_sr26_2_governance_classification_clean():
    gov = CP.classify_governance()
    assert gov["clean"] is True
    assert gov["component_count"] == 10
    assert gov["in_sr_26_2_count"] == 3
    assert gov["excluded_footnote_3_count"] == 2
    assert gov["counts_by_category"] == {
        "TRADITIONAL_QUANT_MODEL": 3,
        "DETERMINISTIC_WORKFLOW": 3,
        "END_USER_TOOL": 2,
        "GENERATIVE_OR_AGENTIC_ASSISTANT": 2,
    }


def test_sr26_2_flags_assistant_with_approval_or_calc_authority():
    rows = [dict(r) for r in CP.gov_rows]
    for r in rows:
        if r["component_id"] == "COMP-09":
            r["can_approve_release"] = "Y"
    gov = CP.classify_governance(rows)
    assert gov["clean"] is False
    assert any(code == "ASSISTANT-AUTHORITY-VIOLATION" for _, code, _ in gov["violations"])


def test_sr26_2_flags_model_misclassified_as_euc():
    rows = [dict(r) for r in CP.gov_rows]
    for r in rows:
        if r["component_id"] == "COMP-07":
            r["computes_authoritative_numbers"] = "Y"
    gov = CP.classify_governance(rows)
    assert gov["clean"] is False
    assert any(code == "MODEL-MISCLASSIFIED-AS-EUC" for _, code, _ in gov["violations"])


# ------------------------------------------------------------------ CLI, labs, and oracle integration
def test_cli_flags_and_exit_codes(capsys):
    assert ctl.main([str(D24), "--precheck"]) == 0
    assert "PRECHECK_PASS" in capsys.readouterr().out

    assert ctl.main([str(D24), "--stale-mutation"]) == 2
    out = capsys.readouterr().out
    assert "STALE-SIGN-OFF-BLOCKED" in out
    assert "EXCEPTION-BREACH-NOTIFIED" in out

    assert ctl.main([str(D24), "--lost-ack"]) == 0
    assert "logical_count=1" in capsys.readouterr().out

    assert ctl.main([str(D24), "--role-change"]) == 2
    out = capsys.readouterr().out
    assert "SOD-VIOLATION" in out
    assert "AUTHORITY-REVOKED" in out

    assert ctl.main([str(D24), "--dependency-fail", "--recovery", "--rcsa", "--governance"]) == 0
    out = capsys.readouterr().out
    assert "DEPENDENCY-HARD-STOP" in out
    assert "REL-2027-03-15-v2" in out
    assert "CTRL-04, CTRL-06" in out
    assert "SR 26-2 in-scope=3" in out


def test_all_ch24_lab_probes_run_cleanly():
    probes = [
        "precheck",
        "stale-after-precheck",
        "exception-breach",
        "lost-ack",
        "role-change",
        "dependency-fail",
        "recovery-log",
        "rcsa",
        "process-change",
        "governance-sr26-2",
        "oracle",
        "key-answers",
    ]
    for p in probes:
        r = subprocess.run(
            [sys.executable, str(ROOT / "labs" / "ch24_controls.py"), p],
            cwd=str(ROOT),
            env={"PYTHONPATH": str(ROOT / "src")},
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, f"probe {p} failed: {r.stderr}"
        assert r.stdout.strip(), f"probe {p} produced empty output"


def test_ch24_oracle_script_passes():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch24_oracle.py"), "--check"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "CH24 ORACLE CHECK: PASS" in r.stdout
