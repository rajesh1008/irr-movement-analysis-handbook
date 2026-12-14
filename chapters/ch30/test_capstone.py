"""Unit tests for Chapter 30: capstone daily walk (src/irr_walk/capstone.py)."""
from __future__ import annotations

import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import capstone as cap

ROOT = Path(__file__).resolve().parents[1]
D30 = ROOT / "data" / "ch30"


@pytest.fixture
def eng() -> cap.CapstoneEngine:
    return cap.CapstoneEngine(D30)


@pytest.fixture
def pack(eng: cap.CapstoneEngine) -> dict:
    return eng.build_pack()


def test_pack_metadata_dates_currencies_perimeters(pack: dict):
    assert pack["open_date"] == "2027-03-04"
    assert pack["close_date"] == "2027-03-05"
    assert pack["reporting_currency"] == "XTS"
    assert pack["currencies"] == ["XTS", "XTR"]
    assert pack["perimeters"] == ["BANK-NORTH", "BANK-SOUTH", "GROUP"]
    assert len(pack["signature_sha256"]) == 64
    assert len(pack["snapshot_vintage_hash"]) == 64


def test_curve_revision_xts_v2_supersedes_v1(eng: cap.CapstoneEngine, pack: dict):
    rev = pack["ledger"]["xts_curve_revision"]
    assert rev["from"] == "CRV-XTS-20270305v1"
    assert rev["to"] == "CRV-XTS-20270305v2"
    assert rev["supersedes"] == "CRV-XTS-20270305v1"
    # Curve revision has non-zero exact impact on BOTH horizons
    assert pack["ledger"]["metrics"]["EARN_SENS_12M"]["GROUP"]["steps_by_name"]["CURVE_REVISION_XTS"] == F(-168)
    assert pack["ledger"]["metrics"]["EV_SENS"]["GROUP"]["steps_by_name"]["CURVE_REVISION_XTS"] != F(0)


def test_exact_bridge_tie_out_all_metrics_and_perimeters(pack: dict):
    for m in cap.METRICS:
        for per in cap.ALL_PERIMETERS:
            row = pack["ledger"]["metrics"][m][per]
            assert row["exact_tie_out"] is True
            recomputed = row["opening"] + row["explained_total"] + row["unexplained"]
            assert recomputed == row["closing"]
            assert row["closing"] - row["opening"] == row["observed_total_move"]


def test_group_equals_sum_of_local_entities_every_step(pack: dict):
    for m in cap.METRICS:
        n = pack["ledger"]["metrics"][m]["BANK-NORTH"]
        s = pack["ledger"]["metrics"][m]["BANK-SOUTH"]
        g = pack["ledger"]["metrics"][m]["GROUP"]
        assert n["opening"] + s["opening"] == g["opening"]
        assert n["closing"] + s["closing"] == g["closing"]
        assert n["unexplained"] + s["unexplained"] == g["unexplained"]
        for step_name in g["steps_by_name"]:
            assert n["steps_by_name"][step_name] + s["steps_by_name"][step_name] == g["steps_by_name"][step_name]


def test_entity_product_transfer_reconciles_to_exact_zero_at_group(pack: dict):
    tfr = pack["transfer_reconciliation"]
    assert tfr["position_id"] == "LN-TFR-01"
    assert tfr["from_entity"] == "BANK-NORTH"
    assert tfr["to_entity"] == "BANK-SOUTH"
    ev_tfr = tfr["by_metric"]["EV_SENS"]
    assert ev_tfr["BANK-NORTH"] > F(15000)
    assert ev_tfr["BANK-SOUTH"] == -ev_tfr["BANK-NORTH"]
    assert ev_tfr["GROUP"] == F(0)
    assert ev_tfr["nets_to_zero"] is True
    assert tfr["by_metric"]["EARN_SENS_12M"]["nets_to_zero"] is True


def test_floor_nonlinearity_binds_at_250bp_on_both_dates(pack: dict):
    fl = pack["floor_analysis"]
    assert fl["position_id"] == "DEP-FLOOR-01"
    assert fl["floor_rate"] == F("0.0250")
    assert fl["beta"] == F("0.35")
    d_open = fl["dates"]["open"]
    d_close = fl["dates"]["close_v2"]
    assert d_open["floor_binds_base"] is True
    assert d_open["floor_binds_shock"] is False
    assert d_close["floor_binds_base"] is True
    assert d_close["floor_binds_shock"] is False
    # Exact nonlinear EARN difference vs linear pass-through
    assert d_open["earn_floored"] == F(-1260)
    assert d_open["earn_linear"] == F(-1680)
    assert d_open["earn_nonlinearity"] == F(420)
    assert d_close["earn_floored"] == F(-1512)
    assert d_close["earn_linear"] == F(-1680)
    assert d_close["earn_nonlinearity"] == F(168)
    # Curve move impacts floored EARN by -252 while naive linear shows 0
    assert fl["curve_move_earn_floored"] == F(-252)
    assert fl["curve_move_earn_linear"] == F(0)


def test_quiet_group_headline_hides_opposing_local_breaches(pack: dict):
    rt = pack["routing"]
    for m in cap.METRICS:
        mr = rt["by_metric"][m]
        assert mr["group_headline_routing"] == cap.ROUTING_ROUTINE
        assert mr["quiet_group_hiding_local_breaches"] is True
        assert mr["local_routing"]["BANK-NORTH"]["routing"] == cap.ROUTING_ESCALATE
        assert mr["local_routing"]["BANK-SOUTH"]["routing"] == cap.ROUTING_ESCALATE
        assert mr["local_routing"]["BANK-NORTH"]["investigation_open"] is True
        assert mr["local_routing"]["BANK-SOUTH"]["investigation_open"] is True
        # Opposing signs
        assert mr["local_routing"]["BANK-NORTH"]["observed_move"] > F(0)
        assert mr["local_routing"]["BANK-SOUTH"]["observed_move"] < F(0)


def test_open_material_residual_forces_hold_causal_closure(pack: dict):
    assert pack["disposition"] == cap.DISPOSITION_HOLD_CAUSAL_CLOSURE
    assert pack["causal_closure_withheld"] is True
    res = pack["residuals"]
    assert res["disposition"] == cap.DISPOSITION_HOLD_CAUSAL_CLOSURE
    assert res["open_material_count"] >= 2
    by_key = {(e["metric"], e["perimeter"]): e for e in res["entries"]}
    assert by_key[("EARN_SENS_12M", "GROUP")]["signed_amount"] == F(-180)
    assert by_key[("EARN_SENS_12M", "GROUP")]["status"] == "OPEN_MATERIAL"
    assert by_key[("EARN_SENS_12M", "GROUP")]["exceeds_escalation"] is True
    assert by_key[("EARN_SENS_12M", "GROUP")]["owner"] == "ALCO-WALK-LEAD"
    assert by_key[("EV_SENS", "GROUP")]["signed_amount"] == F(-680)
    assert by_key[("EV_SENS", "GROUP")]["status"] == "OPEN_MATERIAL"
    assert by_key[("EV_SENS", "GROUP")]["exceeds_escalation"] is True


def test_two_level_routing_covers_escalate_hold_and_routine(pack: dict):
    rt = pack["routing"]
    assert set(rt["dispositions_observed"]) == {
        cap.ROUTING_ESCALATE,
        cap.ROUTING_HOLD,
        cap.ROUTING_ROUTINE,
    }
    assert rt["pack_disposition"] == cap.DISPOSITION_HOLD_CAUSAL_CLOSURE
    for m in cap.METRICS:
        assert rt["by_metric"][m]["residual_routing"] == cap.ROUTING_HOLD


def test_independent_benchmark_repricer_matches_production_exact(pack: dict):
    bm = pack["benchmark"]
    assert bm["all_within_tolerance"] is True
    assert bm["exact_zero_diff"] is True
    assert bm["max_abs_diff"] == F(0)
    assert len(bm["comparisons"]) == 6
    assert all(c["diff_open"] == F(0) and c["diff_close"] == F(0) for c in bm["comparisons"])


def test_independent_benchmark_repricer_direct_invocation():
    bench = cap.independent_benchmark_reprice(D30)
    assert bench["open_values"]["EARN_SENS_12M"]["GROUP"] == F(2550)
    assert bench["close_values"]["EARN_SENS_12M"]["GROUP"] == F("2475.5")
    bench_b55 = cap.independent_benchmark_reprice(D30, beta_override="0.55")
    assert bench_b55["open_values"]["EARN_SENS_12M"]["GROUP"] == F(1170)
    assert bench_b55["close_values"]["EARN_SENS_12M"]["GROUP"] == F("1347.5")


def test_fx_translation_nonzero_on_south_and_group_zero_on_north(pack: dict):
    for m in cap.METRICS:
        assert pack["ledger"]["metrics"][m]["BANK-NORTH"]["steps_by_name"]["FX_TRANSLATION"] == F(0)
        assert pack["ledger"]["metrics"][m]["BANK-SOUTH"]["steps_by_name"]["FX_TRANSLATION"] != F(0)
        assert (
            pack["ledger"]["metrics"][m]["BANK-SOUTH"]["steps_by_name"]["FX_TRANSLATION"]
            == pack["ledger"]["metrics"][m]["GROUP"]["steps_by_name"]["FX_TRANSLATION"]
        )
    assert pack["ledger"]["metrics"]["EARN_SENS_12M"]["GROUP"]["steps_by_name"]["FX_TRANSLATION"] == F("27.5")


def test_vary_beta_055_recomputes_both_horizons_and_produces_diff(eng: cap.CapstoneEngine):
    vb = eng.vary_deposit_beta("0.55")
    assert vb["original_beta"] == F("0.35")
    assert vb["revised_beta"] == F("0.55")
    # At beta=0.55, the 2.50% floor releases on both dates!
    assert vb["floor_binds_open_orig"] is True
    assert vb["floor_binds_open_revised"] is False
    assert vb["floor_binds_close_orig"] is True
    assert vb["floor_binds_close_revised"] is False
    # Exact EARN diffs
    d_earn = vb["diff_by_metric"]["EARN_SENS_12M"]
    assert d_earn["group_opening_diff"] == F(-1380)
    assert d_earn["group_closing_diff"] == F(-1128)
    assert d_earn["group_move_diff"] == F(252)
    # EV also shifts significantly
    d_ev = vb["diff_by_metric"]["EV_SENS"]
    assert d_ev["group_opening_diff"] < F(-3500)
    assert d_ev["group_move_diff"] > F(700)
    # Signed revised pack differs from original signature
    assert vb["revised_signature_sha256"] != vb["original_signature_sha256"]
    assert vb["revised_pack"]["supersedes"] == vb["original_pack_id"]
    assert vb["revised_disposition"] == cap.DISPOSITION_HOLD_CAUSAL_CLOSURE


def test_post_approval_vintage_change_blocks_release_and_preserves_decision(eng: cap.CapstoneEngine):
    pv = eng.simulate_post_approval_vintage_change()
    assert pv["error_code"] == "VINTAGE-CHANGED-POST-APPROVAL"
    assert pv["release_allowed"] is False
    assert pv["blocked_draft_pack_id"] == "CAP-20270305-P1"
    assert pv["new_evidence_pack_id"] == "CAP-20270305-P2"
    assert pv["new_evidence_pack_supersedes"] == "CAP-20270305-P1"
    assert pv["approved_vintage_hash"] != pv["current_vintage_hash"]
    assert pv["original_decision_intact"] is True
    assert pv["original_decision_sha256"] == pv["original_decision_recomputed_sha256"]


def test_release_draft_raises_on_vintage_drift_and_succeeds_when_unchanged(eng: cap.CapstoneEngine):
    pv = eng.simulate_post_approval_vintage_change()
    dec = pv["original_approved_decision"]
    # Unchanged vintage passes
    ok = eng.release_draft(dec, dec["snapshot_vintage_hash"])
    assert ok["release_allowed"] is True
    # Changed vintage raises VintageChangedPostApprovalError
    with pytest.raises(cap.VintageChangedPostApprovalError) as exc_info:
        eng.release_draft(dec, pv["current_vintage_hash"])
    assert exc_info.value.code == "VINTAGE-CHANGED-POST-APPROVAL"
    assert exc_info.value.audit_record["new_evidence_pack_id"] == "CAP-20270305-P2"


def test_cli_vintage_after_approval_exits_2(capsys):
    rc = cap.main([str(D30), "--vintage-after-approval"])
    out = capsys.readouterr().out
    assert rc == 2
    assert "VINTAGE-CHANGED-POST-APPROVAL" in out
    assert "CAP-20270305-P2" in out
    assert "original_decision_intact=True" in out


def test_cli_all_standard_flags(capsys):
    rc = cap.main([
        str(D30),
        "--pack",
        "--benchmark",
        "--ledger",
        "--residuals",
        "--routing",
        "--vary-beta",
        "0.55",
        "--defence",
    ])
    out = capsys.readouterr().out
    assert rc == 0
    assert "HOLD_CAUSAL_CLOSURE" in out
    assert "BENCHMARK REPRICE" in out
    assert "exact_zero_diff=True" in out
    assert "SIGNED DRIVER LEDGER" in out
    assert "RESIDUAL REGISTER" in out
    assert "TWO-LEVEL ROUTING" in out
    assert "MID-DEFENCE BETA SHIFT" in out
    assert "EXAMINER DEFENCE SUMMARY" in out


def test_ch30_oracle_check_passes():
    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch30_oracle.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "CH30 ORACLE CHECK: PASS" in res.stdout


@pytest.mark.parametrize(
    "probe",
    [
        "cold-intake",
        "benchmark-reprice",
        "dual-metric",
        "transfer-reconcile",
        "floor-nonlinearity",
        "quiet-group",
        "residual-hold",
        "vary-beta",
        "post-approval-vintage",
        "signed-pack",
        "oracle",
        "key-answers",
    ],
)
def test_ch30_lab_probes_succeed(probe: str):
    res = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch30_capstone.py"), probe],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"probe {probe} failed: {res.stdout}\n{res.stderr}"
    assert res.stdout.strip() != ""
