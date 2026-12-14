"""Chapter 25 tests: desk adoption (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import adoption as ad

ROOT = Path(__file__).resolve().parents[1]
D25 = ROOT / "data" / "ch25"
DS = ad.DeskStudy(D25)
OR = json.loads((D25 / "oracle.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ held-out pairs & unit economics
def test_identical_held_out_pairs_across_all_four_routes():
    assert len(DS.pair_ids) == 40
    assert DS.routes == ("manual", "rules_only", "statistical", "assisted")
    assert len(DS.cases) == 160


def test_unit_economics_splits_all_seven_time_components_exactly():
    ue = DS.unit_economics()
    for rt in DS.routes:
        m = ue[rt]
        human_sum = (
            m["analyst_touch_min"]
            + m["exception_investigation_min"]
            + m["rework_min"]
            + m["escalation_min"]
            + m["followup_min"]
        )
        assert human_sum == m["total_human_min"]
        assert m["unattended_runtime_min"] + m["total_human_min"] + m["queue_delay_min"] == m["total_elapsed_min"]
        assert m["initial_human_min"] + m["reopen_human_min"] == m["total_human_min"]
        assert m["initial_cost_xts"] + m["reopen_cost_xts"] == m["total_cost_xts"]
        assert m["human_min_per_resolved"] == m["total_human_min"] / F(m["correctly_resolved"])
        assert m["cost_xts_per_resolved"] == m["total_cost_xts"] / F(m["correctly_resolved"])


def test_unit_economics_matches_independent_oracle_exact_fractions():
    ue = DS.unit_economics()
    for rt in DS.routes:
        o = OR["unit_economics"][rt]
        assert ue[rt]["correctly_resolved"] == o["correctly_resolved"]
        assert ue[rt]["reopened_count"] == o["reopened_count"]
        assert ue[rt]["total_human_min"] == F(o["total_human_min"])
        assert ue[rt]["total_cost_xts"] == F(o["total_cost_xts"])
        assert ue[rt]["human_min_per_resolved"] == F(o["human_min_per_resolved"])
        assert ue[rt]["cost_xts_per_resolved"] == F(o["cost_xts_per_resolved"])


def test_assisted_reopened_count_and_resolution_counts():
    ue = DS.unit_economics()
    assert ue["manual"]["correctly_resolved"] == 39 and ue["manual"]["reopened_count"] == 1
    assert ue["rules_only"]["correctly_resolved"] == 39 and ue["rules_only"]["reopened_count"] == 1
    assert ue["statistical"]["correctly_resolved"] == 38 and ue["statistical"]["reopened_count"] == 2
    assert ue["assisted"]["correctly_resolved"] == 37 and ue["assisted"]["reopened_count"] == 6


def test_unknown_route_raises_adoption_error():
    with pytest.raises(ad.AdoptionError):
        DS.unit_economics("nonexistent")


# ------------------------------------------------------------------ reopened-denominator acceptance challenge
def test_reopened_denominator_omission_artificially_flatters_assisted():
    rc = DS.reopened_denominator_comparison()
    a = rc["assisted"]
    assert a["honest_denominator"] == 37
    assert a["naive_denominator"] == 40
    assert a["double_counted_denominator"] == 43
    assert a["naive_cost_xts_per_resolved"] < a["honest_cost_xts_per_resolved"]
    assert a["double_counted_cost_xts_per_resolved"] < a["honest_cost_xts_per_resolved"]
    # Assisted suffers by far the largest flattery bias (> 30%)
    assert a["flattery_cost_pct"] > F("0.30")
    assert a["flattery_cost_xts_per_pair"] > rc["rules_only"]["flattery_cost_xts_per_pair"]
    assert a["flattery_cost_xts_per_pair"] > rc["statistical"]["flattery_cost_xts_per_pair"]
    assert a["flattery_cost_xts_per_pair"] > rc["manual"]["flattery_cost_xts_per_pair"]


def test_reopened_denominator_flips_cheapest_route_ranking():
    rc = DS.reopened_denominator_comparison()
    naive_winner = min(DS.routes, key=lambda r: rc[r]["naive_cost_xts_per_resolved"])
    double_count_winner = min(DS.routes, key=lambda r: rc[r]["double_counted_cost_xts_per_resolved"])
    honest_winner = min(DS.routes, key=lambda r: rc[r]["honest_cost_xts_per_resolved"])
    assert naive_winner == "assisted"
    assert double_count_winner == "assisted"
    assert honest_winner == "rules_only"


def test_reopened_comparison_exact_fraction_identity():
    rc = DS.reopened_denominator_comparison()
    for rt in DS.routes:
        r = rc[rt]
        assert r["honest_cost_xts_per_resolved"] - r["naive_cost_xts_per_resolved"] == r["flattery_cost_xts_per_pair"]
        assert r["honest_human_min_per_resolved"] - r["naive_human_min_per_resolved"] == r["flattery_min_per_pair"]
        assert r["flattery_cost_pct"] == r["flattery_cost_xts_per_pair"] / r["honest_cost_xts_per_resolved"]


# ------------------------------------------------------------------ surge sweep, crossovers & capacity walls
def test_surge_sweep_covers_005_to_060_with_exact_fractions():
    sw = DS.surge_sweep()
    assert sw["daily_volume"] == 30
    assert sw["capacity_min_per_day"] == F(720)
    assert sw["capacity_min_per_pair"] == F(24)
    us = [pt["u"] for pt in sw["points"]]
    assert us[0] == F("0.05") and us[-1] == F("0.60") and len(us) == 12


def test_exact_analytical_cost_and_time_crossovers_assisted_vs_rules_only():
    sw = DS.surge_sweep()
    cx = sw["crossovers"]["assisted_vs_rules_only"]
    assert cx["u_cost_crossover"] == F(1, 4)
    assert cx["cost_tie_xts_per_pair"] == F("44.50")
    assert cx["u_time_crossover"] == F(7, 20)
    assert cx["time_tie_min_per_pair"] == F(22)
    assert cx["time_tie_daily_min"] == F(660)


def test_assisted_wins_below_crossover_and_loses_above_crossover():
    sw = DS.surge_sweep()
    by_u = {pt["u"]: pt for pt in sw["points"]}

    # At u = 0.15 (< 0.25): assisted wins on both cost and time
    p15 = by_u[F("0.15")]
    assert p15["routes"]["assisted"]["cost_xts_per_pair"] < p15["routes"]["rules_only"]["cost_xts_per_pair"]
    assert p15["routes"]["assisted"]["human_min_per_pair"] < p15["routes"]["rules_only"]["human_min_per_pair"]
    assert p15["fallback_to_rules_only_advised"] is False

    # At u = 0.25: exact cost tie (44.50 XTS/pair), assisted still faster in minutes
    p25 = by_u[F("0.25")]
    assert p25["routes"]["assisted"]["cost_xts_per_pair"] == p25["routes"]["rules_only"]["cost_xts_per_pair"] == F("44.50")
    assert p25["routes"]["assisted"]["human_min_per_pair"] < p25["routes"]["rules_only"]["human_min_per_pair"]

    # At u = 0.30: assisted is now MORE expensive than rules_only, still slightly faster
    p30 = by_u[F("0.30")]
    assert p30["assisted_exceeds_rules_cost"] is True
    assert p30["assisted_exceeds_rules_time"] is False

    # At u = 0.35: exact time tie (22 min/pair = 660 min/day)
    p35 = by_u[F("0.35")]
    assert p35["routes"]["assisted"]["human_min_per_pair"] == p35["routes"]["rules_only"]["human_min_per_pair"] == F(22)
    assert p35["routes"]["assisted"]["daily_human_min"] == F(660)

    # At u = 0.40 and above: automated triage INCREASES total desk work!
    p40 = by_u[F("0.40")]
    assert p40["assisted_exceeds_rules_time"] is True
    assert p40["assisted_exceeds_rules_cost"] is True
    assert p40["fallback_to_rules_only_advised"] is True


def test_exact_reviewer_capacity_walls_for_all_four_routes():
    sw = DS.surge_sweep()
    ct = sw["capacity_thresholds"]
    assert ct["manual"]["over_capacity_at_u_zero"] is True
    assert ct["manual"]["effective_u_wall"] == F(0)
    assert ct["assisted"]["effective_u_wall"] == F(2, 5)
    assert ct["statistical"]["effective_u_wall"] == F(3, 7)
    assert ct["rules_only"]["effective_u_wall"] == F(9, 20)
    # Strict ordering of capacity walls
    assert ct["manual"]["effective_u_wall"] < ct["assisted"]["effective_u_wall"] < ct["statistical"]["effective_u_wall"] < ct["rules_only"]["effective_u_wall"]


def test_capacity_binding_at_u_045_triggers_extra_reviewer_for_assisted_not_rules_only():
    sw = DS.surge_sweep()
    p45 = next(pt for pt in sw["points"] if pt["u"] == F("0.45"))
    a = p45["routes"]["assisted"]
    r = p45["routes"]["rules_only"]
    s = p45["routes"]["statistical"]

    assert r["daily_human_min"] == F(720)
    assert r["needs_extra_reviewer"] is False
    assert r["reviewers_required"] == 2
    assert r["backlog_min"] == F(0)

    assert a["daily_human_min"] == F(780)
    assert a["needs_extra_reviewer"] is True
    assert a["reviewers_required"] == 3
    assert a["backlog_min"] == F(60)
    assert a["avg_queue_delay_min"] == F(30)

    assert s["daily_human_min"] == F(738)
    assert s["needs_extra_reviewer"] is True


def test_surge_sweep_custom_volume_and_capacity():
    sw = DS.surge_sweep([F("0.20")], daily_volume=40, base_reviewers=2, reviewer_shift_min=360)
    assert sw["capacity_min_per_pair"] == F(18)
    p20 = sw["points"][0]
    # rules_only at u=0.20 is 19 min/pair * 40 = 760 > 720 -> needs extra reviewer
    assert p20["routes"]["rules_only"]["daily_human_min"] == F(760)
    assert p20["routes"]["rules_only"]["needs_extra_reviewer"] is True
    # assisted at u=0.20 is 16 min/pair * 40 = 640 <= 720 -> fits in 2 reviewers
    assert p20["routes"]["assisted"]["daily_human_min"] == F(640)
    assert p20["routes"]["assisted"]["needs_extra_reviewer"] is False


# ------------------------------------------------------------------ rollout, release, rollback & decommission gates
def test_shadow_to_pilot_gate_pass_and_critical_error_fail():
    gates = DS.evaluate_all_rollout_scenarios()
    assert gates["shadow_pass"]["passed"] is True
    assert gates["shadow_pass"]["decision"] == "APPROVE_PILOT"
    assert gates["shadow_fail_critical"]["passed"] is False
    assert gates["shadow_fail_critical"]["decision"] == "HOLD_IN_SHADOW"
    assert any("critical_errors" in x for x in gates["shadow_fail_critical"]["failed_checks"])


def test_pilot_to_release_gate_pass_and_stale_rcsa_fail():
    gates = DS.evaluate_all_rollout_scenarios()
    assert gates["pilot_pass"]["passed"] is True
    assert gates["pilot_pass"]["decision"] == "APPROVE_RELEASE"
    assert gates["pilot_fail_stale_rcsa"]["passed"] is False
    assert gates["pilot_fail_stale_rcsa"]["decision"] == "BLOCK_RELEASE"
    assert any("stale_rcsa_controls" in x for x in gates["pilot_fail_stale_rcsa"]["failed_checks"])


def test_pilot_to_release_blocks_negative_honest_net_savings():
    res = DS.evaluate_gate(
        "PILOT_TO_RELEASE",
        {
            "pilot_pairs": 80,
            "honest_net_savings_xts_per_pair": "-2.50",
            "peak_reviewer_utilization": "0.75",
            "stale_rcsa_controls": 0,
            "sr26_2_governance_signed": True,
            "unacked_escalations": 0,
        },
    )
    assert res["passed"] is False
    assert res["decision"] == "BLOCK_RELEASE"


def test_rollback_trigger_healthy_vs_surge_breach():
    gates = DS.evaluate_all_rollout_scenarios()
    assert gates["live_healthy"]["decision"] == "CONTINUE_PRODUCTION"
    assert gates["live_healthy"]["rollback_triggered"] is False

    rb = gates["live_surge_rollback"]
    assert rb["decision"] == "ROLLBACK_TO_RULES_ONLY"
    assert rb["rollback_triggered"] is True
    assert len(rb["failed_checks"]) == 3


def test_decommission_gate_allows_manual_but_protects_rules_only_fallback():
    gates = DS.evaluate_all_rollout_scenarios()
    assert gates["decommission_manual_ok"]["passed"] is True
    assert gates["decommission_manual_ok"]["decision"] == "APPROVE_DECOMMISSION"

    blk = gates["decommission_rules_blocked"]
    assert blk["passed"] is False
    assert blk["decision"] == "BLOCK_DECOMMISSION"
    assert any("FALLBACK-RETENTION-REQUIRED" in x for x in blk["failed_checks"])


def test_unknown_gate_type_raises_adoption_error():
    with pytest.raises(ad.AdoptionError):
        DS.evaluate_gate("UNKNOWN_GATE", {})


# ------------------------------------------------------------------ validation edge cases
def test_mismatched_pair_set_across_routes_rejected(tmp_path):
    for f in ("route_params.json", "rollout_scenarios.json"):
        (tmp_path / f).write_text((D25 / f).read_text(encoding="utf-8"), encoding="utf-8")
    lines = (D25 / "cases.csv").read_text(encoding="utf-8").splitlines()
    # Drop the very last row so assisted has 39 pairs while others have 40
    (tmp_path / "cases.csv").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ad.AdoptionError):
        ad.DeskStudy(tmp_path)


# ------------------------------------------------------------------ CLI, labs, and oracle integration
def test_cli_flags_all_succeed(capsys):
    assert ad.main([str(D25), "--compare"]) == 0
    out = capsys.readouterr().out
    assert "43.45 XTS/pair" in out and "48.82 XTS/pair" in out

    assert ad.main([str(D25), "--reopened-check"]) == 0
    out = capsys.readouterr().out
    assert "33.2%" in out and "32.64 XTS" in out

    assert ad.main([str(D25), "--surge", "--crossover"]) == 0
    out = capsys.readouterr().out
    assert "u* = 1/4" in out and "u* = 7/20" in out

    assert ad.main([str(D25), "--rollout-gate"]) == 0
    out = capsys.readouterr().out
    assert "ROLLBACK_TO_RULES_ONLY" in out and "FALLBACK-RETENTION-REQUIRED" in out

    assert ad.main([str(D25), "--dashboard"]) == 0
    assert "capacity wall rules_only" in capsys.readouterr().out


def test_all_ch25_lab_probes_run_cleanly():
    probes = [
        "cases",
        "unit-economics",
        "reopened-denominator",
        "surge-curve",
        "crossover",
        "capacity-wall",
        "four-routes",
        "rollout-gates",
        "fallback",
        "oracle",
        "key-answers",
    ]
    for p in probes:
        r = subprocess.run(
            [sys.executable, str(ROOT / "labs" / "ch25_adoption.py"), p],
            cwd=str(ROOT),
            env={"PYTHONPATH": str(ROOT / "src")},
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, f"probe {p} failed: {r.stderr}"
        assert r.stdout.strip(), f"probe {p} produced empty output"


def test_ch25_oracle_script_passes():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch25_oracle.py"), "--check"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "CH25 ORACLE CHECK: PASS" in r.stdout


@pytest.mark.parametrize("rt", ["manual", "rules_only", "statistical", "assisted"])
def test_every_route_elapsed_exceeds_human_and_cost_is_positive(rt):
    m = DS.unit_economics(rt)[rt]
    assert m["total_elapsed_min"] >= m["total_human_min"]
    assert m["cost_xts_per_resolved"] > 0
