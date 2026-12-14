"""read_snapshot and load_comparable_pair: the validation gate of the workflow."""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Union

from .models import ComparabilityError, ComparablePair, Snapshot, Substitution, ValidationError

SNAPSHOT_FIELDS = ("run_id", "as_of_date", "known_at", "basis_id", "entity_id", "currency",
                   "scenario_id", "metric_id", "unit", "value")
COMPARABLE_KEYS = ("basis_id", "entity_id", "currency", "scenario_id", "metric_id", "unit")
RESERVED_DRIVERS = ("UNEXPLAINED",)


def to_decimal(x: Any, what: str) -> Decimal:
    if x is None or isinstance(x, bool):
        raise ValidationError(f"{what}: expected a number, got {x!r}")
    try:
        d = Decimal(str(x))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"{what}: not a number: {x!r}") from exc
    if not d.is_finite():
        raise ValidationError(f"{what}: not finite: {x!r}")
    return d


def read_snapshot(record: Mapping[str, Any]) -> Snapshot:
    """Validate one run record and return a Snapshot, or raise ValidationError."""
    rid = record.get("run_id", "?")
    missing = [k for k in SNAPSHOT_FIELDS if record.get(k) in (None, "")]
    if missing:
        raise ValidationError(f"snapshot {rid}: missing required fields {missing}")
    status = record.get("status", "final")
    if status != "final":
        raise ValidationError(f"snapshot {rid}: status is {status!r}; only 'final' runs may anchor a walk")
    return Snapshot(
        run_id=str(record["run_id"]), as_of_date=str(record["as_of_date"]),
        known_at=str(record["known_at"]), basis_id=str(record["basis_id"]),
        entity_id=str(record["entity_id"]), currency=str(record["currency"]),
        scenario_id=str(record["scenario_id"]), metric_id=str(record["metric_id"]),
        unit=str(record["unit"]), value=to_decimal(record["value"], f"snapshot {rid} value"),
        engine_version=str(record.get("engine_version", "unknown")),
        assumption_set=str(record.get("assumption_set", "unknown")), status=status,
    )


def _load(source: Union[str, Path, Mapping[str, Any]]) -> dict:
    if isinstance(source, Mapping):
        return dict(source)
    with open(Path(source), encoding="utf-8") as fh:
        return json.load(fh)


def load_comparable_pair(source: Union[str, Path, Mapping[str, Any]]) -> ComparablePair:
    """Load a walk definition and reject anything that is not a like-for-like pair."""
    data = _load(source)
    for key in ("walk_id", "opening_run", "closing_run", "substitutions"):
        if key not in data:
            raise ValidationError(f"walk definition missing {key!r}")
    walk_id = str(data["walk_id"])
    opening = read_snapshot(data["opening_run"])
    closing = read_snapshot(data["closing_run"])
    mismatched = {k: (getattr(opening, k), getattr(closing, k))
                  for k in COMPARABLE_KEYS if getattr(opening, k) != getattr(closing, k)}
    if mismatched:
        raise ComparabilityError(f"walk {walk_id}: opening and closing runs are not comparable: {mismatched}")
    if opening.run_id == closing.run_id:
        raise ComparabilityError(f"walk {walk_id}: opening and closing are the same run")
    if closing.as_of_date <= opening.as_of_date:
        raise ComparabilityError(f"walk {walk_id}: closing business date {closing.as_of_date} is not after opening {opening.as_of_date}")
    cutoff = data.get("knowledge_cutoff")
    if cutoff:
        for snap in (opening, closing):
            if snap.known_at > cutoff:
                raise ValidationError(f"snapshot {snap.run_id}: known_at {snap.known_at} is after the knowledge cutoff {cutoff}")
    subs = []
    for i, raw in enumerate(data["substitutions"]):
        for k in ("driver_order", "driver_id", "counterfactual_run_id", "counterfactual_value"):
            if raw.get(k) in (None, ""):
                raise ValidationError(f"walk {walk_id}: substitution #{i + 1} missing {k!r}")
        subs.append(Substitution(
            driver_order=int(raw["driver_order"]), driver_id=str(raw["driver_id"]),
            counterfactual_run_id=str(raw["counterfactual_run_id"]),
            counterfactual_value=to_decimal(raw["counterfactual_value"], f"substitution #{i + 1} value"),
            lineage=str(raw.get("lineage", "")),
            engine_version=str(raw.get("engine_version", "unknown")),
            assumption_set=str(raw.get("assumption_set", "unknown"))))
    if not subs:
        raise ValidationError(f"walk {walk_id}: no substitutions; a walk needs at least one driver")
    subs.sort(key=lambda s: s.driver_order)
    orders = [s.driver_order for s in subs]
    if orders != list(range(1, len(subs) + 1)):
        raise ValidationError(f"walk {walk_id}: driver_order must run 1..n without gaps or duplicates, got {orders}")
    ids = [s.driver_id for s in subs]
    if len(set(ids)) != len(ids):
        raise ValidationError(f"walk {walk_id}: duplicate driver_id in {ids}")
    for r in RESERVED_DRIVERS:
        if r in ids:
            raise ValidationError(f"walk {walk_id}: driver_id {r!r} is reserved for the residual")
    tol = to_decimal(data.get("tolerance", "0"), "tolerance")
    esc = to_decimal(data.get("escalation_threshold", tol), "escalation_threshold")
    if tol < 0 or esc < tol:
        raise ValidationError(f"walk {walk_id}: need 0 <= tolerance <= escalation_threshold, got {tol}, {esc}")
    owner = str(data.get("residual_owner") or "")
    if not owner:
        raise ValidationError(f"walk {walk_id}: residual_owner is required; an unowned residual cannot be routed")
    return ComparablePair(walk_id, opening, closing, tuple(subs), tol, esc, cutoff, owner)
