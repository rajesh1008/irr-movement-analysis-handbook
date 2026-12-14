"""Typed records for the walk workflow. Money values are Decimal, never float."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Tuple


class WalkError(Exception):
    """A walk could not be produced or does not foot."""


class ValidationError(WalkError):
    """Input rejected: the walk must not be computed from this input."""


class ComparabilityError(ValidationError):
    """Opening and closing runs do not measure the same thing."""


@dataclass(frozen=True)
class Snapshot:
    """One official metric value at its natural grain (run x entity x currency x scenario x metric)."""
    run_id: str
    as_of_date: str      # business date the positions and market data describe
    known_at: str        # timestamp the value became available (observation time)
    basis_id: str        # measurement basis (horizon, balance-sheet assumption)
    entity_id: str
    currency: str
    scenario_id: str
    metric_id: str
    unit: str
    value: Decimal
    engine_version: str = "unknown"
    assumption_set: str = "unknown"
    status: str = "final"


@dataclass(frozen=True)
class Substitution:
    """A counterfactual run: opening state with drivers 1..driver_order swapped to closing values."""
    driver_order: int
    driver_id: str
    counterfactual_run_id: str
    counterfactual_value: Decimal
    lineage: str = ""
    engine_version: str = "unknown"
    assumption_set: str = "unknown"


@dataclass(frozen=True)
class ComparablePair:
    walk_id: str
    opening: Snapshot
    closing: Snapshot
    substitutions: Tuple[Substitution, ...]
    tolerance: Decimal
    escalation_threshold: Decimal
    knowledge_cutoff: Optional[str] = None
    residual_owner: str = "unassigned"


@dataclass(frozen=True)
class WalkStep:
    driver_order: int
    driver_id: str
    signed_delta: Decimal
    residual_status: str          # explained | within_tolerance | open
    counterfactual_run_id: Optional[str]
    cumulative: Decimal           # metric value after this step


@dataclass(frozen=True)
class Walk:
    walk_id: str
    opening: Snapshot
    closing: Snapshot
    steps: Tuple[WalkStep, ...]
    residual: Decimal
    status: str                   # closed | open
    tolerance: Decimal
    escalation_threshold: Decimal
    residual_owner: str = "unassigned"
