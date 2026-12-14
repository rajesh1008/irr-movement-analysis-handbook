#!/usr/bin/env python3
"""Derive the Chapter 25 oracle independently of src/irr_walk/adoption.py.

Reads data/ch25/cases.csv, data/ch25/route_params.json, and data/ch25/rollout_scenarios.json directly using only
the Python standard library (csv, json, fractions). Independently computes:
- Exact Fraction unit economics per correctly resolved pair across all four routes (manual, rules_only, statistical, assisted).
- Reopened-denominator acceptance challenge: honest vs naive-excluding-reopened vs double-counted denominator and flattery bias.
- Exact analytical crossover fractions u*_cost and u*_time between assisted and rules_only.
- Exact reviewer capacity walls (u_cap) for all four routes at fixed volume and reviewer capacity.
- Complete surge sweep table across u = 0.05..0.60.
- Lifecycle rollout, rollback, and decommission gate verdicts across all scenarios.

Usage: python3 tools/derive_ch25_oracle.py [--check]
"""
import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch25"


def _fstr(x: F) -> str:
    return f"{x.numerator}/{x.denominator}" if x.denominator != 1 else str(x.numerator)


def _ceil_div(x: F, y: F) -> int:
    q = x / y
    if q <= 0:
        return 0
    return (q.numerator + q.denominator - 1) // q.denominator


def derive() -> dict:
    params = json.loads((D / "route_params.json").read_text(encoding="utf-8"))
    cases = list(csv.DictReader(open(D / "cases.csv", encoding="utf-8")))
    rollout = json.loads((D / "rollout_scenarios.json").read_text(encoding="utf-8"))

    routes = params["routes"]
    r_an = F(params["rates"]["analyst_rate_xts_per_min"])
    r_sr = F(params["rates"]["senior_rate_xts_per_min"])
    r_cp = F(params["rates"]["compute_rate_xts_per_min"])
    r_dl = F(params["rates"]["delay_sla_cost_xts_per_min"])

    ue = {}
    reopened_cmp = {}
    for rt in routes:
        rows = [r for r in cases if r["route"] == rt]
        n = len(rows)
        n_init = sum(1 for r in rows if r["initial_closed"] == "Y")
        n_reop = sum(1 for r in rows if r["reopened"] == "Y")
        n_corr = sum(1 for r in rows if r["correctly_resolved"] == "Y")

        unatt = sum((F(r["unattended_runtime_min"]) for r in rows), F(0))
        touch = sum((F(r["analyst_touch_min"]) for r in rows), F(0))
        exc = sum((F(r["exception_investigation_min"]) for r in rows), F(0))
        i_rew = sum((F(r["rework_min"]) for r in rows), F(0))
        i_esc = sum((F(r["escalation_min"]) for r in rows), F(0))
        i_fol = sum((F(r["followup_min"]) for r in rows), F(0))
        queue = sum((F(r["queue_delay_min"]) for r in rows), F(0))

        r_rew = sum((F(r["reopen_rework_min"]) for r in rows), F(0))
        r_esc = sum((F(r["reopen_escalation_min"]) for r in rows), F(0))
        r_fol = sum((F(r["reopen_followup_min"]) for r in rows), F(0))

        init_h = touch + exc + i_rew + i_esc + i_fol
        tot_h = init_h + r_rew + r_esc + r_fol
        tot_el = unatt + tot_h + queue

        tool_tot = F(params["per_pair_tool_cost_xts"][rt]) * n
        comp_tot = unatt * r_cp
        delay_tot = queue * r_dl
        init_cost = (touch + exc + i_rew + i_fol) * r_an + i_esc * r_sr + comp_tot + tool_tot + delay_tot
        reop_cost = (r_rew + r_fol) * r_an + r_esc * r_sr
        tot_cost = init_cost + reop_cost

        h_per = tot_h / n_corr
        c_per = tot_cost / n_corr
        n_h_per = init_h / n_init
        n_c_per = init_cost / n_init
        d_h_per = tot_h / (n_corr + n_reop)
        d_c_per = tot_cost / (n_corr + n_reop)

        ue[rt] = {
            "total_pairs": n,
            "initial_closed": n_init,
            "reopened_count": n_reop,
            "correctly_resolved": n_corr,
            "unattended_runtime_min": _fstr(unatt),
            "total_human_min": _fstr(tot_h),
            "reopen_human_min": _fstr(r_rew + r_esc + r_fol),
            "queue_delay_min": _fstr(queue),
            "total_elapsed_min": _fstr(tot_el),
            "total_cost_xts": _fstr(tot_cost),
            "human_min_per_resolved": _fstr(h_per),
            "elapsed_min_per_resolved": _fstr(tot_el / n_corr),
            "cost_xts_per_resolved": _fstr(c_per),
        }
        reopened_cmp[rt] = {
            "honest_human_min_per_resolved": _fstr(h_per),
            "naive_human_min_per_resolved": _fstr(n_h_per),
            "double_counted_human_min_per_resolved": _fstr(d_h_per),
            "honest_cost_xts_per_resolved": _fstr(c_per),
            "naive_cost_xts_per_resolved": _fstr(n_c_per),
            "double_counted_cost_xts_per_resolved": _fstr(d_c_per),
            "flattery_min_per_pair": _fstr(h_per - n_h_per),
            "flattery_cost_xts_per_pair": _fstr(c_per - n_c_per),
            "flattery_cost_pct": _fstr((c_per - n_c_per) / c_per),
        }

    # Surge model independent derivation
    sm = params["surge_model"]
    V = F(sm["daily_volume"])
    cap = F(sm["base_reviewers"]) * F(sm["reviewer_shift_min"])
    cap_pp = cap / V

    lin = {}
    cap_walls = {}
    for rt in routes:
        p = sm["profiles"][rt]
        tool = F(params["per_pair_tool_cost_xts"][rt])

        def agg(b):
            un = F(b["unattended_runtime_min"])
            to, ex, rw, es, fo = F(b["analyst_touch_min"]), F(b["exception_investigation_min"]), F(b["rework_min"]), F(b["escalation_min"]), F(b["followup_min"])
            h = to + ex + rw + es + fo
            c = (to + ex + rw + fo) * r_an + es * r_sr + un * r_cp + tool
            return h, c

        h0, c0 = agg(p["clear"])
        h1, c1 = agg(p["uncertain"])
        lin[rt] = (h0, h1 - h0, c0, c1 - c0)
        u_cap = (cap_pp - h0) / (h1 - h0)
        cap_walls[rt] = {
            "u_capacity_exact": _fstr(u_cap),
            "effective_u_wall": "0" if h0 > cap_pp else _fstr(u_cap),
            "over_capacity_at_u_zero": h0 > cap_pp,
        }

    # Crossovers assisted vs rules_only
    ah0, ahs, ac0, acs = lin["assisted"]
    rh0, rhs, rc0, rcs = lin["rules_only"]
    u_time = (rh0 - ah0) / (ahs - rhs)
    u_cost = (rc0 - ac0) / (acs - rcs)

    sweep = []
    for us in sm["u_values"]:
        u = F(us)
        pt = {"u": _fstr(u), "routes": {}}
        for rt in routes:
            h0, hs, c0, cs = lin[rt]
            hm = h0 + hs * u
            cm = c0 + cs * u
            dh = V * hm
            pt["routes"][rt] = {
                "human_min_per_pair": _fstr(hm),
                "cost_xts_per_pair": _fstr(cm),
                "daily_human_min": _fstr(dh),
                "needs_extra_reviewer": dh > cap,
                "reviewers_required": _ceil_div(dh, F(sm["reviewer_shift_min"])),
            }
        pt["best_time_route"] = min(routes, key=lambda r: (F(pt["routes"][r]["human_min_per_pair"]), r))
        pt["best_cost_route"] = min(routes, key=lambda r: (F(pt["routes"][r]["cost_xts_per_pair"]), r))
        sweep.append(pt)

    # Rollout gates independent evaluation
    gpol = rollout["gate_policy"]
    gate_decisions = {}
    for name, sc in rollout["scenarios"].items():
        gt = sc["gate"]
        gp = gpol[gt]
        if gt == "SHADOW_TO_PILOT":
            ok = (
                sc["shadow_days"] >= gp["min_shadow_days"]
                and sc["critical_errors"] <= gp["max_critical_errors"]
                and F(sc["recall"]) >= F(gp["min_recall"])
                and F(sc["precision"]) >= F(gp["min_precision"])
                and F(sc["reopened_rate"]) <= F(gp["max_reopened_rate"])
                and sc["fallback_drill_passed"]
            )
            gate_decisions[name] = "APPROVE_PILOT" if ok else "HOLD_IN_SHADOW"
        elif gt == "PILOT_TO_RELEASE":
            ok = (
                sc["pilot_pairs"] >= gp["min_pilot_pairs"]
                and F(sc["honest_net_savings_xts_per_pair"]) > 0
                and F(sc["peak_reviewer_utilization"]) <= F(gp["max_peak_reviewer_utilization"])
                and sc["stale_rcsa_controls"] <= gp["max_stale_rcsa_controls"]
                and sc["sr26_2_governance_signed"]
                and sc["unacked_escalations"] <= gp["max_unacked_escalations"]
            )
            gate_decisions[name] = "APPROVE_RELEASE" if ok else "BLOCK_RELEASE"
        elif gt == "ROLLBACK_TRIGGER":
            tripped = (
                F(sc["uncertain_fraction_u"]) > F(gp["max_uncertain_fraction_u"])
                or F(sc["reopened_rate"]) > F(gp["max_reopened_rate"])
                or sc["critical_errors"] > gp["max_critical_errors"]
                or sc["consecutive_capacity_breach_days"] > gp["max_consecutive_capacity_breach_days"]
                or F(sc["assistant_error_rate"]) > F(gp["max_assistant_error_rate"])
            )
            gate_decisions[name] = "ROLLBACK_TO_RULES_ONLY" if tripped else "CONTINUE_PRODUCTION"
        elif gt == "DECOMMISSION_GATE":
            ok = (
                sc["target_route"] not in gp["protected_fallback_routes"]
                and sc["clean_production_days"] >= gp["min_clean_production_days"]
                and sc["audit_archive_verified"]
                and sc["fallback_hot_and_tested"]
            )
            gate_decisions[name] = "APPROVE_DECOMMISSION" if ok else "BLOCK_DECOMMISSION"

    return {
        "pair_count": len({r["pair_id"] for r in cases}),
        "unit_economics": ue,
        "reopened_comparison": reopened_cmp,
        "surge_capacity": {
            "daily_volume": int(V),
            "capacity_min_per_day": _fstr(cap),
            "capacity_walls": cap_walls,
            "assisted_vs_rules_only_u_time_crossover": _fstr(u_time),
            "assisted_vs_rules_only_time_tie_min": _fstr(ah0 + ahs * u_time),
            "assisted_vs_rules_only_u_cost_crossover": _fstr(u_cost),
            "assisted_vs_rules_only_cost_tie_xts": _fstr(ac0 + acs * u_cost),
            "sweep": sweep,
        },
        "rollout_gate_decisions": gate_decisions,
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch25/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh
    print(f"stored oracle equals fresh independent derivation: {ok}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import adoption as ad

    ds = ad.DeskStudy(D)
    ue = ds.unit_economics()
    rc = ds.reopened_denominator_comparison()
    sw = ds.surge_sweep()
    gates = ds.evaluate_all_rollout_scenarios()

    eng = True
    for rt in ds.routes:
        o_ue = fresh["unit_economics"][rt]
        eng &= ue[rt]["correctly_resolved"] == o_ue["correctly_resolved"]
        eng &= ue[rt]["reopened_count"] == o_ue["reopened_count"]
        eng &= _fstr(ue[rt]["human_min_per_resolved"]) == o_ue["human_min_per_resolved"]
        eng &= _fstr(ue[rt]["cost_xts_per_resolved"]) == o_ue["cost_xts_per_resolved"]
        o_rc = fresh["reopened_comparison"][rt]
        eng &= _fstr(rc[rt]["naive_cost_xts_per_resolved"]) == o_rc["naive_cost_xts_per_resolved"]
        eng &= _fstr(rc[rt]["flattery_cost_xts_per_pair"]) == o_rc["flattery_cost_xts_per_pair"]
        eng &= _fstr(rc[rt]["double_counted_cost_xts_per_resolved"]) == o_rc["double_counted_cost_xts_per_resolved"]
    print(f"  four-route unit economics and reopened-denominator flattery match oracle: {eng}")

    cx = sw["crossovers"]["assisted_vs_rules_only"]
    cx_ok = (
        _fstr(cx["u_time_crossover"]) == fresh["surge_capacity"]["assisted_vs_rules_only_u_time_crossover"]
        and _fstr(cx["u_cost_crossover"]) == fresh["surge_capacity"]["assisted_vs_rules_only_u_cost_crossover"]
        and _fstr(cx["time_tie_min_per_pair"]) == fresh["surge_capacity"]["assisted_vs_rules_only_time_tie_min"]
        and _fstr(cx["cost_tie_xts_per_pair"]) == fresh["surge_capacity"]["assisted_vs_rules_only_cost_tie_xts"]
    )
    for rt in ds.routes:
        cx_ok &= _fstr(sw["capacity_thresholds"][rt]["effective_u_wall"]) == fresh["surge_capacity"]["capacity_walls"][rt]["effective_u_wall"]
    for pt_e, pt_o in zip(sw["points"], fresh["surge_capacity"]["sweep"]):
        cx_ok &= _fstr(pt_e["u"]) == pt_o["u"]
        cx_ok &= pt_e["best_time_route"] == pt_o["best_time_route"]
        cx_ok &= pt_e["best_cost_route"] == pt_o["best_cost_route"]
        for rt in ds.routes:
            cx_ok &= pt_e["routes"][rt]["needs_extra_reviewer"] == pt_o["routes"][rt]["needs_extra_reviewer"]
            cx_ok &= _fstr(pt_e["routes"][rt]["daily_human_min"]) == pt_o["routes"][rt]["daily_human_min"]
    eng &= cx_ok
    print(f"  surge sweep, capacity walls, and exact cost/time crossovers match oracle: {cx_ok}")

    g_ok = {k: v["decision"] for k, v in gates.items()} == fresh["rollout_gate_decisions"]
    eng &= g_ok
    print(f"  rollout, rollback, and decommission decision gates match oracle: {g_ok}")

    ok = ok and eng
    print(f"CH25 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
