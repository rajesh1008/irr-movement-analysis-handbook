"""Chapter 4, What counts as a walk (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import copy
import json
import os
import subprocess
import sys
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path

import pytest

from irr_walk import walk_ledger as wl

ROOT = Path(__file__).resolve().parents[1]
D4 = ROOT / "data" / "ch04"
ORACLE = json.loads((D4 / "oracle.json").read_text())


def led(name="opening_ledger.json"):
    return wl.load_ledger(D4 / name)


def cli(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "-m", "irr_walk", "ledger", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def probe(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run([sys.executable, "labs/ch04_walk_ledger.py", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def write_tmp(tmp_path, obj):
    p = tmp_path / "l.json"
    p.write_text(json.dumps(obj))
    return p


def raw(name="opening_ledger.json"):
    return json.loads((D4 / name).read_text())


def test_acceptance_residual_is_exactly_minus_point_four():
    b = wl.bridge(led())
    assert b["residual"] == D("-0.4") and b["movement"] == D("-3.4") and b["explained"] == D("-3.0")
    assert Fraction(str(b["residual"])) == Fraction(ORACLE["opening_bridge_CLOSE"]["RESIDUAL"])


def test_original_close_ties():
    assert wl.bridge(led(), "CLOSE_ORIG")["residual"] == 0


def test_driver_values_match_chapter1():
    s = {x["driver_id"]: x["delta"] for x in wl.bridge(led())["steps"]}
    assert s == {"POSITION": D("-5.0"), "CURVE": D("2.0")}


def test_pencil_cross_foots():
    p = wl.pencil(led())
    assert "BREAK" not in p and "grand totals agree: True" in p and "every row ties across: True" in p


def test_hole_lines_and_transitions():
    h = wl.locate_hole(led())
    assert [(l, r) for l, _, _, r in h["lines"]] == [("L04", D("-0.25")), ("L05", D("-0.15"))]
    assert any("eng-7.2.1" in t for t in h["untested_transitions"]) and any("AS-1209" in t for t in h["untested_transitions"])
    assert sum((x[3] for x in h["lines"]), D(0)) == h["residual"]


def test_hole_empty_when_closed():
    h = wl.locate_hole(led(), "CLOSE_ORIG")
    assert h["lines"] == [] and h["untested_transitions"] == []


def test_labels_roles():
    lab = {x["state_id"]: x for x in wl.labels(led())}
    assert lab["OPEN"]["role"] == "opening" and lab["CLOSE"]["role"] == "close"
    assert lab["CLOSE_ORIG"]["role"].startswith("superseded") and lab["CLOSE"]["restatement"] == "restates RUN-20261209-OFF"
    assert lab["CF1"]["role"] == "counterfactual in chain"


def test_labels_with_original_close():
    lab = {x["state_id"]: x for x in wl.labels(led(), "CLOSE_ORIG")}
    assert lab["CLOSE_ORIG"]["role"] == "close"


def test_owner_partition_sums_to_movement_and_matches_oracle():
    led_ = led()
    parts = wl.partition_by_owner(led_)
    assert sum((v for _, _, v in parts), D(0)) == wl.bridge(led_)["movement"]
    pos = {o: v for d, o, v in parts if d == "POSITION"}
    assert {k: Fraction(str(v)) for k, v in pos.items()} == {k: Fraction(v) for k, v in ORACLE["position_by_owner"].items()}
    assert ("RESIDUAL", wl.UNALLOCATED, D("-0.4")) in parts


def test_cohort_split():
    c = wl.cohort_split(led())
    assert c == {"continuing": D("-4.2"), "matured": D("-0.5"), "new": D("-0.3")}
    assert sum(c.values()) == D("-5.0")


def test_restatement_walk_equals_change_in_residual():
    r = wl.restatement_walk(led())
    assert r["delta"] == D("-0.4") and dict(r["lines"]) == {"L04": D("-0.25"), "L05": D("-0.15")}
    assert wl.bridge(led())["residual"] - wl.bridge(led(), "CLOSE_ORIG")["residual"] == r["delta"]


def test_restatement_walk_none_for_original():
    l = raw()
    l["default_close"] = "CLOSE_ORIG"
    p = Path(ROOT / "evidence" / "_tmp_ch04.json")
    p.write_text(json.dumps(l))
    try:
        assert wl.restatement_walk(wl.load_ledger(p)) is None
    finally:
        p.unlink()


def test_cancelling_pair_detected():
    c = wl.compare_drivers(led("cancelling_ledger.json"), led())
    assert c["cancelling"] and c["error_sum"] == 0 and c["candidate_residual"] == 0
    assert [(d, e) for d, _, _, e in c["drivers"]] == [("POSITION", D("0.3")), ("CURVE", D("-0.3"))]
    assert {(l, d) for l, d, _ in c["per_line"]} == {("L09", "POSITION"), ("L09", "CURVE")}


def test_self_comparison_has_no_errors():
    c = wl.compare_drivers(led(), led())
    assert not c["cancelling"] and all(e == 0 for *_, e in c["drivers"])


def test_compare_refuses_different_entity(tmp_path):
    l = raw("cancelling_ledger.json")
    l["entity_id"] = "ENT-OTHER"
    with pytest.raises(wl.LedgerError, match="entity_id"):
        wl.compare_drivers(wl.load_ledger(write_tmp(tmp_path, l)), led())


def test_mutual_reported_bridge_cancels():
    m = wl.reported_check(led("mutual_ledger.json"))
    assert m["cancelling"] and m["reported_closes"]
    assert {d: e for d, _, _, e in m["drivers"]} == {"POSITION": D("-0.25"), "PREPAYMENT": D("0.25"), "PASS_THROUGH": D("0")}


def test_reported_check_requires_reported_bridge():
    with pytest.raises(wl.LedgerError):
        wl.reported_check(led())


def test_cross_border_owner_partition():
    parts = wl.partition_by_owner(led("cross_border_ledger.json"))
    pos = {o: v for d, o, v in parts if d == "POSITION"}
    assert pos == {"Subsidiary ALM, ENT-CBG": D("0.3"), "Group treasury (entity transfers)": D("-0.5"), "Group hedging desk": D("-0.1")}
    curve_lines = [r["CURVE"] for r in wl.line_matrix(led("cross_border_ledger.json"))]
    assert sum(curve_lines) == 0 and any(c != 0 for c in curve_lines)


def test_ledger_that_does_not_foot_is_rejected(tmp_path):
    l = raw()
    l["states"][0]["total"] = "12.1"
    with pytest.raises(wl.LedgerError, match="does not foot"):
        wl.load_ledger(write_tmp(tmp_path, l))


def test_missing_value_rejected(tmp_path):
    l = raw()
    del l["lines"][3]["values"]["CF2"]
    with pytest.raises(wl.LedgerError, match="no value"):
        wl.load_ledger(write_tmp(tmp_path, l))


def test_broken_chain_rejected(tmp_path):
    l = raw()
    l["drivers"][1]["from"] = "OPEN"
    with pytest.raises(wl.LedgerError, match="chain is broken"):
        wl.load_ledger(write_tmp(tmp_path, l))


def test_float_values_rejected(tmp_path):
    l = raw()
    l["lines"][0]["values"]["OPEN"] = 2.0
    with pytest.raises(wl.LedgerError, match="float"):
        wl.load_ledger(write_tmp(tmp_path, l))


def test_missing_header_fact_rejected(tmp_path):
    l = raw()
    del l["scenario_id"]
    with pytest.raises(wl.LedgerError, match="scenario_id"):
        wl.load_ledger(write_tmp(tmp_path, l))


def test_cli_default_and_rejection(tmp_path):
    p = cli("data/ch04/opening_ledger.json")
    assert p.returncode == 0 and "movement -3.4 = explained -3.0 + unallocated -0.4" in p.stdout
    l = raw()
    l["states"][1]["total"] = "7.1"
    bad = write_tmp(tmp_path, l)
    q = cli(str(bad))
    assert q.returncode == 2 and q.stdout.startswith("REJECTED")


def test_cli_modes():
    assert "VERDICT: CANCELLING ERRORS" in cli("data/ch04/cancelling_ledger.json", "--reference", "data/ch04/opening_ledger.json").stdout
    assert "carried by L04" in cli("data/ch04/opening_ledger.json", "--hole").stdout
    assert "ties" in cli("data/ch04/mutual_ledger.json", "--pencil").stdout
    assert "restates RUN-20261209-OFF" in cli("data/ch04/opening_ledger.json", "--labels").stdout
    assert cli("data/ch04/opening_ledger.json", "--close", "NOPE").returncode == 2


def test_probe_float_shows_binary_error():
    out = probe("float").stdout
    assert "-0.40000000000000036" in out and "decimal equals -0.4: True" in out


def test_probe_conference_keeps_cause_open():
    out = probe("conference").stdout
    assert "movement of m = -2; drivers evidenced: none; unallocated = -2" in out


def test_probe_sign_flip_cancels():
    assert "sum +0.0" in probe("sign-flip").stdout


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch04_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "PASS" in p.stdout


@pytest.mark.parametrize("delta", ["-0.4", "0.1", "-1.25"])
def test_residual_moves_one_for_one_with_close(tmp_path, delta):
    l = raw()
    l["lines"][0]["values"]["CLOSE"] = str(D(l["lines"][0]["values"]["CLOSE"]) + D(delta))
    l["states"][4]["total"] = str(D(l["states"][4]["total"]) + D(delta))
    b = wl.bridge(wl.load_ledger(write_tmp(tmp_path, l)))
    assert b["residual"] == D("-0.4") + D(delta)
