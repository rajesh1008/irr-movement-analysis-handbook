"""irr_walk: auditable movement analysis ("walks") for interest rate risk measures.

Starter package for The Interest Rate Risk Movement Analysis Handbook
by Rajesh Ranjan Mahapatra (AI Practitioner Playbooks, Book 01).

Reference path: load_comparable_pair -> run_substitutions -> verify_bridge
                -> rank_open_items -> draft_walk
Typed calls: read_snapshot, revalue_counterfactual, reconcile_walk, draft_issue
"""
from .models import (Snapshot, Substitution, ComparablePair, WalkStep, Walk,
                     WalkError, ValidationError, ComparabilityError)
from .io import read_snapshot, load_comparable_pair
from .engine import run_substitutions
from .reconcile import (reconcile_walk, verify_bridge, rank_open_items, draft_issue, draft_walk,
                        comparability_findings, next_evidence, RESIDUAL_DRIVER)
from .workflow import run_workflow, run_workflow_traced, TRANSITIONS
from .dual_metric import (earnings_sensitivity, value_sensitivity, revalue_counterfactual,
                          load_fixture, dual_metric_report, EARN_METRIC, VALUE_METRIC)
from .lab1 import attribute_product
from .routing import route_movements
from . import two_clocks

__version__ = "0.3.0"
