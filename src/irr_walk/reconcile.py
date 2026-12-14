"""reconcile_walk, verify_bridge, rank_open_items, comparability_findings, draft_issue, draft_walk."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional, Sequence, Tuple

from .models import ComparablePair, Snapshot, ValidationError, Walk, WalkError, WalkStep

RESIDUAL_DRIVER = "UNEXPLAINED"


def fmt(d: Decimal) -> str:
    return f"{d:+.2f}"


def reconcile_walk(opening: Snapshot, closing: Snapshot, steps: Sequence[WalkStep],
                   tolerance: Decimal) -> Tuple[Decimal, str]:
    """Residual = closing - opening - sum(explained deltas); closed when |residual| <= tolerance."""
    explained = sum((s.signed_delta for s in steps if s.driver_id != RESIDUAL_DRIVER), Decimal(0))
    residual = closing.value - opening.value - explained
    return residual, ("closed" if abs(residual) <= tolerance else "open")


def verify_bridge(pair: ComparablePair, steps: Sequence[WalkStep]) -> Walk:
    """Append the residual step and prove the bridge foots exactly at unrounded grain."""
    if not steps:
        raise ValidationError(f"walk {pair.walk_id}: no steps to verify")
    residual, status = reconcile_walk(pair.opening, pair.closing, steps, pair.tolerance)
    res_step = WalkStep(len(steps) + 1, RESIDUAL_DRIVER, residual,
                        "within_tolerance" if status == "closed" else "open", None, pair.closing.value)
    all_steps = tuple(steps) + (res_step,)
    footing = pair.opening.value + sum((s.signed_delta for s in all_steps), Decimal(0))
    if footing != pair.closing.value:
        raise WalkError(f"walk {pair.walk_id}: bridge does not foot ({footing} != {pair.closing.value})")
    return Walk(pair.walk_id, pair.opening, pair.closing, all_steps, residual, status,
                pair.tolerance, pair.escalation_threshold, pair.residual_owner)


def rank_open_items(walk: Walk) -> List[dict]:
    """Residual first when open, then explained drivers by absolute size (share of gross movement)."""
    gross = sum((abs(s.signed_delta) for s in walk.steps), Decimal(0)) or Decimal(1)
    items: List[dict] = []
    if walk.status == "open":
        items.append({"driver_id": RESIDUAL_DRIVER, "signed_delta": walk.residual,
                      "share_of_gross": abs(walk.residual) / gross,
                      "reason": f"unexplained remainder exceeds tolerance; owner {walk.residual_owner}"})
    explained = [s for s in walk.steps if s.driver_id != RESIDUAL_DRIVER]
    for s in sorted(explained, key=lambda s: (-abs(s.signed_delta), s.driver_order)):
        items.append({"driver_id": s.driver_id, "signed_delta": s.signed_delta,
                      "share_of_gross": abs(s.signed_delta) / gross,
                      "reason": f"explained step; evidence run {s.counterfactual_run_id}"})
    for i, it in enumerate(items, 1):
        it["priority"] = i
    return items


def comparability_findings(pair: ComparablePair) -> List[str]:
    """Leads, not causes: differences between the final counterfactual and the closing run."""
    last, c = pair.substitutions[-1], pair.closing
    out = []
    if last.engine_version != c.engine_version:
        out.append(f"engine version differs: final counterfactual {last.counterfactual_run_id} used {last.engine_version}, "
                   f"closing run {c.run_id} used {c.engine_version}")
    if last.assumption_set != c.assumption_set:
        out.append(f"assumption set differs: final counterfactual {last.counterfactual_run_id} used {last.assumption_set}, "
                   f"closing run {c.run_id} used {c.assumption_set}")
    return out


def next_evidence(pair: ComparablePair) -> List[str]:
    last, c = pair.substitutions[-1], pair.closing
    out = []
    if last.engine_version != c.engine_version:
        out.append(f"discriminating rerun: inputs of {last.counterfactual_run_id} on engine {c.engine_version}, assumption set {last.assumption_set}")
    if last.assumption_set != c.assumption_set:
        out.append(f"discriminating rerun: inputs of {last.counterfactual_run_id} with assumption set {c.assumption_set}, engine {last.engine_version}")
    out += ["run inventory entries for the opening, closing and counterfactual runs",
            "parameter-change notice(s) effective on or before the closing business date",
            "previous and current signed packs, with the reissue record if the close was reissued"]
    return out


def draft_issue(walk: Walk, findings: Optional[List[str]] = None, evidence_requests: Optional[List[str]] = None) -> Optional[dict]:
    """An issue record for an open walk; None for a closed one."""
    if walk.status == "closed":
        return None
    severity = "escalate" if abs(walk.residual) > walk.escalation_threshold else "investigate"
    last = [s for s in walk.steps if s.driver_id != RESIDUAL_DRIVER][-1]
    return {
        "issue_id": f"{walk.walk_id}-RESIDUAL",
        "severity": severity,
        "owner": walk.residual_owner,
        "summary": (f"Walk {walk.walk_id} leaves {fmt(walk.residual)} {walk.closing.unit} unexplained "
                    f"(tolerance {walk.tolerance}, escalation threshold {walk.escalation_threshold})"),
        "evidence": {
            "opening_run": walk.opening.run_id, "opening_value": str(walk.opening.value),
            "closing_run": walk.closing.run_id, "closing_value": str(walk.closing.value),
            "last_counterfactual_run": last.counterfactual_run_id,
            "last_counterfactual_value": str(last.cumulative), "residual": str(walk.residual),
        },
        "leads": list(findings or []),
        "next_evidence": list(evidence_requests or []),
        "causal_claim_permitted": False,
        "sign_off_allowed": False,
    }


def draft_walk(walk: Walk, ranked: List[dict], issue: Optional[dict], findings: Optional[List[str]] = None) -> str:
    o, c = walk.opening, walk.closing
    lines = [
        f"MOVEMENT WALK {walk.walk_id}",
        f"metric {c.metric_id} | scenario {c.scenario_id} | entity {c.entity_id} | basis {c.basis_id} | unit {c.unit}",
        f"  opening  {o.run_id:<22} business date {o.as_of_date}   {fmt(o.value)}",
    ]
    for s in walk.steps:
        tag = s.counterfactual_run_id or "-"
        lines.append(f"  {s.driver_order:>2} {s.driver_id:<14} {fmt(s.signed_delta):>8}  -> {fmt(s.cumulative):>7}  [{s.residual_status}; {tag}]")
    lines.append(f"  closing  {c.run_id:<22} business date {c.as_of_date}   {fmt(c.value)}")
    if walk.status == "closed":
        lines.append(f"STATUS: CLOSED (|residual| {abs(walk.residual)} <= tolerance {walk.tolerance}); may proceed to reviewer")
    else:
        lines.append(f"STATUS: OPEN (|residual| {abs(walk.residual)} > tolerance {walk.tolerance}); NOT FOR SIGN-OFF")
        lines.append(f"ISSUE: {issue['issue_id']} severity={issue['severity']} owner={issue['owner']}")
    for f in findings or []:
        lines.append(f"LEAD: {f}")
    if issue:
        for e in issue["next_evidence"]:
            lines.append(f"NEXT EVIDENCE: {e}")
    lines.append("RANKED ITEMS:")
    for it in ranked:
        lines.append(f"  {it['priority']}. {it['driver_id']:<14} {fmt(it['signed_delta']):>8}  share {float(it['share_of_gross']):.1%}  {it['reason']}")
    return "\n".join(lines)
