"""run_substitutions: turn an ordered chain of counterfactual runs into signed deltas."""
from __future__ import annotations

from typing import List

from .models import ComparablePair, WalkStep


def run_substitutions(pair: ComparablePair) -> List[WalkStep]:
    """Each delta is counterfactual(k) - counterfactual(k-1), with counterfactual(0) = opening.

    The deltas depend on the order of substitution; the order is part of the walk definition.
    """
    prev = pair.opening.value
    steps: List[WalkStep] = []
    for s in pair.substitutions:
        steps.append(WalkStep(s.driver_order, s.driver_id, s.counterfactual_value - prev,
                              "explained", s.counterfactual_run_id, s.counterfactual_value))
        prev = s.counterfactual_value
    return steps
