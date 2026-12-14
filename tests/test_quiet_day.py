"""Chapter 26 unit tests: implausibly quiet day & stale-feed detector."""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import quiet_day as qd

ROOT = Path(__file__).resolve().parents[1]
D26 = ROOT / "data" / "ch26"
DET = qd.QuietDayDetector(D26)


def _copy_fixture(tmp_path: Path) -> Path:
    for f in D26.iterdir():
        if f.is_file():
            shutil.copy(f, tmp_path / f.name)
    return tmp_path


def test_fixture_validates_clean():
    assert DET.validate() == []


def test_three_flat_days_have_identical_displayed_numbers():
    cmp = DET.compare_flat_days()
    assert cmp["displayed_identical"] is True
    assert cmp["all_zero_movements"] is True
    assert cmp["distinct_final_actions"] == 3


def test_all_five_segments_present_and_zero_movement():
    for day in qd.FLAT_DAYS:
        hl = DET.headline(day)
        assert [r["segment"] for r in hl["segments"]] == list(qd.SEG)
        assert hl["total_opening"] == F("-3000000")
        assert hl["total_closing"] == F("-3000000")
        assert hl["total_movement"] == F(0)
        assert hl["all_zero_movements"] is True


def test_resolve_day_id_by_name_and_iso_date():
    assert DET.resolve_day_id("DAY-HOLIDAY") == "DAY-HOLIDAY"
    assert DET.resolve_day_id("2027-02-15") == "DAY-HOLIDAY"
    assert DET.resolve_day_id("2027-02-16") == "DAY-GENUINE-FLAT"
    assert DET.resolve_day_id("2027-02-17") == "DAY-FROZEN-REPLAY"
    with pytest.raises(qd.QuietDayError):
        DET.resolve_day_id("2027-02-28")


def test_stage_1_is_indeterminate_for_all_three_flat_days():
    for day in qd.FLAT_DAYS:
        st = DET.evaluate_stage(day, 1)
        assert st["action"] == qd.ACTION_INDETERMINATE
        assert st["decisive"] is False


def test_stage_2_separates_fresh_vintage_from_repeated_hash():
    assert DET.evaluate_stage("DAY-HOLIDAY", 2)["action"] == qd.ACTION_HOLD_CHECK_CALENDAR
    assert DET.evaluate_stage("DAY-FROZEN-REPLAY", 2)["action"] == qd.ACTION_HOLD_CHECK_CALENDAR
    assert DET.evaluate_stage("DAY-GENUINE-FLAT", 2)["action"] == qd.ACTION_PROVISIONAL_FLAT


def test_stage_3_decides_holiday_and_flags_stale_replay_on_open_day():
    s3_hol = DET.evaluate_stage("DAY-HOLIDAY", 3)
    s3_flat = DET.evaluate_stage("DAY-GENUINE-FLAT", 3)
    s3_rep = DET.evaluate_stage("DAY-FROZEN-REPLAY", 3)
    assert s3_hol["action"] == qd.ACTION_NO_ACTION_HOLIDAY
    assert s3_hol["decisive"] is True
    assert s3_flat["action"] == qd.ACTION_PROVISIONAL_FLAT
    assert s3_rep["action"] == qd.ACTION_HOLD_STALE_VERIFY_MARKET


def test_stage_4_final_actions_for_all_three_days():
    assert DET.classify("2027-02-15")["action"] == "NO_ACTION_HOLIDAY"
    assert DET.classify("2027-02-16")["action"] == "CONFIRM_GENUINE_FLAT"
    assert DET.classify("2027-02-17")["action"] == "BLOCK_STALE_REPLAY_ESCALATE"


def test_earliest_final_stages():
    assert DET.staged_reveal("DAY-HOLIDAY")["earliest_final_stage"] == 3
    assert DET.staged_reveal("DAY-GENUINE-FLAT")["earliest_final_stage"] == 4
    assert DET.staged_reveal("DAY-FROZEN-REPLAY")["earliest_final_stage"] == 4


def test_holiday_calendar_checks():
    c = DET.calendar_check("DAY-HOLIDAY")
    assert c["calendar_id"] == "CAL-XTS"
    assert c["is_business_day"] is False
    assert c["holiday_name"] == "Mid-Winter Bank Holiday"
    assert c["previous_business_date"] == "2027-02-12"
    assert c["vintage_matches_prior_bday"] is True


def test_open_business_days_calendar():
    assert DET.calendar_check("DAY-GENUINE-FLAT")["is_business_day"] is True
    assert DET.calendar_check("DAY-FROZEN-REPLAY")["is_business_day"] is True
    assert DET.is_business_day("2027-02-13") is False  # Saturday
    assert DET.is_business_day("2027-02-14") is False  # Sunday


def test_payload_hash_behavior():
    mv_hol = DET.market_vintage("DAY-HOLIDAY")
    mv_flat = DET.market_vintage("DAY-GENUINE-FLAT")
    mv_rep = DET.market_vintage("DAY-FROZEN-REPLAY")
    assert mv_hol["hash_changed"] is False
    assert mv_hol["vintage_matches_date"] is False
    assert mv_flat["hash_changed"] is True
    assert mv_flat["vintage_matches_date"] is True
    assert mv_flat["cache_hit"] is False
    assert mv_rep["hash_changed"] is False
    assert mv_rep["vintage_matches_date"] is False
    assert mv_rep["cache_hit"] is True
    assert mv_rep["computed_hash"] == mv_flat["computed_hash"]


def test_independent_observations_exact_fractions():
    o_hol = DET.independent_observation("DAY-HOLIDAY")
    o_flat = DET.independent_observation("DAY-GENUINE-FLAT")
    o_rep = DET.independent_observation("DAY-FROZEN-REPLAY")
    assert o_hol["market_open"] is False
    assert o_hol["obs_move_bp"] == F(0)
    assert o_flat["obs_move_bp"] == F("0.30")
    assert o_flat["within_flat_tolerance"] is True
    assert o_rep["obs_move_bp"] == F("18.00")
    assert o_rep["within_flat_tolerance"] is False
    assert o_rep["exceeds_stale_threshold"] is True


def test_non_flat_prior_day_routes_to_normal_walk():
    st = DET.evaluate_stage("DAY-PRIOR-CLOSE", 1)
    assert st["action"] == "NORMAL_MOVEMENT_WALK"
    assert st["all_zero_movements"] is False


def test_invalid_stage_raises():
    with pytest.raises(qd.QuietDayError):
        DET.evaluate_stage("DAY-HOLIDAY", 0)
    with pytest.raises(qd.QuietDayError):
        DET.evaluate_stage("DAY-HOLIDAY", 5)


def test_tampered_curve_payload_triggers_hash_mismatch(tmp_path):
    t = _copy_fixture(tmp_path)
    rows = list(csv.DictReader(open(t / "curve_payloads.csv")))
    for r in rows:
        if r["day_id"] == "DAY-GENUINE-FLAT" and r["tenor"] == "5Y":
            r["rate_pct"] = "3.9999"
    with open(t / "curve_payloads.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    issues = qd.QuietDayDetector(t).validate()
    assert any(code == "HASH-MISMATCH" for code, _ in issues)


def test_fresh_feed_with_large_external_move_triggers_investigate(tmp_path):
    t = _copy_fixture(tmp_path)
    rows = list(csv.DictReader(open(t / "independent_obs.csv")))
    for r in rows:
        if r["day_id"] == "DAY-GENUINE-FLAT":
            r["obs_move_bp"] = "12.50"
    with open(t / "independent_obs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    res = qd.QuietDayDetector(t).classify("DAY-GENUINE-FLAT")
    assert res["action"] == qd.ACTION_INVESTIGATE_FLAT


def test_cli_strict_exit_2_on_stale_replay_and_0_on_clean_days(capsys):
    rc_rep = qd.main([str(D26), "--day", "DAY-FROZEN-REPLAY", "--strict"])
    assert rc_rep == 2
    rc_flat = qd.main([str(D26), "--day", "DAY-GENUINE-FLAT", "--strict"])
    assert rc_flat == 0
    rc_hol = qd.main([str(D26), "--day", "2027-02-15", "--strict"])
    assert rc_hol == 0


def test_cli_compare_flat_staged_and_verify(capsys):
    assert qd.main([str(D26), "--verify"]) == 0
    assert qd.main([str(D26), "--all-days", "--staged"]) == 0
    out = capsys.readouterr().out
    assert "NO_ACTION_HOLIDAY" in out
    assert "CONFIRM_GENUINE_FLAT" in out
    assert "BLOCK_STALE_REPLAY_ESCALATE" in out
    assert qd.main([str(D26), "--compare-flat", "--strict"]) == 2


def test_cli_json_output(capsys):
    assert qd.main([str(D26), "--day", "DAY-FROZEN-REPLAY", "--staged", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["final_action"] == "BLOCK_STALE_REPLAY_ESCALATE"
    assert len(payload["stages"]) == 4


def test_oracle_check_passes():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "derive_ch26_oracle.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "CH26 ORACLE CHECK: PASS" in proc.stdout


@pytest.mark.parametrize(
    "probe",
    ["headline", "three-days", "staged-reveal", "vintage", "calendar", "independent-obs", "acceptance", "oracle", "key-answers"],
)
def test_lab_probes_run_clean(probe):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch26_quiet_day.py"), probe],
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip()
