"""Chapter 27 unit tests: two books of business & multi-currency FX bridge."""
from __future__ import annotations

import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import currency_bridge as cb_mod

ROOT = Path(__file__).resolve().parents[1]
D27 = ROOT / "data" / "ch27"
CB = cb_mod.CurrencyBridge(D27)


def test_verify_passes_clean():
    assert CB.verify() == []


def test_canonical_exact_decomposition():
    c = CB.canonical()
    assert c["v_rep_0"] == F(100)
    assert c["v_rep_1"] == F(132)
    assert c["total"] == F(32)
    assert c["local_standalone"] == F(20)
    assert c["translation_standalone"] == F(10)
    assert c["interaction"] == F(2)
    assert c["order_invariant"] is False


def test_canonical_forward_reverse_and_shapley():
    c = CB.canonical()
    assert c["forward_local_first"] == {"local": F(20), "translation": F(12)}
    assert c["reverse_fx_first"] == {"local": F(22), "translation": F(10)}
    assert c["shapley"] == {"local": F(21), "translation": F(11)}


def test_reciprocal_nonlinearity_and_exact_reconciliation():
    r = CB.reciprocal()
    assert r["q_0"] == F(1)
    assert r["q_1"] == F(10, 11)
    assert r["pct_fx_move"] == F(1, 10)
    assert r["pct_q_move"] == F(-1, 11)
    assert r["nonlinearity_asymmetry_gap"] == F(1, 110)
    assert r["naive_linear_translation"] == F(100, 11)
    assert r["convexity_error"] == F(10, 11)
    assert r["convexity_formula_check"] is True
    assert r["local_standalone"] == F(20)
    assert r["translation_standalone"] == F(10)
    assert r["interaction"] == F(2)
    assert r["reconciles_to_direct"] is True


def test_pure_fx_acceptance_challenge():
    p = CB.pure_fx()
    assert p["v_rep_0"] == F(100)
    assert p["v_rep_1"] == F(110)
    assert p["total"] == F(10)
    assert p["local_standalone"] == F(0)
    assert p["translation_standalone"] == F(10)
    assert p["interaction"] == F(0)
    assert p["order_invariant"] is True
    assert p["forward_local_first"] == p["reverse_fx_first"] == p["shapley"] == {"local": F(0), "translation": F(10)}


def test_negative_or_zero_fx_rejected():
    with pytest.raises(cb_mod.CurrencyBridgeError):
        cb_mod.decompose_direct(100, 120, 0, 1)
    with pytest.raises(cb_mod.CurrencyBridgeError):
        cb_mod.decompose_reciprocal(100, 120, 1, "-1/10")


def test_group_three_views_reconcile_identically():
    gv = CB.group_views()
    assert all(gv["reconciliation_checks"].values())
    assert gv["local_view"]["XTS"] == {"v_loc_0": F(-180), "v_loc_1": F(-190), "d_loc": F(-10)}
    assert gv["local_view"]["XTR"] == {"v_loc_0": F(-130), "v_loc_1": F(-130), "d_loc": F(0)}
    assert gv["constant_fx_view"]["v_rep_0_at_fx0"] == F(-336)
    assert gv["constant_fx_view"]["v_rep_1_at_fx0"] == F(-346)
    assert gv["constant_fx_view"]["constant_fx_move"] == F(-10)
    tv = gv["translated_view"]
    assert tv["v_rep_0"] == F(-336)
    assert tv["v_rep_1"] == F("-361.60")
    assert tv["total"] == F("-25.60")
    assert tv["local_standalone"] == F(-10)
    assert tv["translation_standalone"] == F("-15.60")
    assert tv["interaction"] == F(0)


def test_entity_totals_sum_to_group_total():
    gv = CB.group_views()
    home = gv["entities"]["BANK-HOME"]
    ovs = gv["entities"]["BANK-OVERSEAS"]
    tv = gv["translated_view"]
    assert home["v_rep_0"] + ovs["v_rep_0"] == tv["v_rep_0"]
    assert home["v_rep_1"] + ovs["v_rep_1"] == tv["v_rep_1"]
    assert home["total"] + ovs["total"] == tv["total"]
    assert home["local_standalone"] + ovs["local_standalone"] == tv["local_standalone"]
    assert home["translation_standalone"] + ovs["translation_standalone"] == tv["translation_standalone"]
    assert home["interaction"] + ovs["interaction"] == tv["interaction"]


def test_entity_transfer_is_group_invariant():
    et = CB.entity_transfer_summary()
    assert et["group_invariant_to_transfer"] is True
    assert et["out_book"]["total"] == F(60)
    assert et["in_book"]["total"] == F(-66)
    assert et["group_net"]["local_standalone"] == F(0)
    assert et["group_net"]["interaction"] == F(0)
    assert et["group_net"]["translation_standalone"] == F(-6)
    assert et["group_net"]["total"] == F(-6)


def test_central_hedge_offsets_overseas_local_risk():
    ch = CB.central_hedge_summary()
    assert ch["local_risk_fully_offset"] is True
    assert ch["underlying"]["d_loc"] == F(-20)
    assert ch["hedge"]["d_loc"] == F(20)
    assert ch["net_d_loc"] == F(0)
    assert ch["net_constant_fx_move"] == F(0)
    assert ch["net_interaction"] == F(0)


def test_repricing_buckets_vs_full_revaluation_identity():
    bk = CB.buckets_vs_revaluation()
    assert len(bk["buckets"]) == 7
    assert bk["total_gap"] == F(400)
    assert bk["total_deve_bucket"] < 0
    assert bk["total_deve_reval_actual"] < 0
    assert bk["total_diff_timing_skew"] + bk["total_diff_convexity_and_pv"] == bk["total_diff"]
    for row in bk["buckets"]:
        assert row["diff_timing_skew"] + row["diff_convexity_and_pv"] == row["diff_total"]
        # Positive gap with actual_years > midpoint_years suffers greater loss under +200 bp
        if row["gap"] > 0 and row["actual_years"] > row["midpoint_years"]:
            assert row["diff_timing_skew"] < 0


def test_cli_flags_and_json(capsys):
    assert cb_mod.main([str(D27), "--simple", "--reciprocal", "--pure-fx", "--group-views", "--buckets", "--verify"]) == 0
    out = capsys.readouterr().out
    assert "VERIFICATION: PASS" in out
    assert "Shapley" in out
    assert "convexity error" in out
    assert "Pure FX" in out
    assert "Repricing buckets" in out

    assert cb_mod.main([str(D27), "--simple", "--reciprocal", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["simple"]["interaction"] == "2"
    assert data["reciprocal"]["convexity_error"] == "10/11"


def test_oracle_check_passes():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch27_oracle.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "CH27 ORACLE CHECK: PASS" in proc.stdout


@pytest.mark.parametrize(
    "probe",
    [
        "simple",
        "reciprocal",
        "pure-translation",
        "entity-transfer",
        "central-hedge",
        "three-views",
        "buckets-vs-reval",
        "acceptance",
        "oracle",
        "key-answers",
    ],
)
def test_lab_probes_run_clean(probe):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch27_currency_bridge.py"), probe],
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip()
