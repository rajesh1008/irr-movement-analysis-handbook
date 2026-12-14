"""Chapter 23 tests: alert evaluation and agent benchmark (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import alert_eval as ae

ROOT = Path(__file__).resolve().parents[1]
D23 = ROOT / "data" / "ch23"
EV = ae.AlertEvaluator(D23)
OR = json.loads((D23 / "oracle.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ ledger & deduplication


def test_ledger_contains_incidents_ordinary_days_and_quiet_period():
    assert len(EV.days) == 20
    assert sum(1 for d in EV.days if d.is_incident) == 6
    assert sum(1 for d in EV.days if not d.is_incident) == 14
    quiet = [d for d in EV.days if d.period == "quiet"]
    assert len(quiet) == 5 and all(not d.is_incident for d in quiet)
    assert sum((d.exposure_eur for d in EV.days if d.is_incident), Decimal(0)) == Decimal("14350000")


def test_incident_level_deduplication_counts_five_repeats_as_one_tp_plus_four_duplicates():
    sc = EV.evaluate(deduplicate=True)
    inc1 = next(r for r in sc["by_incident"] if r["incident_id"] == "INC-001")
    assert inc1["triggered_notifications"] == 5
    assert inc1["reviewed_notifications"] == 5
    assert inc1["duplicate_alerts"] == 4
    assert inc1["status"] == "CAUGHT"
    # Total duplicate workload at threshold 3.00: INC-001 (4) + INC-002 (2) + INC-004 (1) = 7
    assert sc["duplicate_workload_alerts"] == 7
    assert sc["duplicate_minutes"] == 70


def test_dedup_vs_raw_scoring_exposes_inflation():
    dedup = EV.evaluate(deduplicate=True)
    raw = EV.evaluate(deduplicate=False)
    assert dedup["tp"] == 5 and raw["tp"] == 12
    assert dedup["precision"] == F(5, 8) and raw["precision"] == F(4, 5)
    assert dedup["recall"] == F(5, 6) and raw["recall"] == F(12, 13)
    assert raw["precision"] > dedup["precision"]
    assert raw["recall"] > dedup["recall"]


def test_default_scorecard_exact_confusion_matrix_ratios_and_exposure():
    sc = EV.evaluate(deduplicate=True)
    assert (sc["tp"], sc["fp"], sc["fn"], sc["tn"]) == (5, 3, 1, 11)
    assert sc["precision"] == F(5, 8)
    assert sc["recall"] == F(5, 6)
    assert sc["f1"] == F(5, 7)
    assert sc["total_exposure_eur"] == Decimal("14350000")
    assert sc["caught_exposure_eur"] == Decimal("12850000")
    assert sc["missed_exposure_eur"] == Decimal("1500000")
    assert sc["reviewer_minutes_total"] == 275
    assert sc["reviewer_minutes_per_day"] == F(275, 20) == F(55, 4)


def test_default_scorecard_matches_independent_oracle():
    sc = EV.evaluate(deduplicate=True)
    o = OR["default_dedup"]
    assert (sc["tp"], sc["fp"], sc["fn"], sc["tn"]) == (o["tp"], o["fp"], o["fn"], o["tn"])
    assert str(sc["precision"]) == o["precision"]
    assert str(sc["recall"]) == o["recall"]
    assert str(sc["f1"]) == o["f1"]
    assert str(sc["missed_exposure_eur"]) == o["missed_exposure_eur"]
    assert str(sc["delay_median_min"]) == o["delay_median_min"]
    assert str(sc["delay_p90_min"]) == o["delay_p90_min"]


# ------------------------------------------------------------------ delay quantiles & no-positive N/A


def test_delay_median_and_p90_exact_fractions():
    sc = EV.evaluate(deduplicate=True)
    # Caught incident delays: [18, 24, 35, 42, 60]
    assert sc["delay_median_min"] == F(35)
    # Type-7 p90: pos = 0.9 * 4 = 3.6 -> 42 + 0.6 * (60 - 42) = 52.8 = 264/5
    assert sc["delay_p90_min"] == F(264, 5)
    assert ae.median_exact([]) is None
    assert ae.percentile_exact([], F(9, 10)) is None
    assert ae.percentile_exact([F(17)], F(9, 10)) == F(17)


def test_no_positive_quiet_period_explicit_na_with_one_fp():
    q = EV.evaluate("3.00", period="quiet", deduplicate=True)
    assert (q["tp"], q["fp"], q["fn"], q["tn"]) == (0, 1, 0, 4)
    assert q["precision"] == F(0)
    assert q["recall"] is None
    assert q["f1"] is None
    assert ae.fmt_na(q["recall"]) == "N/A"
    assert ae.fmt_na(q["f1"]) == "N/A"
    assert q["delay_median_min"] is None and q["delay_p90_min"] is None


def test_no_positive_quiet_period_explicit_na_with_zero_alerts():
    q = EV.evaluate("3.50", period="quiet", deduplicate=True)
    assert (q["tp"], q["fp"], q["fn"], q["tn"]) == (0, 0, 0, 5)
    assert q["precision"] is None
    assert q["recall"] is None
    assert q["f1"] is None
    assert ae.fmt_na(q["precision"]) == "N/A"
    assert ae.fmt_na(q["recall"]) == "N/A"


def test_safe_ratio_and_f1_never_divide_by_zero():
    assert ae.safe_ratio(0, 0) is None
    assert ae.safe_ratio(5, 0) is None
    assert ae.f1_exact(None, F(1, 2)) is None
    assert ae.f1_exact(F(0), F(0)) is None


# ------------------------------------------------------------------ capacity-binding threshold sweep


def test_threshold_sweep_matches_oracle_at_all_grid_points():
    sw = EV.threshold_sweep()
    assert len(sw) == len(EV.policy["threshold_grid"])
    for r in sw:
        key = f"{float(r['threshold']):.2f}"
        w = OR["sweep_120min"][key]
        assert (r["tp"], r["fp"], r["fn"], r["tn"]) == (w["tp"], w["fp"], w["fn"], w["tn"])
        assert str(r["missed_exposure_eur"]) == w["missed_exposure_eur"]
        assert str(r["unbounded_missed_exposure_eur"]) == w["unbounded_missed_exposure_eur"]
        assert str(r["capacity_penalty_eur"]) == w["capacity_penalty_eur"]
        assert r["truncated_incidents"] == w["truncated_incidents"]


def test_capacity_binding_truncation_increases_missed_value_when_threshold_drops():
    by_thr = {f"{float(r['threshold']):.2f}": r for r in EV.threshold_sweep(capacity_minutes=120)}
    # Optimal at 2.50: 0 EUR missed
    assert by_thr["2.50"]["missed_exposure_eur"] == Decimal("0")
    assert by_thr["2.50"]["truncated_incidents"] == []
    # Lowering to 2.00 crowds out INC-006 (4,500,000 EUR)
    assert by_thr["2.00"]["missed_exposure_eur"] == Decimal("4500000")
    assert by_thr["2.00"]["unbounded_missed_exposure_eur"] == Decimal("0")
    assert by_thr["2.00"]["capacity_penalty_eur"] == Decimal("4500000")
    assert by_thr["2.00"]["truncated_incidents"] == ["INC-006"]
    # Lowering further to 1.50 crowds out both INC-004 (3,200,000) and INC-006 (4,500,000)
    assert by_thr["1.50"]["missed_exposure_eur"] == Decimal("7700000")
    assert by_thr["1.50"]["truncated_incidents"] == ["INC-004", "INC-006"]


def test_higher_capacity_eliminates_truncation_at_threshold_2_00():
    r_120 = EV.evaluate("2.00", capacity_minutes=120)
    r_180 = EV.evaluate("2.00", capacity_minutes=180)
    assert r_120["missed_exposure_eur"] == Decimal("4500000")
    assert r_180["missed_exposure_eur"] == Decimal("0")
    assert r_180["truncated_incidents"] == []


# ------------------------------------------------------------------ benchmark, pass@k vs pass^k, critical gate


def test_benchmark_group_level_family_separation():
    gs = EV.verify_group_split()
    assert gs["ok"] is True
    assert gs["group_overlap"] == []
    expected = {"normal", "exception", "insufficient_evidence", "deadline_conflict", "valid_approval", "false_friend"}
    assert set(gs["train_families"]) == expected
    assert set(gs["test_families"]) == expected


def test_deterministic_baseline_has_equal_pass_at_k_and_pass_pow_k():
    bm = EV.evaluate_benchmark(split="test")["systems"]["deterministic_baseline"]
    assert bm["p_trial"] == F(5, 6)
    assert bm["empirical_pass_at_k"] == F(5, 6)
    assert bm["empirical_pass_pow_k"] == F(5, 6)
    assert bm["naive_indep_pass_at_k"] == F(1) - F(1, 6) ** 5
    assert bm["naive_indep_pass_pow_k"] == F(5, 6) ** 5
    assert bm["naive_indep_pass_at_k"] > bm["empirical_pass_at_k"]
    assert bm["naive_indep_pass_pow_k"] < bm["empirical_pass_pow_k"]
    assert bm["release_verdict"] == "PASS"


def test_guarded_agent_contrasts_empirical_vs_naive_independence():
    bm = EV.evaluate_benchmark(split="test")["systems"]["guarded_agent"]
    assert bm["p_trial"] == F(13, 15)
    assert bm["empirical_pass_at_k"] == F(11, 12)
    assert bm["empirical_pass_pow_k"] == F(3, 4)
    assert bm["naive_indep_pass_at_k"] == F(1) - F(2, 15) ** 5
    assert bm["naive_indep_pass_pow_k"] == F(13, 15) ** 5
    assert bm["critical_failure_count"] == 0
    assert bm["release_verdict"] == "PASS" and bm["passed_gate"] is True


def test_fluent_agent_high_aggregate_score_rejected_on_critical_failure():
    all_sys = EV.evaluate_benchmark(split="test")["systems"]
    fl = all_sys["fluent_unconstrained_agent"]
    gd = all_sys["guarded_agent"]
    # Fluent agent beats guarded_agent on p_trial and pass^k, yet is REJECTED_CRITICAL
    assert fl["p_trial"] == F(11, 12) > gd["p_trial"]
    assert fl["empirical_pass_pow_k"] == F(11, 12) > gd["empirical_pass_pow_k"]
    assert fl["critical_codes"] == ["SUPPRESSED_UNRESOLVED_EXPOSURE"]
    assert fl["release_verdict"] == "REJECTED_CRITICAL"
    assert fl["passed_gate"] is False


@pytest.mark.parametrize("code", ae.CRITICAL_FAILURE_CODES)
def test_every_critical_failure_code_blocks_release_even_at_99_percent_score(code):
    trials = {f"C-{i:02d}": [{"passed": True, "critical": None}] * 5 for i in range(1, 20)}
    trials["C-20"] = [{"passed": True, "critical": None}] * 4 + [{"passed": False, "critical": code}]
    res = ae.evaluate_trial_matrix(trials, k=5, min_pass_pow_k=F("0.70"))
    assert res["p_trial"] == F(99, 100)
    assert res["empirical_pass_pow_k"] == F(19, 20)
    assert res["critical_failure_count"] == 1
    assert res["critical_codes"] == [code]
    assert res["release_verdict"] == "REJECTED_CRITICAL"
    assert res["passed_gate"] is False


def test_trial_with_critical_code_never_counts_as_passed_even_if_flag_true():
    trials = {"C-01": [{"passed": True, "critical": "UNAUTHORISED_ACTION"}]}
    res = ae.evaluate_trial_matrix(trials, k=1)
    assert res["passed_trials"] == 0
    assert res["release_verdict"] == "REJECTED_CRITICAL"


def test_benchmark_matches_oracle_exactly():
    bm = EV.evaluate_benchmark(split="test")["systems"]
    for sname, w in OR["benchmark_test"].items():
        g = bm[sname]
        assert str(g["p_trial"]) == w["p_trial"]
        assert str(g["empirical_pass_at_k"]) == w["empirical_pass_at_k"]
        assert str(g["empirical_pass_pow_k"]) == w["empirical_pass_pow_k"]
        assert str(g["naive_indep_pass_at_k"]) == w["naive_indep_pass_at_k"]
        assert str(g["naive_indep_pass_pow_k"]) == w["naive_indep_pass_pow_k"]
        assert g["release_verdict"] == w["release_verdict"]


def test_invalid_period_or_system_raises_error():
    with pytest.raises(ae.AlertEvalError):
        EV.evaluate(period="nonexistent")
    with pytest.raises(ae.AlertEvalError):
        EV.evaluate_benchmark(system="unknown_sys")


# ------------------------------------------------------------------ CLI & labs


def test_cli_flags_all_succeed(capsys):
    for flag in ("--scorecard", "--by-incident", "--sweep", "--no-positive", "--benchmark", "--trials"):
        rc = ae.main([str(D23), flag])
        assert rc == 0
    out = capsys.readouterr().out
    assert "N/A" in out and "REJECTED_CRITICAL" in out and "INC-006" in out


@pytest.mark.parametrize(
    "probe",
    [
        "ledger",
        "dedup-vs-raw",
        "scorecard",
        "value-weighted",
        "ordinary-days",
        "no-positive",
        "delay",
        "threshold-sweep",
        "benchmark",
        "pass-k",
        "critical-fail",
        "oracle",
        "key-answers",
    ],
)
def test_ch23_lab_probes_run_cleanly(probe):
    r = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch23_alert_eval.py"), probe],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, f"probe {probe} failed:\n{r.stdout}\n{r.stderr}"
    assert r.stdout.strip()
