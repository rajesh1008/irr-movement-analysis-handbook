"""Unit tests for Chapter 29: incident reconstruction (src/irr_walk/incident_recon.py)."""
from __future__ import annotations

import copy
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import incident_recon as ir

ROOT = Path(__file__).resolve().parents[1]
D29 = ROOT / "data" / "ch29"


@pytest.fixture
def eng() -> ir.IncidentRecon:
    return ir.IncidentRecon(D29)


def test_late_quote_timing_and_magnitude(eng: ir.IncidentRecon):
    q = eng.late_quote_summary("QT-LATE-5Y")
    assert q["is_late"] is True
    assert q["arrival_time"] == "2027-02-11T19:45:00"
    assert q["cutoff_time"] == "2027-02-11T18:00:00"
    assert q["minutes_after_cutoff"] == 105
    assert q["original_rate"] == F("0.0410")
    assert q["revised_rate"] == F("0.0435")
    assert q["rate_delta_bp"] == F(25)


def test_timeline_ordered_and_cutoff_annotated(eng: ir.IncidentRecon):
    tl = eng.timeline()
    timestamps = [e["timestamp"] for e in tl]
    assert timestamps == sorted(timestamps)
    late_ev = [e for e in tl if e["kind"] == "LATE_QUOTE_ARRIVED"]
    assert len(late_ev) == 1
    assert late_ev[0]["after_cutoff"] is True
    assert late_ev[0]["minutes_from_cutoff"] == 105


def test_dag_dependent_and_unaffected_outputs(eng: ir.IncidentRecon):
    assert eng.dependent_outputs("QT-LATE-5Y") == [
        "ALCO-PACK-20270211",
        "REG-RET-20270211",
    ]
    assert eng.unaffected_outputs("QT-LATE-5Y") == ["SUB-SOUTH-LOCAL-20270211"]


def test_dag_paths_exist_only_for_dependent_outputs(eng: ir.IncidentRecon):
    assert eng.dependency_paths("QT-LATE-5Y", "ALCO-PACK-20270211") == [
        ["QT-LATE-5Y", "CRV-XTS-20270211", "BOOK-NORTH-XTS", "GROUP-CONSOL-20270211", "ALCO-PACK-20270211"]
    ]
    assert eng.dependency_paths("QT-LATE-5Y", "REG-RET-20270211") == [
        ["QT-LATE-5Y", "CRV-XTS-20270211", "BOOK-NORTH-XTS", "REG-RET-20270211"]
    ]
    assert eng.dependency_paths("QT-LATE-5Y", "SUB-SOUTH-LOCAL-20270211") == []


def test_exact_valuation_and_restated_number_trace(eng: ir.IncidentRecon):
    tr = eng.trace_restated_number("QT-LATE-5Y")
    by_out = {o["output_id"]: o for o in tr["outputs"]}
    # Both dependent outputs carry the exact same XTS EV_SENS delta
    assert by_out["ALCO-PACK-20270211"]["delta"] == by_out["REG-RET-20270211"]["delta"]
    assert by_out["ALCO-PACK-20270211"]["delta"] > F(0)
    assert ir.fmt(by_out["ALCO-PACK-20270211"]["delta"], 2) == "295.07"
    assert by_out["ALCO-PACK-20270211"]["material"] is True
    assert by_out["REG-RET-20270211"]["material"] is True
    # Unaffected neighbour has exact zero delta
    assert by_out["SUB-SOUTH-LOCAL-20270211"]["delta"] == F(0)
    assert by_out["SUB-SOUTH-LOCAL-20270211"]["requires_reissue"] is False


def test_freeze_historical_views_creates_verifiable_sha256_digests(eng: ir.IncidentRecon):
    frozen = eng.freeze_v1()
    assert frozen["status"] == "FROZEN"
    assert len(frozen["freeze_seal_sha256"]) == 64
    assert set(frozen["snapshots"].keys()) == {
        "ALCO-PACK-20270211",
        "REG-RET-20270211",
        "SUB-SOUTH-LOCAL-20270211",
    }
    ok, errs = ir.verify_frozen_archive(frozen)
    assert ok is True
    assert errs == []


def test_tampered_frozen_archive_detected(eng: ir.IncidentRecon):
    frozen = eng.freeze_v1()
    tampered = copy.deepcopy(frozen)
    tampered["snapshots"]["ALCO-PACK-20270211"]["value"] += F(1)
    ok, errs = ir.verify_frozen_archive(tampered)
    assert ok is False
    assert any("ARCHIVE-TAMPERED" in e for e in errs)


def test_reissue_without_freeze_raises_unfrozen_history_rejected(eng: ir.IncidentRecon):
    repaired = eng.repair_reissue_register(eng.broken_register)
    with pytest.raises(ir.UnfrozenHistoryError) as exc_info:
        eng.execute_reissue(repaired, frozen_archive=None)
    assert exc_info.value.code == "UNFROZEN-HISTORY-REJECTED"


def test_reissue_with_tampered_freeze_rejected(eng: ir.IncidentRecon):
    frozen = eng.freeze_v1()
    frozen["snapshots"]["REG-RET-20270211"]["recipients"] = ("ATTACKER",)
    repaired = eng.repair_reissue_register(eng.broken_register)
    with pytest.raises(ir.UnfrozenHistoryError) as exc_info:
        eng.execute_reissue(repaired, frozen_archive=frozen)
    assert exc_info.value.code == "UNFROZEN-HISTORY-REJECTED"


def test_change_classification_three_categories(eng: ir.IncidentRecon):
    cls = {c["change_id"]: c for c in eng.classify_all_changes()}
    assert cls["CHG-01"]["category"] == ir.CORRECTED_OBSERVATION
    assert cls["CHG-01"]["requires_economic_restatement"] is True
    assert cls["CHG-02"]["category"] == ir.ECONOMIC_CHANGE
    assert cls["CHG-02"]["requires_economic_restatement"] is False
    assert cls["CHG-03"]["category"] == ir.PRESENTATION_ONLY
    assert cls["CHG-03"]["requires_economic_restatement"] is False


def test_presentation_only_cannot_trigger_economic_restatement(eng: ir.IncidentRecon):
    pres_change = [c for c in eng.changes if c["change_id"] == "CHG-03"][0]
    with pytest.raises(ir.PresentationRestatementError) as exc_info:
        ir.guard_economic_restatement(pres_change)
    assert exc_info.value.code == "PRESENTATION-RESTATEMENT-BLOCKED"

    # Also blocked inside execute_reissue
    frozen = eng.freeze_v1()
    repaired = eng.repair_reissue_register(eng.broken_register)
    with pytest.raises(ir.PresentationRestatementError):
        eng.execute_reissue(repaired, frozen_archive=frozen, change=pres_change)


def test_economic_change_cannot_trigger_historical_restatement(eng: ir.IncidentRecon):
    econ_change = [c for c in eng.changes if c["change_id"] == "CHG-02"][0]
    with pytest.raises(ir.IncidentReconError) as exc_info:
        ir.guard_economic_restatement(econ_change)
    assert exc_info.value.code == "ECONOMIC-CHANGE-NOT-RESTATEMENT"


def test_broken_register_detects_missing_dependent_reissue(eng: ir.IncidentRecon):
    audit = eng.audit_reissue_register(eng.broken_register)
    assert audit["signoff_allowed"] is False
    assert audit["missing_dependent"] == ["REG-RET-20270211"]
    assert any(i["code"] == "MISSING-DEPENDENT-REISSUE" and i["output_id"] == "REG-RET-20270211" for i in audit["issues"])


def test_spurious_reissue_of_unaffected_neighbour_blocked(eng: ir.IncidentRecon):
    bad = copy.deepcopy(eng.repair_reissue_register(eng.broken_register))
    for e in bad["entries"]:
        if e["output_id"] == "SUB-SOUTH-LOCAL-20270211":
            e["action"] = "REISSUE"
    audit = eng.audit_reissue_register(bad)
    assert audit["signoff_allowed"] is False
    assert audit["spurious_unaffected"] == ["SUB-SOUTH-LOCAL-20270211"]
    assert any(i["code"] == "SPURIOUS-UNAFFECTED-REISSUE" for i in audit["issues"])


def test_repaired_register_passes_audit_and_reissues_only_dependents(eng: ir.IncidentRecon):
    repaired = eng.repair_reissue_register(eng.broken_register)
    audit = eng.audit_reissue_register(repaired)
    assert audit["signoff_allowed"] is True
    assert audit["issues"] == []

    frozen = eng.freeze_v1()
    res = eng.execute_reissue(repaired, frozen_archive=frozen, change=eng.changes[0])
    assert res["status"] == "REISSUED"
    assert [r["output_id"] for r in res["reissued"]] == ["ALCO-PACK-20270211", "REG-RET-20270211"]
    assert [u["output_id"] for u in res["untouched"]] == ["SUB-SOUTH-LOCAL-20270211"]
    assert res["untouched"][0]["sha256"] == frozen["snapshots"]["SUB-SOUTH-LOCAL-20270211"]["sha256"]
    assert res["untouched"][0]["delta_vs_v1"] == F(0)


def test_broken_register_blocked_by_execute_reissue(eng: ir.IncidentRecon):
    frozen = eng.freeze_v1()
    with pytest.raises(ir.RegisterAuditError) as exc_info:
        eng.execute_reissue(eng.broken_register, frozen_archive=frozen)
    assert exc_info.value.code == "MISSING-DEPENDENT-REISSUE"


def test_rollback_survival_preserves_recipients_and_archive_hashes(eng: ir.IncidentRecon):
    frozen = eng.freeze_v1()
    rb = eng.simulate_rollback(frozen)
    assert rb["freeze_seal_intact"] is True
    assert rb["archive_hashes_intact"] is True
    assert rb["recipients_intact"] is True
    assert rb["active_matches_frozen_v1"] is True
    assert rb["pre_freeze_seal_sha256"] == rb["post_freeze_seal_sha256"]
    assert rb["recipient_lists"] == {
        "ALCO-PACK-20270211": ["ALCO-CHAIR", "TREASURY-HEAD", "CRO-OFFICE"],
        "REG-RET-20270211": ["PRUDENTIAL-SUPERVISOR", "REG-REPORTING-LEAD"],
        "SUB-SOUTH-LOCAL-20270211": ["SOUTH-LOCAL-ALCO", "SOUTH-CFO"],
    }
    assert len(rb["faulty_reissues"]) == 2
    assert all(f["status"] == "ROLLED_BACK" for f in rb["faulty_reissues"])


def test_rollback_without_freeze_rejected(eng: ir.IncidentRecon):
    with pytest.raises(ir.UnfrozenHistoryError) as exc_info:
        eng.simulate_rollback(frozen_archive=None)
    assert exc_info.value.code == "UNFROZEN-HISTORY-REJECTED"


def test_cli_reissue_without_freeze_exits_2(capsys):
    rc = ir.main([str(D29), "--reissue"])
    out = capsys.readouterr().out
    assert rc == 2
    assert "UNFROZEN-HISTORY-REJECTED" in out


def test_cli_audit_broken_register_exits_2_and_repair_exits_0(capsys):
    rc_bad = ir.main([str(D29), "--audit-register"])
    out_bad = capsys.readouterr().out
    assert rc_bad == 2
    assert "MISSING-DEPENDENT-REISSUE" in out_bad

    rc_ok = ir.main([str(D29), "--repair", "--audit-register"])
    out_ok = capsys.readouterr().out
    assert rc_ok == 0
    assert "signoff_allowed=True" in out_ok


def test_cli_full_workflow_flags(capsys):
    rc = ir.main([
        str(D29),
        "--timeline",
        "--freeze",
        "--classify",
        "--repair",
        "--audit-register",
        "--trace-number",
        "--reissue",
        "--rollback",
    ])
    out = capsys.readouterr().out
    assert rc == 0
    assert "INCIDENT TIMELINE" in out
    assert "HISTORICAL FREEZE" in out
    assert "CHANGE CLASSIFICATION" in out
    assert "NUMBER TRACE" in out
    assert "REISSUE EXECUTED" in out
    assert "ROLLBACK VERIFICATION" in out


def test_ch29_oracle_check_passes():
    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch29_oracle.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "CH29 ORACLE CHECK: PASS" in res.stdout


@pytest.mark.parametrize(
    "probe",
    [
        "timeline",
        "dag",
        "freeze",
        "classify",
        "broken-register",
        "repaired-register",
        "unaffected-neighbour",
        "rollback",
        "acceptance",
        "oracle",
        "key-answers",
    ],
)
def test_ch29_lab_probes_succeed(probe: str):
    res = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch29_incident.py"), probe],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"probe {probe} failed: {res.stdout}\n{res.stderr}"
    assert res.stdout.strip() != ""
