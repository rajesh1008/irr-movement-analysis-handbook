"""The reference path with its rejection, defect and escalation exits, and a transition trace.

Each transition records observable inputs, state change, authority, retry rule and postcondition.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Union

from .engine import run_substitutions
from .io import load_comparable_pair
from .models import ValidationError, WalkError
from .reconcile import (comparability_findings, draft_issue, draft_walk, next_evidence,
                        rank_open_items, verify_bridge)

TRANSITIONS = {
    "load_comparable_pair": {
        "from": "RECEIVED", "to": "PAIR_ACCEPTED",
        "inputs": "walk definition; opening and closing run records; knowledge cutoff",
        "authority": "walk author, read-only access to the run store",
        "retry_rule": "no automatic retry; correct the input at source and resubmit",
        "postcondition": "same basis, entity, currency, scenario, metric and unit; both runs final; known_at within cutoff; drivers ordered 1..n; residual owner named"},
    "run_substitutions": {
        "from": "PAIR_ACCEPTED", "to": "STEPS_COMPUTED",
        "inputs": "ordered counterfactual run values",
        "authority": "calculation service",
        "retry_rule": "idempotent: identical run ids give identical deltas",
        "postcondition": "one signed delta per driver; deltas telescope to final counterfactual minus opening"},
    "verify_bridge": {
        "from": "STEPS_COMPUTED", "to": "BRIDGE_VERIFIED",
        "inputs": "steps; closing value; tolerance",
        "authority": "deterministic control; no human override",
        "retry_rule": "none: failure to foot is a defect, not a transient error",
        "postcondition": "opening + all steps = closing exactly; residual line present with status"},
    "rank_open_items": {
        "from": "BRIDGE_VERIFIED", "to": "ITEMS_RANKED",
        "inputs": "verified walk",
        "authority": "walk author",
        "retry_rule": "idempotent",
        "postcondition": "open residual ranked first; explained drivers by absolute size"},
    "draft_walk": {
        "from": "ITEMS_RANKED", "to": "DRAFT_FOR_REVIEW | OPEN_INVESTIGATE | ESCALATED",
        "inputs": "ranked items; findings; issue",
        "authority": "walk author drafts; only a named human reviewer may sign",
        "retry_rule": "idempotent",
        "postcondition": "closed: draft may go to reviewer; open: NOT FOR SIGN-OFF, issue raised with owner and next evidence"},
}


def run_workflow(source: Union[str, Path, Mapping[str, Any]]) -> dict:
    """Successful path; raises ValidationError (rejection) or WalkError (defect)."""
    pair = load_comparable_pair(source)
    steps = run_substitutions(pair)
    walk = verify_bridge(pair, steps)
    ranked = rank_open_items(walk)
    findings = comparability_findings(pair)
    issue = draft_issue(walk, findings, next_evidence(pair))
    return {"pair": pair, "walk": walk, "ranked": ranked, "findings": findings,
            "issue": issue, "draft": draft_walk(walk, ranked, issue, findings)}


def run_workflow_traced(source: Union[str, Path, Mapping[str, Any]]) -> dict:
    """Same path, never raises for business outcomes; returns final state and a transition trace."""
    trace = []

    def rec(name, outcome, to=None, detail=""):
        t = dict(TRANSITIONS[name])
        t.update({"transition": name, "outcome": outcome, "detail": detail})
        if to:
            t["to"] = to
        trace.append(t)

    try:
        pair = load_comparable_pair(source)
    except ValidationError as exc:
        rec("load_comparable_pair", "rejected", "REJECTED", str(exc))
        return {"state": "REJECTED", "trace": trace, "result": None}
    rec("load_comparable_pair", "ok", detail=f"{pair.opening.run_id} -> {pair.closing.run_id}")
    steps = run_substitutions(pair)
    rec("run_substitutions", "ok", detail=f"{len(steps)} driver steps")
    try:
        walk = verify_bridge(pair, steps)
    except WalkError as exc:
        rec("verify_bridge", "defect", "DEFECT", str(exc))
        return {"state": "DEFECT", "trace": trace, "result": None}
    rec("verify_bridge", "ok", detail=f"residual {walk.residual} ({walk.status})")
    ranked = rank_open_items(walk)
    rec("rank_open_items", "ok", detail=f"top item {ranked[0]['driver_id']}")
    findings = comparability_findings(pair)
    issue = draft_issue(walk, findings, next_evidence(pair))
    state = ("DRAFT_FOR_REVIEW" if issue is None else
             "ESCALATED" if issue["severity"] == "escalate" else "OPEN_INVESTIGATE")
    rec("draft_walk", "ok", state, issue["issue_id"] if issue else "no issue")
    return {"state": state, "trace": trace,
            "result": {"pair": pair, "walk": walk, "ranked": ranked, "findings": findings, "issue": issue,
                       "draft": draft_walk(walk, ranked, issue, findings)}}
