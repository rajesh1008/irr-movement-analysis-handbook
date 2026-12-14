import json
from decimal import Decimal
from pathlib import Path

from irr_walk import attribute_product

ORACLE = json.loads((Path(__file__).resolve().parents[1] / "data" / "opening_case" / "oracle.json").read_text())["lab1"]


def test_lab1_investigation_one_from_the_brief():
    res = attribute_product(ORACLE["q0"], ORACLE["r0"], ORACLE["q1"], ORACLE["r1"])
    assert res["total"]["f0"] == Decimal(ORACLE["f0"]) and res["total"]["f1"] == Decimal(ORACLE["f1"])
    assert res["total"]["delta"] == Decimal(ORACLE["delta"])
    for scheme in ("forward_q_then_r", "reverse_r_then_q", "base_plus_interaction", "shapley"):
        assert res[scheme] == {k: Decimal(v) for k, v in ORACLE[scheme].items()}
        assert sum(res[scheme].values()) == res["total"]["delta"]


def test_both_bridges_tie_and_differ_by_the_interaction():
    res = attribute_product(100, "0.04", 120, "0.05")
    fwd, rev = res["forward_q_then_r"], res["reverse_r_then_q"]
    assert sum(fwd.values()) == sum(rev.values())
    assert rev["q"] - fwd["q"] == res["base_plus_interaction"]["interaction"] == Decimal("0.2")
    assert fwd["r"] - rev["r"] == Decimal("0.2")


def test_no_interaction_when_one_factor_static():
    res = attribute_product(100, "0.04", 120, "0.04")
    assert res["base_plus_interaction"]["interaction"] == 0
    assert res["forward_q_then_r"] == res["reverse_r_then_q"] | {}
