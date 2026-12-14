import json
from decimal import Decimal
from pathlib import Path

from irr_walk import route_movements

ROOT = Path(__file__).resolve().parents[1]


def _author():
    return json.loads((ROOT / "data" / "hidden_case" / "author_case_packet.json").read_text())


def test_hidden_acceptance_case_matches_assessor_key():
    pk = _author()
    key = json.loads((ROOT / "assessor" / "hidden_case" / "author_case_key.json").read_text())["expected"]
    st = route_movements(pk["group_id"], pk["local_moves"], pk["local_trigger"], pk["group_trigger"])
    assert st["group_bridge"]["bridge_id"] == key["group_bridge_id"]
    assert st["group_bridge"]["signed_delta"] == Decimal(key["group_signed_delta"])
    assert st["group_bridge"]["alert_status"] == key["group_alert_status"]
    got = [(c["case_id"], c["entity_id"], c["signed_delta"], c["group_bridge_ref"]) for c in st["local_investigations"]]
    assert got == [(k["case_id"], k["entity_id"], Decimal(k["signed_delta"]), k["group_bridge_ref"]) for k in key["local_investigations"]]


def test_suppressed_group_alert_preserves_local_cases():
    pk = _author()
    st = route_movements(pk["group_id"], pk["local_moves"], pk["local_trigger"], pk["group_trigger"], suppress_group_alert=True)
    assert st["group_bridge"]["alert_status"] == "suppressed"
    assert len(st["local_investigations"]) == 2


def test_trigger_boundary_is_inclusive():
    st = route_movements("G", {"A": "10", "B": "-9.99"}, "10", "50")
    assert [c["entity_id"] for c in st["local_investigations"]] == ["A"]


def test_blind_retest_generator_differs_and_matches_key():
    import hidden_case_generator as g
    packet, key = g.generate(2026)
    assert packet["local_moves"] != _author()["local_moves"]
    st = route_movements(packet["group_id"], packet["local_moves"], packet["local_trigger"], packet["group_trigger"])
    assert [c["case_id"] for c in st["local_investigations"]] == key["local_investigations"]
    assert g.generate(2026) == (packet, key)
