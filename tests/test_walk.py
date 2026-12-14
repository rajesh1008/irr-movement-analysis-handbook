import csv
import json
from decimal import Decimal
from pathlib import Path

from irr_walk import RESIDUAL_DRIVER, TRANSITIONS, run_workflow, run_workflow_traced

DATA = Path(__file__).resolve().parents[1] / "data" / "opening_case"
ORACLE = json.loads((DATA / "oracle.json").read_text())


def test_closed_bridge_position_minus5_curve_plus2():
    res = run_workflow(DATA / "walk_closed.json")
    walk = res["walk"]
    exp = ORACLE["walk_closed"]
    deltas = {s.driver_id: s.signed_delta for s in walk.steps if s.driver_id != RESIDUAL_DRIVER}
    assert deltas == {k: Decimal(v) for k, v in exp["deltas"].items()}
    assert walk.residual == Decimal(exp["residual"]) and walk.status == "closed"
    assert res["issue"] is None and res["findings"] == []
    assert walk.opening.value + sum(s.signed_delta for s in walk.steps) == walk.closing.value


def test_open_bridge_same_two_explanations_minus_point_four():
    res = run_workflow(DATA / "walk_open.json")
    walk = res["walk"]
    assert [s.signed_delta for s in walk.steps[:2]] == [Decimal("-5.0"), Decimal("2.0")]
    assert walk.closing.value == Decimal("8.6") and walk.residual == Decimal("-0.4")
    assert walk.steps[-1].driver_id == RESIDUAL_DRIVER and walk.steps[-1].residual_status == "open"
    issue = res["issue"]
    assert issue["severity"] == ORACLE["walk_open"]["severity"]
    assert issue["owner"] == "Earnings risk analyst, ALM desk"
    assert issue["sign_off_allowed"] is False and issue["causal_claim_permitted"] is False
    assert any("engine version" in f for f in res["findings"]) and any("assumption set" in f for f in res["findings"])
    assert sum("discriminating rerun" in e for e in issue["next_evidence"]) == 2
    assert res["ranked"][0]["driver_id"] == RESIDUAL_DRIVER
    assert "NOT FOR SIGN-OFF" in res["draft"]


def test_steps_csv_oracle():
    rows = list(csv.DictReader(open(DATA / "oracle_walk_steps.csv")))
    for wid, fname in (("W-20261209-DRB-CLOSED", "walk_closed.json"), ("W-20261209-DRB-OPEN", "walk_open.json")):
        walk = run_workflow(DATA / fname)["walk"]
        exp = [r for r in rows if r["walk_id"] == wid]
        got = [(s.driver_order, s.driver_id, s.signed_delta, s.residual_status) for s in walk.steps]
        assert got == [(int(r["driver_order"]), r["driver_id"], Decimal(r["signed_delta"]), r["residual_status"]) for r in exp]


def test_traced_states_and_transition_contract():
    assert run_workflow_traced(DATA / "walk_closed.json")["state"] == ORACLE["walk_closed"]["final_state"]
    out = run_workflow_traced(DATA / "walk_open.json")
    assert out["state"] == ORACLE["walk_open"]["final_state"]
    assert [t["transition"] for t in out["trace"]] == list(TRANSITIONS)
    for t in out["trace"]:
        for k in ("inputs", "from", "to", "authority", "retry_rule", "postcondition", "outcome"):
            assert t[k]


def test_investigate_below_escalation_threshold():
    d = json.loads((DATA / "walk_open.json").read_text())
    d["escalation_threshold"] = "0.50"
    out = run_workflow_traced(d)
    assert out["state"] == "OPEN_INVESTIGATE" and out["result"]["issue"]["severity"] == "investigate"


def test_rejection_is_a_state_not_a_crash():
    d = json.loads((DATA / "walk_open.json").read_text())
    d["closing_run"]["scenario_id"] = "SCN-PAR-UP-100"
    out = run_workflow_traced(d)
    assert out["state"] == "REJECTED" and out["result"] is None and "not comparable" in out["trace"][0]["detail"]


def test_defect_when_steps_do_not_foot():
    from irr_walk import load_comparable_pair, run_substitutions, verify_bridge, WalkError, WalkStep
    import pytest
    pair = load_comparable_pair(DATA / "walk_closed.json")
    steps = run_substitutions(pair)
    import irr_walk.reconcile as rc
    orig = rc.reconcile_walk
    rc.reconcile_walk = lambda *a, **k: (Decimal("0.1"), "open")   # a broken residual calculation
    try:
        with pytest.raises(WalkError, match="does not foot"):
            verify_bridge(pair, steps)
    finally:
        rc.reconcile_walk = orig
