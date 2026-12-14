"""Chapter 5, The close calendar (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path

import pytest

from irr_walk import close_calendar as cc

ROOT = Path(__file__).resolve().parents[1]
D5 = ROOT / "data" / "ch05"
ORACLE = json.loads((D5 / "oracle.json").read_text())
CAL = cc.Calendar.load(D5)
SN = cc.load_snapshots(D5 / "snapshots.csv")
ADJ = cc.load_adjustments(D5 / "adjustments.csv")
CMT = {c["committee_id"]: c for c in cc.load_committees(D5 / "committees.csv")}


def cli(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "irr_walk", "close-calendar", "data/ch05", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def test_previous_business_dates_match_oracle():
    for k, v in ORACLE["previous_business_date"].items():
        assert CAL.previous_business_date(k)[0].isoformat() == v


def test_monday_skips_weekend():
    d, sk = CAL.previous_business_date("2026-12-14")
    assert d == dt.date(2026, 12, 11) and [x[1] for x in sk] == ["Saturday", "Sunday"]


def test_holiday_gap_skips_four_days():
    d, sk = CAL.previous_business_date("2026-12-29")
    assert d == dt.date(2026, 12, 24) and len(sk) == 4 and sk[0][1] == "Christmas Day"


def test_roll_following_and_preceding():
    assert CAL.roll("2026-12-13") == dt.date(2026, 12, 14)
    assert CAL.roll("2026-12-25") == dt.date(2026, 12, 29)
    pre = cc.Calendar(CAL.holidays, roll_rule="preceding")
    assert pre.roll("2026-12-25") == dt.date(2026, 12, 24)
    with pytest.raises(cc.CalendarError):
        cc.Calendar({}, roll_rule="modified")


def test_business_days_between():
    assert CAL.business_days_between("2026-12-24", "2026-12-29") == 1
    assert CAL.business_days_between("2026-12-11", "2026-12-14") == 1
    assert CAL.business_days_between("2026-11-30", "2026-12-31") == 21


def test_version_as_known_moves_with_knowledge_time():
    assert cc.version_as_known(SN, "2026-12-11", "2026-12-14T07:00:00")["snapshot_id"] == "S08"
    assert cc.version_as_known(SN, "2026-12-11", "2026-12-14T07:10:00")["snapshot_id"] == "S09"
    assert cc.version_as_known(SN, "2026-12-11", "2026-12-11T19:00:00")["version"] == "PRELIM"
    assert cc.version_as_known(SN, "2026-12-11", "2026-12-11T12:00:00") is None


def test_friday_to_monday_acceptance():
    w = cc.walk_views(CAL, SN, "2026-12-14", "2026-12-15T10:00:00")
    assert w["open_bd"] == dt.date(2026, 12, 11) and w["calendar_days"] == 3
    assert w["prior_official"]["opening"]["snapshot_id"] == "S08" and w["latest_restated"]["opening"]["snapshot_id"] == "S09"
    assert w["prior_official"]["restatement_line"] == D("-0.3") and w["latest_restated"]["movement"] == D("-0.4")
    assert w["prior_official"]["total_change"] == D("-0.7")
    po = w["prior_official"]
    assert po["opening"]["value"] + po["restatement_line"] + po["movement"] == w["close"]["value"]


def test_walks_match_oracle():
    for key, o in ORACLE["walks"].items():
        bd, at = key.split("@")
        w = cc.walk_views(CAL, SN, bd, at)
        assert w["close"]["snapshot_id"] == o["close"]
        assert Fraction(str(w["latest_restated"]["movement"])) == Fraction(o["movement"])
        assert Fraction(str(w["prior_official"]["restatement_line"])) == Fraction(o["restatement"])
        assert Fraction(str(w["prior_official"]["total_change"])) == Fraction(o["signed_to_close"])


def test_wrong_clock_two_answers():
    a = cc.committee_pack(CAL, SN, CMT["CMT-2"])["latest_restated"]["movement"]
    b = cc.walk_views(CAL, SN, "2026-12-14", "2027-01-15T09:00:00")["latest_restated"]["movement"]
    assert (a, b) == (D("-0.4"), D("-0.35"))


def test_committee_before_restatement_uses_signed_figure():
    w = cc.committee_pack(CAL, SN, CMT["CMT-1"])
    assert w["close"]["snapshot_id"] == "S08" and w["latest_restated"]["movement"] == D("-0.5")


def test_preliminary_close_flagged():
    w = cc.walk_views(CAL, SN, "2026-12-29", "2026-12-29T19:00:00")
    assert w["preliminary_close"] and w["close"]["value"] == D("6.3")


def test_walk_into_holiday_or_weekend_refused():
    for d in ("2026-12-25", "2026-12-12", "2026-12-28"):
        with pytest.raises(cc.CalendarError, match="not a business date"):
            cc.walk_views(CAL, SN, d, "2027-01-15T00:00:00")


def test_walk_before_anything_known_refused():
    with pytest.raises(cc.CalendarError):
        cc.walk_views(CAL, SN, "2026-12-14", "2026-12-14T12:00:00")


def test_adjustment_map_matches_oracle():
    for m in cc.map_adjustments(CAL, SN, ADJ):
        o = ORACLE["adjustments"][m["adj_id"]]
        assert m["business_date"].isoformat() == o["business_date"] and m["late"] == o["late"]


def test_sunday_adjustment_rolls_to_monday_in_time():
    m = {x["adj_id"]: x for x in cc.map_adjustments(CAL, SN, ADJ)}
    assert m["ADJ-1213-01"]["rolled"] and not m["ADJ-1213-01"]["late"]
    assert m["ADJ-1225-01"]["business_date"] == dt.date(2026, 12, 29)


def test_restatement_identities():
    res = {sid: ok for sid, _, _, ok in cc.check_restatements(CAL, SN, ADJ)}
    assert res == {"S04": None, "S09": True, "S12": True, "S15": True}


def _copy(tmp_path):
    t = tmp_path / "ch05"
    shutil.copytree(D5, t)
    return t


def test_restatement_without_supersedes_rejected(tmp_path):
    t = _copy(tmp_path)
    p = t / "snapshots.csv"
    p.write_text(p.read_text().replace(",S08,7.6,", ",,7.6,"))
    with pytest.raises(cc.CalendarError, match="must name"):
        cc.load_snapshots(p)


def test_restatement_known_before_original_rejected(tmp_path):
    t = _copy(tmp_path)
    p = t / "snapshots.csv"
    p.write_text(p.read_text().replace("2026-12-14T07:10:00", "2026-12-11T19:00:00"))
    with pytest.raises(cc.CalendarError, match="known before"):
        cc.load_snapshots(p)


def test_restatement_mismatch_detected(tmp_path):
    t = _copy(tmp_path)
    p = t / "snapshots.csv"
    p.write_text(p.read_text().replace(",S08,7.6,", ",S08,7.5,"))
    sn = cc.load_snapshots(p)
    res = {sid: ok for sid, _, _, ok in cc.check_restatements(CAL, sn, ADJ)}
    assert res["S09"] is False


def test_cli_paths():
    assert "previous business date of Mon 14 Dec 2026: Fri 11 Dec 2026" in cli("--prev", "2026-12-14").stdout
    assert "restatement of opening   -0.3" in cli("--committee", "CMT-2").stdout
    assert cli("--check").returncode == 0
    assert cli("--walk", "2026-12-26@2027-01-15T00:00:00").returncode == 2
    assert cli("--asof", "2026-12-11@2026-12-11T12:00:00").returncode == 2
    assert "CMT-2" in cli("--timeline").stdout


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch05_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "PASS" in p.stdout
