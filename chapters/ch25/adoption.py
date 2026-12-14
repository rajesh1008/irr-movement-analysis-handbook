"""Chapter 25: desk adoption (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Desk time study, unit economics, surge/capacity-binding simulation, crossover derivation, and lifecycle rollout gates
comparing four operating routes (manual, rules_only, statistical, assisted) on identical held-out daily snapshot pairs.

Core mechanisms:
- Exact Fraction unit economics per correctly resolved snapshot pair, splitting unattended runtime, analyst touch time,
  exception investigation, rework, escalation, follow-up questions, and queue delay.
- Acceptance challenge (reopened-denominator check): includes all reopened investigation effort in the numerator while
  keeping the denominator anchored to unique original correctly resolved pairs, exposing the exact flattery bias created
  when reopened investigations are excluded or double-counted as new resolved pairs.
- Surge / capacity-binding simulation (u = 0.05..0.60): computes exact reviewer capacity walls (needs_extra_reviewer) and
  exact analytical crossover points where the assisted route loses its cost and time advantage over rules_only.
- Shadow-mode, production release, rollback, and decommission decision-gate evaluator (enforcing mandatory retention of
  the deterministic rules_only fallback).

All data and parameters are synthetic teaching data denominated in XTS.
"""
from __future__ import annotations

import argparse
import csv
import json
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl

fmt = bl.fmt

ROUTES = ("manual", "rules_only", "statistical", "assisted")


class AdoptionError(ValueError):
    """Invalid desk adoption configuration, data, or gate request."""


def _csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _ceil_div(x: F, y: F) -> int:
    q = x / y
    if q <= 0:
        return 0
    return (q.numerator + q.denominator - 1) // q.denominator


def _linear_crossover(a0: F, a1: F, b0: F, b1: F) -> F | None:
    """Solve a0 + a1*u = b0 + b1*u for exact Fraction u (returns None if parallel)."""
    denom = a1 - b1
    if denom == 0:
        return None
    return (b0 - a0) / denom


def evaluate_rollout_gate(gate_type: str, metrics: dict, gate_policy: dict) -> dict:
    """Evaluate a shadow-mode, release, rollback, or decommission lifecycle gate using exact Fractions."""
    if gate_type not in gate_policy:
        raise AdoptionError(f"unknown gate type: {gate_type}")
    pol = gate_policy[gate_type]
    failed: list[str] = []

    if gate_type == "SHADOW_TO_PILOT":
        if int(metrics["shadow_days"]) < int(pol["min_shadow_days"]):
            failed.append(f"shadow_days {metrics['shadow_days']} < {pol['min_shadow_days']}")
        if int(metrics["critical_errors"]) > int(pol["max_critical_errors"]):
            failed.append(f"critical_errors {metrics['critical_errors']} > {pol['max_critical_errors']}")
        if F(metrics["recall"]) < F(pol["min_recall"]):
            failed.append(f"recall {fmt(F(metrics['recall']) * 100, 1)}% < {fmt(F(pol['min_recall']) * 100, 1)}%")
        if F(metrics["precision"]) < F(pol["min_precision"]):
            failed.append(f"precision {fmt(F(metrics['precision']) * 100, 1)}% < {fmt(F(pol['min_precision']) * 100, 1)}%")
        if F(metrics["reopened_rate"]) > F(pol["max_reopened_rate"]):
            failed.append(f"reopened_rate {fmt(F(metrics['reopened_rate']) * 100, 1)}% > {fmt(F(pol['max_reopened_rate']) * 100, 1)}%")
        if pol["require_fallback_drill_passed"] and not bool(metrics["fallback_drill_passed"]):
            failed.append("fallback_drill_passed is False")
        passed = len(failed) == 0
        return {
            "gate": gate_type,
            "passed": passed,
            "decision": "APPROVE_PILOT" if passed else "HOLD_IN_SHADOW",
            "failed_checks": failed,
            "recommended_action": "Advance to controlled desk pilot" if passed else "Remain in shadow mode and remediate",
        }

    if gate_type == "PILOT_TO_RELEASE":
        if int(metrics["pilot_pairs"]) < int(pol["min_pilot_pairs"]):
            failed.append(f"pilot_pairs {metrics['pilot_pairs']} < {pol['min_pilot_pairs']}")
        if pol["require_positive_honest_net_savings"] and F(metrics["honest_net_savings_xts_per_pair"]) <= 0:
            failed.append(f"honest_net_savings_xts_per_pair {metrics['honest_net_savings_xts_per_pair']} <= 0")
        if F(metrics["peak_reviewer_utilization"]) > F(pol["max_peak_reviewer_utilization"]):
            failed.append(
                f"peak_reviewer_utilization {fmt(F(metrics['peak_reviewer_utilization']) * 100, 1)}% > "
                f"{fmt(F(pol['max_peak_reviewer_utilization']) * 100, 1)}%"
            )
        if int(metrics["stale_rcsa_controls"]) > int(pol["max_stale_rcsa_controls"]):
            failed.append(f"stale_rcsa_controls {metrics['stale_rcsa_controls']} > {pol['max_stale_rcsa_controls']}")
        if pol["require_sr26_2_governance_signed"] and not bool(metrics["sr26_2_governance_signed"]):
            failed.append("sr26_2_governance_signed is False")
        if int(metrics["unacked_escalations"]) > int(pol["max_unacked_escalations"]):
            failed.append(f"unacked_escalations {metrics['unacked_escalations']} > {pol['max_unacked_escalations']}")
        passed = len(failed) == 0
        return {
            "gate": gate_type,
            "passed": passed,
            "decision": "APPROVE_RELEASE" if passed else "BLOCK_RELEASE",
            "failed_checks": failed,
            "recommended_action": "Promote to desk production with live rollback monitors" if passed else "Block production release until all gates clear",
        }

    if gate_type == "ROLLBACK_TRIGGER":
        if F(metrics["uncertain_fraction_u"]) > F(pol["max_uncertain_fraction_u"]):
            failed.append(
                f"uncertain_fraction_u {fmt(F(metrics['uncertain_fraction_u']) * 100, 1)}% > "
                f"{fmt(F(pol['max_uncertain_fraction_u']) * 100, 1)}% crossover threshold"
            )
        if F(metrics["reopened_rate"]) > F(pol["max_reopened_rate"]):
            failed.append(
                f"reopened_rate {fmt(F(metrics['reopened_rate']) * 100, 1)}% > "
                f"{fmt(F(pol['max_reopened_rate']) * 100, 1)}%"
            )
        if int(metrics["critical_errors"]) > int(pol["max_critical_errors"]):
            failed.append(f"critical_errors {metrics['critical_errors']} > {pol['max_critical_errors']}")
        if int(metrics["consecutive_capacity_breach_days"]) > int(pol["max_consecutive_capacity_breach_days"]):
            failed.append(
                f"consecutive_capacity_breach_days {metrics['consecutive_capacity_breach_days']} > "
                f"{pol['max_consecutive_capacity_breach_days']}"
            )
        if F(metrics["assistant_error_rate"]) > F(pol["max_assistant_error_rate"]):
            failed.append(
                f"assistant_error_rate {fmt(F(metrics['assistant_error_rate']) * 100, 1)}% > "
                f"{fmt(F(pol['max_assistant_error_rate']) * 100, 1)}%"
            )
        tripped = len(failed) > 0
        return {
            "gate": gate_type,
            "passed": not tripped,
            "rollback_triggered": tripped,
            "decision": "ROLLBACK_TO_RULES_ONLY" if tripped else "CONTINUE_PRODUCTION",
            "failed_checks": failed,
            "recommended_action": "Switch immediately to deterministic rules_only fallback" if tripped else "Continue normal assisted operation",
        }

    if gate_type == "DECOMMISSION_GATE":
        target = metrics["target_route"]
        if target in pol["protected_fallback_routes"]:
            failed.append(f"FALLBACK-RETENTION-REQUIRED: cannot decommission mandatory deterministic fallback route '{target}'")
        if int(metrics["clean_production_days"]) < int(pol["min_clean_production_days"]):
            failed.append(f"clean_production_days {metrics['clean_production_days']} < {pol['min_clean_production_days']}")
        if pol["require_audit_archive_verified"] and not bool(metrics["audit_archive_verified"]):
            failed.append("audit_archive_verified is False")
        if pol["require_fallback_hot_and_tested"] and not bool(metrics["fallback_hot_and_tested"]):
            failed.append("fallback_hot_and_tested is False")
        passed = len(failed) == 0
        return {
            "gate": gate_type,
            "passed": passed,
            "decision": "APPROVE_DECOMMISSION" if passed else "BLOCK_DECOMMISSION",
            "failed_checks": failed,
            "recommended_action": f"Archive and retire route '{target}'" if passed else f"Retain route '{target}' in active inventory",
        }

    raise AdoptionError(f"unhandled gate type: {gate_type}")


class DeskStudy:
    """Chapter 25 desk time study, unit economics, surge capacity, and rollout gate engine."""

    def __init__(self, folder: str | Path = "data/ch25"):
        self.folder = Path(folder)
        self.params = json.loads((self.folder / "route_params.json").read_text(encoding="utf-8"))
        self.cases = _csv(self.folder / "cases.csv")
        self.rollout_cfg = json.loads((self.folder / "rollout_scenarios.json").read_text(encoding="utf-8"))
        self.routes = tuple(self.params["routes"])
        self.analyst_rate = F(self.params["rates"]["analyst_rate_xts_per_min"])
        self.senior_rate = F(self.params["rates"]["senior_rate_xts_per_min"])
        self.compute_rate = F(self.params["rates"]["compute_rate_xts_per_min"])
        self.delay_rate = F(self.params["rates"]["delay_sla_cost_xts_per_min"])

        # Validate identical held-out snapshot pairs across all routes
        by_route: dict[str, set[str]] = {r: set() for r in self.routes}
        for row in self.cases:
            rt = row["route"]
            if rt not in by_route:
                raise AdoptionError(f"unknown route in cases.csv: {rt}")
            if row["pair_id"] in by_route[rt]:
                raise AdoptionError(f"duplicate pair_id {row['pair_id']} for route {rt}")
            by_route[rt].add(row["pair_id"])
        ref_pairs = by_route[self.routes[0]]
        for rt in self.routes[1:]:
            if by_route[rt] != ref_pairs:
                raise AdoptionError(f"route {rt} does not share identical held-out pair set with {self.routes[0]}")
        self.pair_ids = sorted(ref_pairs)

    # ------------------------------------------------------------------ unit economics on held-out cases
    def _route_rows(self, route: str) -> list[dict[str, str]]:
        if route not in self.routes:
            raise AdoptionError(f"unknown route: {route}")
        return [r for r in self.cases if r["route"] == route]

    def unit_economics(self, route: str | None = None) -> dict[str, dict]:
        targets = (route,) if route is not None else self.routes
        out: dict[str, dict] = {}
        for rt in targets:
            rows = self._route_rows(rt)
            n_total = len(rows)
            n_init_closed = sum(1 for r in rows if r["initial_closed"] == "Y")
            n_reopened = sum(1 for r in rows if r["reopened"] == "Y")
            n_correct = sum(1 for r in rows if r["correctly_resolved"] == "Y")
            if n_correct == 0:
                raise AdoptionError(f"route {rt} has zero correctly resolved pairs")

            unattended = sum((F(r["unattended_runtime_min"]) for r in rows), F(0))
            touch = sum((F(r["analyst_touch_min"]) for r in rows), F(0))
            exception = sum((F(r["exception_investigation_min"]) for r in rows), F(0))
            init_rework = sum((F(r["rework_min"]) for r in rows), F(0))
            init_esc = sum((F(r["escalation_min"]) for r in rows), F(0))
            init_follow = sum((F(r["followup_min"]) for r in rows), F(0))
            queue = sum((F(r["queue_delay_min"]) for r in rows), F(0))

            reopen_rework = sum((F(r["reopen_rework_min"]) for r in rows), F(0))
            reopen_esc = sum((F(r["reopen_escalation_min"]) for r in rows), F(0))
            reopen_follow = sum((F(r["reopen_followup_min"]) for r in rows), F(0))

            rework = init_rework + reopen_rework
            escalation = init_esc + reopen_esc
            followup = init_follow + reopen_follow
            reopen_human = reopen_rework + reopen_esc + reopen_follow

            initial_human = touch + exception + init_rework + init_esc + init_follow
            total_human = touch + exception + rework + escalation + followup
            total_elapsed = unattended + total_human + queue

            tool_cost_per_pair = F(self.params["per_pair_tool_cost_xts"][rt])
            total_tool_cost = tool_cost_per_pair * n_total
            total_compute_cost = unattended * self.compute_rate
            total_delay_cost = queue * self.delay_rate

            initial_labor_cost = (touch + exception + init_rework + init_follow) * self.analyst_rate + init_esc * self.senior_rate
            reopen_labor_cost = (reopen_rework + reopen_follow) * self.analyst_rate + reopen_esc * self.senior_rate
            total_labor_cost = initial_labor_cost + reopen_labor_cost

            initial_cost_xts = initial_labor_cost + total_compute_cost + total_tool_cost + total_delay_cost
            total_cost_xts = total_labor_cost + total_compute_cost + total_tool_cost + total_delay_cost

            denom_honest = F(n_correct)
            out[rt] = {
                "route": rt,
                "total_pairs": n_total,
                "initial_closed": n_init_closed,
                "reopened_count": n_reopened,
                "reopened_rate": F(n_reopened, n_total),
                "correctly_resolved": n_correct,
                "resolution_accuracy": F(n_correct, n_total),
                # Total minutes
                "unattended_runtime_min": unattended,
                "analyst_touch_min": touch,
                "exception_investigation_min": exception,
                "initial_rework_min": init_rework,
                "reopen_rework_min": reopen_rework,
                "rework_min": rework,
                "initial_escalation_min": init_esc,
                "reopen_escalation_min": reopen_esc,
                "escalation_min": escalation,
                "initial_followup_min": init_follow,
                "reopen_followup_min": reopen_follow,
                "followup_min": followup,
                "queue_delay_min": queue,
                "initial_human_min": initial_human,
                "reopen_human_min": reopen_human,
                "total_human_min": total_human,
                "total_elapsed_min": total_elapsed,
                # Total costs (XTS)
                "initial_cost_xts": initial_cost_xts,
                "reopen_cost_xts": reopen_labor_cost,
                "total_cost_xts": total_cost_xts,
                # Honest per-correctly-resolved-pair metrics (reopened included in numerator, original unique denominator)
                "unattended_per_resolved": unattended / denom_honest,
                "touch_per_resolved": touch / denom_honest,
                "exception_per_resolved": exception / denom_honest,
                "rework_per_resolved": rework / denom_honest,
                "escalation_per_resolved": escalation / denom_honest,
                "followup_per_resolved": followup / denom_honest,
                "queue_per_resolved": queue / denom_honest,
                "human_min_per_resolved": total_human / denom_honest,
                "elapsed_min_per_resolved": total_elapsed / denom_honest,
                "cost_xts_per_resolved": total_cost_xts / denom_honest,
            }
        return out

    # ------------------------------------------------------------------ acceptance challenge: reopened denominator
    def reopened_denominator_comparison(self) -> dict[str, dict]:
        """Compare honest original-denominator accounting vs naive exclusion and double-counted denominator."""
        ue = self.unit_economics()
        out: dict[str, dict] = {}
        for rt, m in ue.items():
            honest_min = m["human_min_per_resolved"]
            honest_cost = m["cost_xts_per_resolved"]

            naive_denom = F(m["initial_closed"])
            naive_min = m["initial_human_min"] / naive_denom
            naive_cost = m["initial_cost_xts"] / naive_denom

            dbl_denom = F(m["correctly_resolved"] + m["reopened_count"])
            dbl_min = m["total_human_min"] / dbl_denom
            dbl_cost = m["total_cost_xts"] / dbl_denom

            flattery_min = honest_min - naive_min
            flattery_cost = honest_cost - naive_cost
            flattery_min_pct = flattery_min / honest_min
            flattery_cost_pct = flattery_cost / honest_cost

            out[rt] = {
                "route": rt,
                "reopened_count": m["reopened_count"],
                "honest_denominator": m["correctly_resolved"],
                "naive_denominator": m["initial_closed"],
                "double_counted_denominator": m["correctly_resolved"] + m["reopened_count"],
                "honest_human_min_per_resolved": honest_min,
                "naive_human_min_per_resolved": naive_min,
                "double_counted_human_min_per_resolved": dbl_min,
                "honest_cost_xts_per_resolved": honest_cost,
                "naive_cost_xts_per_resolved": naive_cost,
                "double_counted_cost_xts_per_resolved": dbl_cost,
                "flattery_min_per_pair": flattery_min,
                "flattery_cost_xts_per_pair": flattery_cost,
                "flattery_min_pct": flattery_min_pct,
                "flattery_cost_pct": flattery_cost_pct,
                "double_count_understatement_cost_xts": honest_cost - dbl_cost,
            }
        return out

    # ------------------------------------------------------------------ surge / capacity-binding & exact crossovers
    def _route_linear_coefficients(self, route: str) -> dict[str, F]:
        prof = self.params["surge_model"]["profiles"][route]
        tool = F(self.params["per_pair_tool_cost_xts"][route])

        def _agg(bucket: dict[str, str]) -> tuple[F, F, F]:
            unatt = F(bucket["unattended_runtime_min"])
            touch = F(bucket["analyst_touch_min"])
            exc = F(bucket["exception_investigation_min"])
            rew = F(bucket["rework_min"])
            esc = F(bucket["escalation_min"])
            fol = F(bucket["followup_min"])
            human = touch + exc + rew + esc + fol
            cost = (touch + exc + rew + fol) * self.analyst_rate + esc * self.senior_rate + unatt * self.compute_rate + tool
            return unatt, human, cost

        u0, h0, c0 = _agg(prof["clear"])
        u1, h1, c1 = _agg(prof["uncertain"])
        return {
            "unattended_clear": u0,
            "unattended_slope": u1 - u0,
            "human_clear": h0,
            "human_uncertain": h1,
            "human_slope": h1 - h0,
            "cost_clear": c0,
            "cost_uncertain": c1,
            "cost_slope": c1 - c0,
        }

    def surge_sweep(
        self,
        u_values: list[F | str] | None = None,
        *,
        daily_volume: int | None = None,
        base_reviewers: int | None = None,
        reviewer_shift_min: int | None = None,
    ) -> dict:
        sm = self.params["surge_model"]
        V = F(sm["daily_volume"] if daily_volume is None else daily_volume)
        base_rev = int(sm["base_reviewers"] if base_reviewers is None else base_reviewers)
        shift_min = F(sm["reviewer_shift_min"] if reviewer_shift_min is None else reviewer_shift_min)
        capacity_min = F(base_rev) * shift_min
        us = [F(x) for x in (sm["u_values"] if u_values is None else u_values)]

        coeffs = {rt: self._route_linear_coefficients(rt) for rt in self.routes}

        # Exact capacity-wall thresholds u_cap where V * (h0 + h_slope * u) = capacity_min
        cap_per_pair = capacity_min / V
        capacity_thresholds: dict[str, dict] = {}
        for rt in self.routes:
            c = coeffs[rt]
            h0, hs = c["human_clear"], c["human_slope"]
            if hs == 0:
                u_cap = None
                already_over = h0 > cap_per_pair
            else:
                u_cap = (cap_per_pair - h0) / hs
                already_over = h0 > cap_per_pair
            capacity_thresholds[rt] = {
                "route": rt,
                "human_clear_min": h0,
                "human_slope_min": hs,
                "capacity_min_per_pair": cap_per_pair,
                "u_capacity_exact": u_cap,
                "over_capacity_at_u_zero": already_over,
                "effective_u_wall": F(0) if already_over else u_cap,
            }

        # Exact analytical crossovers (assisted vs rules_only, assisted vs statistical, statistical vs rules_only)
        def _pair_cross(r1: str, r2: str) -> dict:
            c1, c2 = coeffs[r1], coeffs[r2]
            u_t = _linear_crossover(c1["human_clear"], c1["human_slope"], c2["human_clear"], c2["human_slope"])
            u_c = _linear_crossover(c1["cost_clear"], c1["cost_slope"], c2["cost_clear"], c2["cost_slope"])
            t_tie = c1["human_clear"] + c1["human_slope"] * u_t if u_t is not None else None
            c_tie = c1["cost_clear"] + c1["cost_slope"] * u_c if u_c is not None else None
            return {
                "pair": f"{r1}_vs_{r2}",
                "u_time_crossover": u_t,
                "time_tie_min_per_pair": t_tie,
                "time_tie_daily_min": (t_tie * V) if t_tie is not None else None,
                "u_cost_crossover": u_c,
                "cost_tie_xts_per_pair": c_tie,
                "cost_tie_daily_xts": (c_tie * V) if c_tie is not None else None,
            }

        crossovers = {
            "assisted_vs_rules_only": _pair_cross("assisted", "rules_only"),
            "assisted_vs_statistical": _pair_cross("assisted", "statistical"),
            "statistical_vs_rules_only": _pair_cross("statistical", "rules_only"),
        }

        points: list[dict] = []
        for u in us:
            row_routes: dict[str, dict] = {}
            for rt in self.routes:
                c = coeffs[rt]
                unatt = c["unattended_clear"] + c["unattended_slope"] * u
                human = c["human_clear"] + c["human_slope"] * u
                cost = c["cost_clear"] + c["cost_slope"] * u
                daily_human = V * human
                daily_cost = V * cost
                util = daily_human / capacity_min
                needs_extra = daily_human > capacity_min
                rev_req = _ceil_div(daily_human, shift_min)
                backlog = max(F(0), daily_human - capacity_min)
                avg_q_delay = backlog / F(2)
                row_routes[rt] = {
                    "route": rt,
                    "u": u,
                    "unattended_min_per_pair": unatt,
                    "human_min_per_pair": human,
                    "cost_xts_per_pair": cost,
                    "daily_human_min": daily_human,
                    "daily_cost_xts": daily_cost,
                    "utilization": util,
                    "needs_extra_reviewer": needs_extra,
                    "reviewers_required": rev_req,
                    "backlog_min": backlog,
                    "avg_queue_delay_min": avg_q_delay,
                }

            best_time = min(self.routes, key=lambda r: (row_routes[r]["human_min_per_pair"], r))
            best_cost = min(self.routes, key=lambda r: (row_routes[r]["cost_xts_per_pair"], r))
            assisted_worse_time = row_routes["assisted"]["human_min_per_pair"] > row_routes["rules_only"]["human_min_per_pair"]
            assisted_worse_cost = row_routes["assisted"]["cost_xts_per_pair"] > row_routes["rules_only"]["cost_xts_per_pair"]
            points.append(
                {
                    "u": u,
                    "routes": row_routes,
                    "best_time_route": best_time,
                    "best_cost_route": best_cost,
                    "assisted_exceeds_rules_time": assisted_worse_time,
                    "assisted_exceeds_rules_cost": assisted_worse_cost,
                    "fallback_to_rules_only_advised": assisted_worse_time or row_routes["assisted"]["needs_extra_reviewer"],
                }
            )

        return {
            "daily_volume": int(V),
            "base_reviewers": base_rev,
            "reviewer_shift_min": shift_min,
            "capacity_min_per_day": capacity_min,
            "capacity_min_per_pair": cap_per_pair,
            "capacity_thresholds": capacity_thresholds,
            "crossovers": crossovers,
            "points": points,
        }

    # ------------------------------------------------------------------ rollout gates
    def evaluate_all_rollout_scenarios(self) -> dict[str, dict]:
        pol = self.rollout_cfg["gate_policy"]
        return {
            name: evaluate_rollout_gate(sc["gate"], sc, pol)
            for name, sc in self.rollout_cfg["scenarios"].items()
        }

    def evaluate_gate(self, gate_type: str, metrics: dict) -> dict:
        return evaluate_rollout_gate(gate_type, metrics, self.rollout_cfg["gate_policy"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk adoption")
    ap.add_argument("folder", nargs="?", default="data/ch25")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--reopened-check", action="store_true")
    ap.add_argument("--surge", action="store_true")
    ap.add_argument("--crossover", action="store_true")
    ap.add_argument("--rollout-gate", action="store_true")
    ap.add_argument("--dashboard", action="store_true")
    a = ap.parse_args(argv)

    try:
        ds = DeskStudy(a.folder)

        if a.compare or a.dashboard:
            ue = ds.unit_economics()
            print(f"held-out desk time study ({len(ds.pair_ids)} identical snapshot pairs, exact XTS/resolved pair):")
            for rt in ds.routes:
                m = ue[rt]
                print(
                    f"  {rt:<12} resolved={m['correctly_resolved']:>2}/{m['total_pairs']} reopened={m['reopened_count']:>2} "
                    f"human={fmt(m['human_min_per_resolved'], 2):>6} min/pair "
                    f"elapsed={fmt(m['elapsed_min_per_resolved'], 2):>6} min "
                    f"cost={fmt(m['cost_xts_per_resolved'], 2):>6} XTS/pair"
                )
                print(
                    f"               split (min/pair): unatt={fmt(m['unattended_per_resolved'], 2)} "
                    f"touch={fmt(m['touch_per_resolved'], 2)} exc={fmt(m['exception_per_resolved'], 2)} "
                    f"rework={fmt(m['rework_per_resolved'], 2)} esc={fmt(m['escalation_per_resolved'], 2)} "
                    f"follow={fmt(m['followup_per_resolved'], 2)} queue={fmt(m['queue_per_resolved'], 2)}"
                )

        if a.reopened_check or a.dashboard:
            rc = ds.reopened_denominator_comparison()
            print("acceptance challenge (reopened investigations in original denominator vs naive exclusion & double counting):")
            for rt in ds.routes:
                r = rc[rt]
                print(
                    f"  {rt:<12} reopened={r['reopened_count']:>2} "
                    f"honest={fmt(r['honest_cost_xts_per_resolved'], 2):>6} XTS "
                    f"naive={fmt(r['naive_cost_xts_per_resolved'], 2):>6} XTS "
                    f"flattery=+{fmt(r['flattery_cost_xts_per_pair'], 2):>5} XTS ({fmt(r['flattery_cost_pct'] * 100, 1):>4}%) "
                    f"dbl_denom={fmt(r['double_counted_cost_xts_per_resolved'], 2):>6} XTS"
                )

        if a.surge or a.dashboard:
            sw = ds.surge_sweep()
            print(
                f"surge sweep (V={sw['daily_volume']} pairs/day, capacity={sw['base_reviewers']}x"
                f"{fmt(sw['reviewer_shift_min'], 0)}={fmt(sw['capacity_min_per_day'], 0)} min/day):"
            )
            for pt in sw["points"]:
                u_s = f"{fmt(pt['u'] * 100, 0):>2}%"
                r_m = pt["routes"]["rules_only"]
                a_m = pt["routes"]["assisted"]
                s_m = pt["routes"]["statistical"]
                print(
                    f"  u={u_s}  rules={fmt(r_m['daily_human_min'], 0):>4}m ({fmt(r_m['cost_xts_per_pair'], 2):>6} XTS, extra={str(r_m['needs_extra_reviewer']):<5}) "
                    f"stat={fmt(s_m['daily_human_min'], 0):>4}m "
                    f"assisted={fmt(a_m['daily_human_min'], 0):>4}m ({fmt(a_m['cost_xts_per_pair'], 2):>6} XTS, extra={str(a_m['needs_extra_reviewer']):<5}) "
                    f"best_cost={pt['best_cost_route']:<11} fallback={pt['fallback_to_rules_only_advised']}"
                )

        if a.crossover or a.dashboard:
            sw = ds.surge_sweep()
            cx = sw["crossovers"]["assisted_vs_rules_only"]
            print("exact analytical crossovers & reviewer capacity walls:")
            print(
                f"  assisted vs rules_only COST crossover: u* = {cx['u_cost_crossover']} "
                f"({fmt(cx['u_cost_crossover'] * 100, 2)}%) at {fmt(cx['cost_tie_xts_per_pair'], 2)} XTS/pair"
            )
            print(
                f"  assisted vs rules_only TIME crossover: u* = {cx['u_time_crossover']} "
                f"({fmt(cx['u_time_crossover'] * 100, 2)}%) at {fmt(cx['time_tie_min_per_pair'], 2)} min/pair "
                f"({fmt(cx['time_tie_daily_min'], 0)} min/day)"
            )
            for rt in ds.routes:
                ct = sw["capacity_thresholds"][rt]
                u_wall = ct["effective_u_wall"]
                print(
                    f"  capacity wall {rt:<12}: u_cap = {u_wall} ({fmt(u_wall * 100, 2)}%) "
                    f"over_at_u0={ct['over_capacity_at_u_zero']}"
                )

        if a.rollout_gate or a.dashboard:
            gates = ds.evaluate_all_rollout_scenarios()
            print("lifecycle rollout, rollback, and decommission decision gates:")
            for name, res in gates.items():
                print(
                    f"  {name:<27} gate={res['gate']:<18} decision={res['decision']:<24} "
                    f"passed={str(res['passed']):<5} checks={'; '.join(res['failed_checks']) or 'all clear'}"
                )

        return 0
    except (AdoptionError, KeyError, ValueError) as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
