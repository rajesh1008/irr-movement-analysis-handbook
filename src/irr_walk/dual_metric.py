"""One loan + one deposit: earnings sensitivity versus economic-value sensitivity.

Neutral metric ids: EARN_SENS_12M (institutional labels include IRE, NII sensitivity, earnings at risk)
and EV_SENS (institutional labels include EVS, delta EVE). Each metric keeps its own unit, horizon
and owner. Deliberately tiny: flat annually-compounded curve, parallel shocks, constant balance
sheet, annual cash flows. Floats are acceptable here because results are compared with tolerance.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import ValidationError

EARN_METRIC = "EARN_SENS_12M"
VALUE_METRIC = "EV_SENS"


def load_fixture(path) -> dict:
    with open(Path(path), encoding="utf-8") as fh:
        fx = json.load(fh)
    if not fx.get("positions"):
        raise ValidationError("fixture has no positions")
    for p in fx["positions"]:
        if p.get("side") not in ("asset", "liability"):
            raise ValidationError(f"position {p.get('position_id')}: side must be asset or liability")
        if p.get("balance", 0) <= 0:
            raise ValidationError(f"position {p.get('position_id')}: balance must be positive")
    for m in (EARN_METRIC, VALUE_METRIC):
        meta = fx.get("metrics", {}).get(m, {})
        if not all(meta.get(k) for k in ("unit", "horizon", "owner")):
            raise ValidationError(f"metric {m}: unit, horizon and owner must all be stated")
    return fx


def _cashflows(pos: dict, treatment: str) -> List[tuple]:
    b, kind = float(pos["balance"]), pos["rate_type"]
    if kind == "fixed":
        n, c = int(pos["maturity_years"]), b * float(pos["rate"])
        return [(t, c + (b if t == n else 0.0)) for t in range(1, n + 1)]
    if kind == "administered":
        if treatment == "contractual":
            return [(0, b)]                      # repayable on demand: PV equals balance
        n, c = int(pos["behavioural_maturity_years"]), b * float(pos["rate"])
        return [(t, c + (b if t == n else 0.0)) for t in range(1, n + 1)]
    if kind == "floating" and float(pos.get("reset_years", 0)) == 0:
        return [(0, b)]                          # resets overnight: PV equals balance
    raise ValidationError(f"position {pos.get('position_id')}: unsupported rate_type {kind!r}")


def present_value(pos: dict, rate: float, treatment: str = "behavioural") -> float:
    return sum(cf / (1.0 + rate) ** t for t, cf in _cashflows(pos, treatment))


def economic_value(positions: List[dict], rate: float, treatment: str = "behavioural") -> float:
    """Discounted receipts on assets less discounted payments on liabilities."""
    return sum((1 if p["side"] == "asset" else -1) * present_value(p, rate, treatment) for p in positions)


def value_sensitivity(positions: List[dict], base_rate: float, shock_bp: float,
                      treatment: str = "behavioural") -> float:
    """Shock-minus-base economic value."""
    s = shock_bp / 10000.0
    return economic_value(positions, base_rate + s, treatment) - economic_value(positions, base_rate, treatment)


def earnings_sensitivity(positions: List[dict], shock_bp: float, horizon_years: float = 1.0) -> float:
    """Shock-minus-base net interest income over the horizon; instantaneous parallel shock, constant balance sheet."""
    s, total = shock_bp / 10000.0, 0.0
    for p in positions:
        sign = 1.0 if p["side"] == "asset" else -1.0
        kind = p["rate_type"]
        if kind == "fixed":
            exposure = max(0.0, horizon_years - float(p["maturity_years"]))   # reprices only at maturity
        elif kind == "administered":
            exposure = horizon_years * float(p["beta"])                      # pass-through share, immediate
        elif kind == "floating":
            exposure = max(0.0, horizon_years - float(p["reset_years"]))
        else:
            raise ValidationError(f"unsupported rate_type {kind!r}")
        total += sign * float(p["balance"]) * s * exposure
    return total


def revalue_counterfactual(fixture: dict, metric: str, shock_bp: float,
                           overrides: Optional[Dict[str, Any]] = None) -> float:
    """Revalue the fixture with selected inputs swapped: the primitive behind every walk step."""
    overrides = overrides or {}
    positions = copy.deepcopy(fixture["positions"])
    for p in positions:
        p.update(overrides.get("positions", {}).get(p["position_id"], {}))
    treatment = overrides.get("deposit_treatment", fixture.get("deposit_treatment", "behavioural"))
    base = float(overrides.get("base_rate", fixture["base_rate"]))
    if metric == EARN_METRIC:
        return earnings_sensitivity(positions, shock_bp, float(fixture.get("horizon_years", 1.0)))
    if metric == VALUE_METRIC:
        return value_sensitivity(positions, base, shock_bp, treatment)
    raise ValidationError(f"unknown metric {metric!r}")


def dual_metric_report(fixture: dict) -> dict:
    out = {}
    for shock in fixture["scenarios_bp"]:
        out[f"{shock:+d}bp"] = {
            EARN_METRIC: revalue_counterfactual(fixture, EARN_METRIC, shock),
            VALUE_METRIC + "_behavioural": revalue_counterfactual(fixture, VALUE_METRIC, shock, {"deposit_treatment": "behavioural"}),
            VALUE_METRIC + "_contractual": revalue_counterfactual(fixture, VALUE_METRIC, shock, {"deposit_treatment": "contractual"}),
        }
    return out
