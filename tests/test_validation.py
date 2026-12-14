import json
from pathlib import Path

import pytest

from irr_walk import ComparabilityError, ValidationError, load_comparable_pair
from irr_walk.cli import main

DATA = Path(__file__).resolve().parents[1] / "data" / "opening_case"


def base():
    return json.loads((DATA / "walk_closed.json").read_text())


@pytest.mark.parametrize("field,value", [("scenario_id", "SCN-PAR-UP-100"), ("basis_id", "BASIS-RUNOFF-12M"),
                                         ("currency", "GBP"), ("metric_id", "EV_SENS"), ("unit", "XTS_k"),
                                         ("entity_id", "ENT-CBG")])
def test_rejects_non_comparable(field, value):
    d = base(); d["closing_run"][field] = value
    with pytest.raises(ComparabilityError):
        load_comparable_pair(d)


def test_rejects_preliminary_run():
    d = base(); d["closing_run"]["status"] = "preliminary"
    with pytest.raises(ValidationError, match="only 'final'"):
        load_comparable_pair(d)


def test_rejects_known_after_cutoff():
    d = base(); d["knowledge_cutoff"] = "2026-12-09T18:00:00"
    with pytest.raises(ValidationError, match="knowledge cutoff"):
        load_comparable_pair(d)


def test_reissued_close_is_invisible_before_it_exists():
    d = json.loads((DATA / "walk_open.json").read_text()); d["knowledge_cutoff"] = "2026-12-09T23:59:59"
    with pytest.raises(ValidationError, match="knowledge cutoff"):
        load_comparable_pair(d)


def test_rejects_closing_not_after_opening():
    d = base(); d["closing_run"]["as_of_date"] = "2026-12-08"
    with pytest.raises(ComparabilityError):
        load_comparable_pair(d)


def test_rejects_gap_in_driver_order():
    d = base(); d["substitutions"][1]["driver_order"] = 7
    with pytest.raises(ValidationError, match="driver_order"):
        load_comparable_pair(d)


def test_rejects_duplicate_driver():
    d = base(); d["substitutions"][1]["driver_id"] = "POSITION"
    with pytest.raises(ValidationError, match="duplicate"):
        load_comparable_pair(d)


def test_rejects_reserved_driver():
    d = base(); d["substitutions"][0]["driver_id"] = "UNEXPLAINED"
    with pytest.raises(ValidationError, match="reserved"):
        load_comparable_pair(d)


def test_rejects_unowned_residual():
    d = base(); d["residual_owner"] = ""
    with pytest.raises(ValidationError, match="residual_owner"):
        load_comparable_pair(d)


@pytest.mark.parametrize("value", [None, "", "abc", True, "NaN"])
def test_rejects_bad_values(value):
    d = base(); d["opening_run"]["value"] = value
    with pytest.raises(ValidationError):
        load_comparable_pair(d)


def test_rejects_bad_tolerance():
    d = base(); d["tolerance"] = "0.5"; d["escalation_threshold"] = "0.1"
    with pytest.raises(ValidationError):
        load_comparable_pair(d)


def test_rejects_empty_substitutions():
    d = base(); d["substitutions"] = []
    with pytest.raises(ValidationError):
        load_comparable_pair(d)


def test_cli_exit_codes(tmp_path, capsys):
    assert main(["walk", str(DATA / "walk_closed.json")]) == 0
    assert main(["walk", str(DATA / "walk_open.json")]) == 0
    assert main(["walk", str(DATA / "walk_open.json"), "--strict"]) == 3
    d = base(); d["closing_run"]["scenario_id"] = "SCN-OTHER"
    p = tmp_path / "bad.json"; p.write_text(json.dumps(d))
    assert main(["walk", str(p)]) == 2
    assert "REJECTED" in capsys.readouterr().err
