"""Chapter 28 unit tests: reviewer's challenge, invariance, hybrid states, dissent,
perfect bridge thought experiment, and expert case conference defence."""
from __future__ import annotations

import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import method_challenge as mc_mod

ROOT = Path(__file__).resolve().parents[1]
D28 = ROOT / "data" / "ch28"
MC = mc_mod.MethodChallenge(D28)


def test_fixed_and_shapley_tie_to_exact_endpoints():
    c = MC.compare_methods()
    assert c["opening"] == F(100)
    assert c["closing"] == F(240)
    assert c["total"] == F(140)
    assert c["fixed_sum"] == F(140)
    assert c["shapley_sum"] == F(140)
    assert c["endpoints_tie"] is True
    assert c["permutations_count"] == 24


def test_fixed_vs_shapley_causes_top_driver_rank_flip():
    c = MC.compare_methods()
    assert c["fixed_effects"] == {
        "carry": F(-12),
        "volume": F(50),
        "curve": F(60),
        "behaviour": F(42),
    }
    assert c["shapley_effects"] == {
        "carry": F(-12),
        "volume": F(199, 3),
        "curve": F(166, 3),
        "behaviour": F(91, 3),
    }
    assert c["fixed_ranking"] == ["curve", "volume", "behaviour", "carry"]
    assert c["shapley_ranking"] == ["volume", "curve", "behaviour", "carry"]
    assert c["top_driver_fixed"] == "curve"
    assert c["top_driver_shapley"] == "volume"
    assert c["top_driver_flipped"] is True
    assert c["ranking_flipped"] is True


def test_mobius_dividends_exact():
    divs = MC.mobius_dividends()
    assert divs[("carry",)] == F(-12)
    assert divs[("volume",)] == F(50)
    assert divs[("curve",)] == F(40)
    assert divs[("behaviour",)] == F(20)
    assert divs[("curve", "volume")] == F(20)
    assert divs[("behaviour", "volume")] == F(10)
    assert divs[("behaviour", "curve")] == F(8)
    assert divs[("behaviour", "curve", "volume")] == F(4)
    # Every cross-factor dividend containing carry is identically zero
    for k, v in divs.items():
        if "carry" in k and len(k) >= 2:
            assert v == F(0)
    assert sum(divs.values(), F(0)) == F(140)


def test_invariance_classification_and_exact_min_max_bounds():
    inv = MC.classify_invariance()
    assert inv["order_invariant_drivers"] == ["carry"]
    assert inv["order_dependent_drivers"] == ["volume", "curve", "behaviour"]

    d = inv["drivers"]
    assert d["carry"]["classification"] == mc_mod.ORDER_INVARIANT
    assert d["carry"]["min"] == F(-12) and d["carry"]["max"] == F(-12) and d["carry"]["spread"] == F(0)
    assert d["volume"]["classification"] == mc_mod.ORDER_DEPENDENT
    assert d["volume"]["min"] == F(50) and d["volume"]["max"] == F(84) and d["volume"]["spread"] == F(34)
    assert d["curve"]["min"] == F(40) and d["curve"]["max"] == F(72) and d["curve"]["spread"] == F(32)
    assert d["behaviour"]["min"] == F(20) and d["behaviour"]["max"] == F(42) and d["behaviour"]["spread"] == F(22)


def test_invalid_sequential_order_rejected():
    with pytest.raises(mc_mod.MethodChallengeError):
        MC.sequential_attribution(["carry", "volume", "curve"])


def test_hybrid_infeasible_state_raises_on_direct_evaluation():
    with pytest.raises(mc_mod.InfeasibleHybridStateError):
        MC.evaluate_hybrid_state({"curve"})
    with pytest.raises(mc_mod.InfeasibleHybridStateError):
        MC.evaluate_hybrid_state({"position", "curve"})
    assert MC.evaluate_hybrid_state({"model", "curve"}) == F(140)


def test_hybrid_infeasible_analysis_and_unidentified_residual():
    h = MC.analyze_hybrid_infeasible()
    assert h["full_shapley_feasible"] is False
    assert h["infeasible_states"] == [["curve"], ["curve", "position"]]
    assert h["admissible_order_count"] == 3
    assert h["inadmissible_order_count"] == 3
    assert h["total"] == F(68)
    assert h["admissible_only_average"] == {
        "position": F(70, 3),
        "model": F(32, 3),
        "curve": F(34),
    }
    assert sum(h["admissible_only_average"].values(), F(0)) == F(68)
    assert h["atomic_block_shapley"] == {"position": F(24), "model+curve": F(44)}
    assert h["position_admissible_bias"] == F(-2, 3)
    assert h["identifiable_model_component"] == F(11)
    assert h["unidentified_residual"] == F(33)


def test_dissent_register_loads_and_preserves_entries():
    reg = mc_mod.DissentRegister.load(D28 / "dissent_register.json")
    assert len(reg.entries) == 2
    e1 = reg.get("DIS-2027-01")
    assert e1.status == "OPEN"
    assert "volume (+66.33)" in e1.dissenting_interpretation
    assert e1.falsifiable_evidence_required


def test_dissent_register_prohibits_silent_overwrite_and_deletion():
    reg = mc_mod.DissentRegister.load(D28 / "dissent_register.json")
    e1 = reg.get("DIS-2027-01")
    with pytest.raises(mc_mod.DissentOverwriteError):
        reg.record(e1)
    with pytest.raises(mc_mod.DissentOverwriteError):
        reg.overwrite("DIS-2027-01", "Erased dissent")
    with pytest.raises(mc_mod.DissentOverwriteError):
        reg.delete("DIS-2027-01")
    # Entry dataclass itself is frozen
    with pytest.raises(Exception):
        e1.dissenting_interpretation = "Mutated"  # type: ignore[misc]


def test_dissent_register_reconsider_requires_falsifiable_evidence_and_keeps_original():
    reg = mc_mod.DissentRegister.load(D28 / "dissent_register.json")
    orig_text = reg.get("DIS-2027-01").dissenting_interpretation
    with pytest.raises(mc_mod.DissentOverwriteError):
        reg.reconsider("DIS-2027-01", "   ", "ALCO Chair", "2027-02-20T10:00:00")
    updated = reg.reconsider(
        "DIS-2027-01",
        "ALCO Minute #2027-04 attached min/max order bounds [50,84] and [40,72] plus pre-committed policy.",
        "ALCO Chair",
        "2027-02-20T10:00:00",
    )
    assert updated.status == "RECONSIDERED_WITH_EVIDENCE"
    assert updated.dissenting_interpretation == orig_text
    assert len(updated.resolutions) == 1


def test_perfect_bridge_thought_experiment():
    pb = MC.analyze_perfect_bridge()
    assert pb["all_tie_with_zero_residual"] is True
    assert pb["any_causally_valid"] is False
    assert pb["zero_residual_necessary"] is True
    assert pb["zero_residual_sufficient"] is False
    assert len(pb["cases"]) == 3
    for c in pb["cases"]:
        assert c["reported_residual"] == F(0)
        assert c["ties_perfectly"] is True
        assert c["causally_valid"] is False
        assert c["hidden_distortion"] > 0


def test_conference_defence_rejects_economic_risk_claim():
    cf = MC.conference_defence()
    assert cf["market_hash_identical"] is True
    assert cf["position_hash_identical"] is True
    assert cf["mapping_changed"] is True
    assert len(cf["market_hash_t0"]) == 64  # SHA-256 hex digest
    assert cf["reported_t0"] == F(-180)
    assert cf["reported_t1"] == F(-225)
    assert cf["reported_move"] == F(-45)
    assert cf["common_mapping_v1"] == {"t0": F(-180), "t1": F(-180), "economic_move": F(0)}
    assert cf["common_mapping_v2"] == {"t0": F(-225), "t1": F(-225), "economic_move": F(0)}
    assert cf["mapping_shift_effect"] == F(-45)
    assert cf["economic_risk_increased"] is False
    assert cf["verdict"] == "REJECT_ECONOMIC_RISK_CLAIM"
    assert cf["minimum_independent_control"]["control_id"] == "CTRL-COMMON-MAPPING-HASH-GATE"
    assert len(cf["minimum_independent_control"]["requirements"]) >= 3


def test_cli_all_flags_and_json(capsys):
    rc = mc_mod.main(
        [str(D28), "--compare", "--invariance", "--hybrid", "--dissent", "--perfect-bridge", "--conference"]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Top driver flipped: True" in out
    assert "ORDER_INVARIANT" in out
    assert "ORDER_DEPENDENT" in out
    assert "Unidentified within-block residual: +33.00" in out
    assert "DissentRegister" in out
    assert "THE PERFECT BRIDGE" in out.upper()
    assert "REJECT_ECONOMIC_RISK_CLAIM" in out

    rc_json = mc_mod.main([str(D28), "--compare", "--hybrid", "--conference", "--json"])
    assert rc_json == 0
    data = json.loads(capsys.readouterr().out)
    assert data["compare"]["top_driver_flipped"] is True
    assert data["hybrid"]["unidentified_residual"] == "33"
    assert data["conference"]["verdict"] == "REJECT_ECONOMIC_RISK_CLAIM"


def test_oracle_check_passes():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch28_oracle.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "CH28 ORACLE CHECK: PASS" in proc.stdout


@pytest.mark.parametrize(
    "probe",
    [
        "fixed-vs-shapley",
        "rank-flip",
        "invariance",
        "hybrid-infeasible",
        "dissent",
        "perfect-bridge",
        "conference-mapping",
        "acceptance",
        "oracle",
        "key-answers",
    ],
)
def test_lab_probes_run_clean(probe):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch28_challenge.py"), probe],
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip()
