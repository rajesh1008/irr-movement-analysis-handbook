"""Chapter 3, Read a daily risk sheet (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import csv
import json
import os
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

from irr_walk import ComparabilityError, ValidationError
from irr_walk import risk_sheet as rs
from irr_walk import two_clocks as tc

ROOT = Path(__file__).resolve().parents[1]
D3 = ROOT / "data" / "ch03"
ORACLE = json.loads((D3 / "oracle.json").read_text())
SHEET = rs.load_sheet(D3 / "daily_risk_sheet.csv")
SCN = rs.load_scenarios(D3 / "scenarios.csv")
FXR = rs.load_fx(D3 / "fx_rates.csv")
EXEC = rs.read_csv(D3 / "executive_report.csv")


def cli(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "irr_walk", "risk-sheet", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def probe(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, str(ROOT / "labs" / "ch03_risk_sheet.py"), *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, check=True).stdout


def sheet_file(tmp_path, mutate):
    rows = rs.read_csv(D3 / "daily_risk_sheet.csv")
    mutate(rows)
    p = tmp_path / "s.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return p


# ---- exact unit conversion --------------------------------------------------------------------------------

@pytest.mark.parametrize("v,f,t,exp", [("0.0025", "decimal", "bp", "25"), ("0.25", "pct_points", "bp", "25"),
                                       ("25", "bp", "decimal", "0.0025"), ("25", "bp", "pct_points", "0.25"),
                                       ("0.0025", "decimal", "pct_points", "0.25"), ("-200", "bp", "decimal", "-0.02")])
def test_rate_conversions_are_exact(v, f, t, exp):
    assert rs.convert_rate(v, f, t) == D(exp)


def test_three_spellings_of_one_shock_agree():
    assert rs.convert_rate("0.0025", "decimal", "bp") == rs.convert_rate("0.25", "pct_points", "bp") == rs.convert_rate("25", "bp", "bp")


def test_round_trip_is_lossless():
    for u in rs.RATE_UNITS:
        assert rs.convert_rate(rs.convert_rate("0.0123456", "decimal", u), u, "decimal") == D("0.0123456")


def test_unknown_rate_unit_rejected():
    with pytest.raises(ValidationError):
        rs.convert_rate("1", "percent", "bp")


def test_money_rescaling_and_currency_guard():
    assert rs.convert_money("2.772257", "XTS_mn", "XTS_thousand") == D("2772.257")
    assert rs.convert_money("2028", "XTS_thousand", "XTS_mn") == D("2.028")
    with pytest.raises(ValidationError, match="different currencies"):
        rs.convert_money("1", "XTS_mn", "XTR_mn")
    with pytest.raises(ValidationError):
        rs.split_money_unit("XTS")


def test_plain_never_uses_exponents():
    assert rs.plain(D("2E+2")) == "200" and rs.plain(D("0.250")) == "0.25"


# ---- sheet reading and validation -------------------------------------------------------------------------------

def test_sheet_has_seventeen_rows_and_one_finding():
    assert len(SHEET) == 17
    bad = {k: rs.findings(c, SCN, FXR, SHEET) for k, c in SHEET.items() if rs.findings(c, SCN, FXR, SHEET)}
    assert list(bad) == ["R16"] and "2 bp" in bad["R16"][0] and "200 bp" in bad["R16"][0]


def test_missing_column_and_blank_field_rejected(tmp_path):
    rows = rs.read_csv(D3 / "daily_risk_sheet.csv")
    del rows[0]["model_version"]
    with pytest.raises(ValidationError, match="missing columns"):
        rs._card(rows[0])
    rows = rs.read_csv(D3 / "daily_risk_sheet.csv")
    rows[0]["reference_case"] = ""
    with pytest.raises(ValidationError, match="reference_case"):
        rs._card(rows[0])


def test_bad_enumerations_rejected():
    for field, value in (("currency_basis", "spot"), ("sign_convention", "loss"), ("shock_unit", "percent"), ("value_unit", "XTS_billion")):
        rec = rs.read_csv(D3 / "daily_risk_sheet.csv")[0]
        rec[field] = value
        with pytest.raises(ValidationError):
            rs._card(rec)


def test_non_numeric_value_and_duplicate_ids_rejected(tmp_path):
    def m(rows):
        rows[2]["value"] = "n/a"
    with pytest.raises(ValidationError, match="not a number"):
        rs.load_sheet(sheet_file(tmp_path, m))

    def m2(rows):
        rows[3]["row_id"] = "R01"
    with pytest.raises(ValidationError, match="duplicate"):
        rs.load_sheet(sheet_file(tmp_path, m2))


def test_translated_row_without_rate_is_a_finding(tmp_path):
    def m(rows):
        rows[6]["fx_rate_id"] = ""
    s = rs.load_sheet(sheet_file(tmp_path, m))
    assert any("without a known fx rate" in f for f in rs.findings(s["R07"], SCN, FXR, s))


def test_wrong_translation_is_a_finding(tmp_path):
    def m(rows):
        rows[6]["value"] = "-1.700000"
    s = rs.load_sheet(sheet_file(tmp_path, m))
    assert any("differs from the translation of R05" in f for f in rs.findings(s["R07"], SCN, FXR, s))


def test_known_at_before_reporting_date_is_a_finding(tmp_path):
    def m(rows):
        rows[0]["known_at"] = "2026-12-30T07:30:00"
    s = rs.load_sheet(sheet_file(tmp_path, m))
    assert any("precedes" in f for f in rs.findings(s["R01"], SCN, FXR, s))


# ---- signs and loss measures ------------------------------------------------------------------------------------

def test_adverse_loss_is_minus_raw_and_floor_destroys_gains():
    assert rs.adverse_loss(D("-2.0")) == D("2.0") and rs.adverse_loss(D("2.0")) == D("-2.0")
    assert rs.adverse_loss(D("2.0"), floored=True) == 0 and rs.adverse_loss(D("-0.3"), floored=True) == D("0.3")


def test_raw_from_presented_and_floored_refusal():
    assert rs.raw_from_presented(D("2"), "adverse_loss") == D("-2")
    assert rs.raw_from_presented(D("-2"), "shock_minus_base") == D("-2")
    with pytest.raises(ValidationError, match="floor"):
        rs.raw_from_presented(D("0"), "adverse_loss_floored")


def test_legacy_adverse_loss_row_normalises_to_the_raw_row():
    assert SHEET["R17"].raw_value == SHEET["R01"].raw_value == D("-2.000000")


def test_rounding_half_width():
    assert rs.rounding_half_width("2.77") == D("0.005") and rs.rounding_half_width("2028") == D("0.5")
    assert rs.rounding_half_width("0.250") == D("0.0005")


def test_recover_interval_cases():
    assert rs.recover_interval("2.00", "adverse_loss", "XTS_mn", "XTS_mn") == (D("-2.005"), D("-1.995"))
    assert rs.recover_interval("+2.00", "shock_minus_base", "XTS_mn", "XTS_mn") == (D("1.995"), D("2.005"))
    assert rs.recover_interval("0.00", "adverse_loss_floored", "XTS_mn", "XTS_mn") == (D("-0.005"), None)
    assert rs.recover_interval("2028", "adverse_loss", "XTS_thousand", "XTS_mn") == (D("-2.0285"), D("-2.0275"))


def test_executive_report_statuses_match_the_oracle():
    got = {l["line_id"]: rs.check_exec_line(l, SHEET) for l in EXEC}
    assert [got[k]["status"] for k in ("E1", "E2", "E4", "E6")] == ["CONSISTENT"] * 4
    assert got["E5"]["status"] == "CONFLICT"
    assert got["E3"]["status"].startswith("NOT RECOVERABLE") and got["E7"]["status"].startswith("NOT RECOVERABLE")
    for k, o in ORACLE["exec"].items():
        assert got[k]["cell"] == o["cell"]
        assert o["recoverable"] == (not got[k]["status"].startswith("NOT RECOVERABLE"))
        lo, hi = got[k]["interval"]
        assert (lo is None) == (o["lo_mn"] is None) and (hi is None) == (o["hi_mn"] is None)


def test_exec_hi_lo_equal_oracle_fractions():
    from fractions import Fraction
    got = {l["line_id"]: rs.check_exec_line(l, SHEET) for l in EXEC}
    for k, o in ORACLE["exec"].items():
        lo, hi = got[k]["interval"]
        if lo is not None:
            assert Fraction(lo) == Fraction(o["lo_mn"])
        if hi is not None:
            assert Fraction(hi) == Fraction(o["hi_mn"])


def test_exec_line_matching_must_be_unique():
    line = dict(EXEC[0], entity_id="ENT-NONE")
    with pytest.raises(ValidationError, match="need exactly one"):
        rs.check_exec_line(line, SHEET)


# ---- comparison -------------------------------------------------------------------------------------------------

def test_local_against_translated_is_rejected_and_names_both_reasons():
    with pytest.raises(ComparabilityError) as e:
        rs.compare_cells(SHEET["R05"], SHEET["R07"])
    assert "currency XTS vs XTR" in str(e.value) and "currency basis local vs translated" in str(e.value)


def test_translated_at_two_rates_is_rejected_but_bridgeable():
    with pytest.raises(ComparabilityError, match="fx_bridge"):
        rs.compare_cells(SHEET["R13"], SHEET["R07"])
    b = rs.fx_bridge(SHEET["R13"], SHEET["R07"], SHEET, FXR)
    assert b["local_effect"] == D("-0.00637796") and b["translation_effect"] == D("-0.010100")
    assert b["explained"] == D("-0.01647796") and b["rounding"] == D("-0.00000004")
    assert b["actual"] == D("-0.016478")


def test_fx_bridge_matches_oracle_exactly():
    from fractions import Fraction
    b = rs.fx_bridge(SHEET["R13"], SHEET["R07"], SHEET, FXR)
    o = ORACLE["fx_bridge"]
    for k in ("local_effect", "translation_effect", "explained", "actual", "rounding"):
        assert Fraction(b[k]) == Fraction(o[k]), k


def test_constant_fx_pair_has_no_translation_effect():
    c = rs.compare_cells(SHEET["R09"], SHEET["R09"])
    assert c.delta == 0


def test_like_for_like_local_comparison_and_date_move():
    c = rs.compare_cells(SHEET["R12"], SHEET["R05"])
    assert c.delta == D("-0.007778") and c.notes == ()


def test_unit_scale_and_shock_unit_spelling_are_normalised_not_rejected():
    c = rs.compare_cells(SHEET["R15"], SHEET["R01"])
    assert c.delta == 0
    c2 = rs.compare_cells(SHEET["R02"], SHEET["R02"])
    assert c2.delta == 0
    assert SHEET["R15"].shock_bp == SHEET["R01"].shock_bp == 200


def test_mislabelled_shock_unit_blocks_comparison():
    with pytest.raises(ComparabilityError, match="2 bp"):
        rs.compare_cells(SHEET["R16"], SHEET["R02"])


def test_model_change_is_rejected_unless_named():
    with pytest.raises(ComparabilityError, match="model version"):
        rs.compare_cells(SHEET["R14"], SHEET["R06"])
    c = rs.compare_cells(SHEET["R14"], SHEET["R06"], allow_model_change=True)
    assert c.delta == D("-0.013978") and "model transition" in c.notes[0]


def test_sign_convention_difference_is_normalised_with_a_note():
    c = rs.compare_cells(SHEET["R01"], SHEET["R17"])
    assert c.delta == 0 and "sign normalised" in c.notes[0]


def test_floored_cells_are_never_comparable():
    from dataclasses import replace
    f = replace(SHEET["R01"], sign_convention="adverse_loss_floored")
    with pytest.raises(ComparabilityError, match="floored"):
        rs.compare_cells(SHEET["R01"], f)


def test_different_metric_scenario_entity_rejected():
    with pytest.raises(ComparabilityError) as e:
        rs.compare_cells(SHEET["R01"], SHEET["R04"])
    assert "metric" in str(e.value) and "scenario" in str(e.value)
    with pytest.raises(ComparabilityError, match="entity"):
        rs.compare_cells(SHEET["R01"], SHEET["R05"])


# ---- oracle agreement --------------------------------------------------------------------------------------------

def test_stored_oracle_is_fresh_and_independent():
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch03_oracle.py"), "--check"], capture_output=True, text=True)
    assert out.returncode == 0 and "PASS" in out.stdout
    src = (ROOT / "tools" / "derive_ch03_oracle.py").read_text()
    assert "import irr_walk" not in src and "from irr_walk" not in src


def test_raw_values_equal_oracle():
    for k, v in ORACLE["raw_mn"].items():
        c = SHEET[k]
        assert rs.convert_money(c.raw_value, c.value_unit, f"{c.currency}_mn") == D(v), k


def test_translation_checks_equal_oracle():
    for k, o in ORACLE["translation"].items():
        err = rs.translation_error(SHEET[k], SHEET, FXR)
        assert float(err * 10 ** 6) == pytest.approx(float(__import__("fractions").Fraction(o["diff_micro"])), abs=1e-6), k


def test_xts_cells_match_the_engine_at_six_places():
    fx = tc.load_fixture(ROOT / "data" / "ch02" / "two_clocks_fixture.json")
    d0 = "2026-12-31"
    up = tc.two_horizon_worksheet(fx, d0, 12, fx["scenarios"]["SCN-PAR-UP-200"])
    dn = tc.two_horizon_worksheet(fx, d0, 12, fx["scenarios"]["SCN-PAR-DN-200"])
    assert float(SHEET["R01"].value) == pytest.approx(up["EARN_SENS"], abs=5e-7)
    assert float(SHEET["R02"].value) == pytest.approx(up["EV_SENS"], abs=5e-7)
    assert float(SHEET["R03"].value) == pytest.approx(dn["EARN_SENS"], abs=5e-7)
    assert float(SHEET["R04"].value) == pytest.approx(dn["EV_SENS"], abs=5e-7)
    cb = tc.load_fixture(ROOT / "data" / "ch02" / "cross_border_act360_fixture.json")
    w = tc.two_horizon_worksheet(cb, d0, 12, cb["scenarios"]["SCN-PAR-UP-200"])
    assert float(SHEET["R05"].value) == pytest.approx(w["EARN_SENS"], abs=5e-7)
    assert float(SHEET["R06"].value) == pytest.approx(w["EV_SENS"], abs=5e-7)
    assert all(v["agree"] for v in ORACLE["ch02_agreement"].values())


def test_scenario_register_matches_chapter_two_scenarios():
    fx = tc.load_fixture(ROOT / "data" / "ch02" / "two_clocks_fixture.json")
    for sid, s in fx["scenarios"].items():
        assert SCN[sid] == D(s["parallel_bp"]) / 10000


# ---- the expert case conference first calculation ---------------------------------------------------------------------

def test_conference_first_calculation():
    r = rs.conference_first_calculation(D3 / "conference_case.csv")
    assert (r["sens_monday"], r["sens_tuesday"], r["sens_change"]) == (7, 5, -2)
    assert r["change_in_shocked"] == 6 and r["change_in_base"] == 8 and r["identity_holds"]
    o = ORACLE["conference"]
    assert (str(r["sens_monday"]), str(r["sens_tuesday"]), str(r["sens_change"])) == (o["sens_monday"], o["sens_tuesday"], o["change"])


def test_conference_requires_the_same_shock_both_days(tmp_path):
    rows = rs.read_csv(D3 / "conference_case.csv")
    rows[3]["shock_bp"] = "200"
    p = tmp_path / "c.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(ComparabilityError, match="same on both days"):
        rs.conference_first_calculation(p)


# ---- annotation, command line and probes ------------------------------------------------------------------------------

def test_annotation_names_the_six_facts():
    text = "\n".join(rs.annotate(SHEET["R07"], SCN, FXR, SHEET))
    for token in ("entity", "currency", "scenario", "time", "model", "reference case", "FXR-XTS-XTR-20261231", "MOD-ALM-4.2", "BASE-CBS-12M"):
        assert token in text
    assert len(rs.SIX_FACTS) == 6


def test_cli_sheet_listing_and_findings():
    r = cli(str(D3 / "daily_risk_sheet.csv"))
    assert r.returncode == 0 and "17 rows" in r.stdout and "FINDING R16" in r.stdout and "findings: 1" in r.stdout


def test_cli_exit_codes():
    sheet = str(D3 / "daily_risk_sheet.csv")
    assert cli(sheet, "--compare", "R05:R07").returncode == 2
    assert cli(sheet, "--compare", "R12:R05").returncode == 0
    assert cli(sheet, "--card", "R99").returncode == 2
    assert cli(sheet, "--convert", "25:bp:decimal").stdout.strip() == "25 bp = 0.0025 decimal"
    assert cli(sheet, "--convert", "1:bp:mn").returncode == 2
    assert "sensitivity Tuesday" in cli("--conference", str(D3 / "conference_case.csv")).stdout


def test_cli_exec_report_and_bridge():
    sheet = str(D3 / "daily_risk_sheet.csv")
    out = cli(sheet, "--exec", str(D3 / "executive_report.csv")).stdout
    assert out.count("CONSISTENT") >= 4 and "CONFLICT" in out and "NOT RECOVERABLE" in out
    assert "translation effect" in cli(sheet, "--fx-bridge", "R13:R07").stdout


def test_probes_state_the_chapter_claims():
    assert "25 bp" in probe("units") and "2500 bp" in probe("mislabel")
    lm = probe("loss-measures")
    assert "sum of the two raw earnings cells = +0.000000; sum of their floored losses = +2.000000" in lm
    assert "45.9 times" in probe("naive-mix")
    assert "-200.00 per cent of base NII" in probe("ratio") and "-0.01000000" in probe("per-bp")
    assert "sensitivity moved by -2" in probe("conference")
    assert "DIFFERS  shock_minus_base | adverse_loss" in probe("facet-diff", "R01", "R17") or "DIFFERS" in probe("facet-diff", "R01", "R17")
