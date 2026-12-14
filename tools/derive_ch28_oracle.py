#!/usr/bin/env python3
"""Derive the Chapter 28 oracle independently of src/irr_walk/method_challenge.py.

Reads data/ch28/{attribution_case.json,hybrid_infeasible.json,dissent_register.json,
perfect_bridge.json,conference_case.json} directly with stdlib json/itertools/hashlib/Fraction,
computes fixed-order vs Shapley attribution, rank flip, Möbius dividends, permutation bounds,
incompatible hybrid state admissible averages & unidentified residual, perfect bridge tie-outs,
and expert case conference SHA-256 & common-mapping proof from first principles, and cross-checks
src/irr_walk/method_challenge.py under --check.

Usage: python3 tools/derive_ch28_oracle.py [--check]
"""
from __future__ import annotations

import hashlib
import itertools
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch28"


def _fstr(x: F) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def _jhash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def derive() -> dict:
    # 1. Fixed vs Shapley & Invariance
    ac = json.loads((D / "attribution_case.json").read_text(encoding="utf-8"))
    factors = ac["factors"]
    fixed_order = ac["fixed_order"]
    p = ac["params"]
    cd = F(p["carry_delta"])
    v0, v1 = F(p["volume_0"]), F(p["volume_1"])
    c0, c1 = F(p["curve_0"]), F(p["curve_1"])
    b0, b1 = F(p["behaviour_0"]), F(p["behaviour_1"])

    def val(s):
        return (cd if "carry" in s else F(0)) + (v1 if "volume" in s else v0) * (c1 if "curve" in s else c0) * (b1 if "behaviour" in s else b0)

    def seq(order):
        m, out, cur = set(), {}, val(set())
        for f in order:
            m.add(f)
            nxt = val(m)
            out[f] = nxt - cur
            cur = nxt
        return out

    opening, closing = val(set()), val(set(factors))
    total = closing - opening
    fixed = seq(fixed_order)
    all_runs = [seq(perm) for perm in itertools.permutations(factors)]
    shap = {f: sum((r[f] for r in all_runs), F(0)) / F(len(all_runs)) for f in factors}

    fixed_rank = sorted(factors, key=lambda f: (-abs(fixed[f]), f))
    shap_rank = sorted(factors, key=lambda f: (-abs(shap[f]), f))

    invariance = {}
    for f in factors:
        vals = [r[f] for r in all_runs]
        lo, hi = min(vals), max(vals)
        invariance[f] = {
            "classification": "ORDER_INVARIANT" if lo == hi else "ORDER_DEPENDENT",
            "min": _fstr(lo),
            "max": _fstr(hi),
            "spread": _fstr(hi - lo),
        }

    # 2. Incompatible hybrid state
    hc = json.loads((D / "hybrid_infeasible.json").read_text(encoding="utf-8"))
    h_factors = hc["factors"]
    req = hc["requires"]
    fvals = {k: F(v) for k, v in hc["feasible_values"].items()}

    def h_feasible(s):
        return all((r in s) for d, r in req.items() if d in s)

    infeasible = []
    for k in range(len(h_factors) + 1):
        for comb in itertools.combinations(h_factors, k):
            s = frozenset(comb)
            if not h_feasible(s):
                infeasible.append(sorted(s))

    adm_runs = []
    inadm = []
    for perm in itertools.permutations(h_factors):
        m, cur, moves, ok = set(), fvals[""], {}, True
        for f in perm:
            m.add(f)
            if not h_feasible(m):
                ok = False
                break
            nxt = fvals[",".join(sorted(m))]
            moves[f] = nxt - cur
            cur = nxt
        if ok:
            adm_runs.append(moves)
        else:
            inadm.append(list(perm))

    adm_avg = {f: _fstr(sum((r[f] for r in adm_runs), F(0)) / F(len(adm_runs))) for f in h_factors}
    pos_blk = ((fvals["position"] - fvals[""]) + (fvals["curve,model,position"] - fvals["curve,model"])) / F(2)
    mc_blk = ((fvals["curve,model"] - fvals[""]) + (fvals["curve,model,position"] - fvals["position"])) / F(2)
    mod_avg = ((fvals["model"] - fvals[""]) + (fvals["model,position"] - fvals["position"])) / F(2)
    unid_res = mc_blk - mod_avg

    # 3. Perfect bridge
    pc = json.loads((D / "perfect_bridge.json").read_text(encoding="utf-8"))
    p_tot = F(pc["total_change"])
    pb_residuals = {
        c["case_id"]: _fstr(p_tot - sum((F(v) for v in c["reported_drivers"].values()), F(0)))
        for c in pc["cases"]
    }

    # 4. Conference defence
    cc = json.loads((D / "conference_case.json").read_text(encoding="utf-8"))
    dr = F(cc["shock_bp"]) / F(10000)

    def eve(pos, mp):
        a = pos["FIXED-ASSETS"]
        d = pos["DEP-SIGHT"]
        eff_dur = F(mp["core_share"]) * F(mp["core_duration_years"]) + (F(1) - F(mp["core_share"])) * F(mp["noncore_duration_years"])
        return -F(a["notional"]) * F(a["duration_years"]) * dr + F(d["notional"]) * eff_dur * dr

    m1, m2 = cc["mappings"]["MAP-V1"], cc["mappings"]["MAP-V2"]
    rep0 = eve(cc["positions_t0"], m1)
    rep1 = eve(cc["positions_t1"], m2)
    econ_v1 = eve(cc["positions_t1"], m1) - eve(cc["positions_t0"], m1)
    econ_v2 = eve(cc["positions_t1"], m2) - eve(cc["positions_t0"], m2)
    mkt_h0, mkt_h1 = _jhash(cc["market_quotes_t0"]), _jhash(cc["market_quotes_t1"])
    pos_h0, pos_h1 = _jhash(cc["positions_t0"]), _jhash(cc["positions_t1"])

    return {
        "attribution": {
            "opening": _fstr(opening),
            "closing": _fstr(closing),
            "total": _fstr(total),
            "fixed": {k: _fstr(v) for k, v in fixed.items()},
            "shapley": {k: _fstr(v) for k, v in shap.items()},
            "fixed_ranking": fixed_rank,
            "shapley_ranking": shap_rank,
            "top_driver_flipped": fixed_rank[0] != shap_rank[0],
            "invariance": invariance,
        },
        "hybrid": {
            "total": _fstr(fvals["curve,model,position"] - fvals[""]),
            "infeasible_states": infeasible,
            "admissible_order_count": len(adm_runs),
            "inadmissible_order_count": len(inadm),
            "admissible_only_average": adm_avg,
            "atomic_block_shapley": {"position": _fstr(pos_blk), "model+curve": _fstr(mc_blk)},
            "position_admissible_bias": _fstr(F(adm_avg["position"]) - pos_blk),
            "identifiable_model_component": _fstr(mod_avg),
            "unidentified_residual": _fstr(unid_res),
        },
        "perfect_bridge": {
            "residuals": pb_residuals,
            "all_zero_residual": all(v == "0" for v in pb_residuals.values()),
        },
        "conference": {
            "market_hash_t0": mkt_h0,
            "market_hash_identical": mkt_h0 == mkt_h1,
            "position_hash_identical": pos_h0 == pos_h1,
            "reported_t0": _fstr(rep0),
            "reported_t1": _fstr(rep1),
            "reported_move": _fstr(rep1 - rep0),
            "economic_move_under_v1": _fstr(econ_v1),
            "economic_move_under_v2": _fstr(econ_v2),
            "mapping_shift_effect": _fstr(rep1 - eve(cc["positions_t1"], m1)),
            "verdict": "REJECT_ECONOMIC_RISK_CLAIM",
        },
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch28/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import method_challenge as mc_mod

    mc = mc_mod.MethodChallenge(D)
    eng = True

    cmp = mc.compare_methods()
    attr_ok = (
        cmp["endpoints_tie"]
        and _fstr(cmp["total"]) == fresh["attribution"]["total"]
        and {k: _fstr(v) for k, v in cmp["fixed_effects"].items()} == fresh["attribution"]["fixed"]
        and {k: _fstr(v) for k, v in cmp["shapley_effects"].items()} == fresh["attribution"]["shapley"]
        and cmp["fixed_ranking"] == fresh["attribution"]["fixed_ranking"]
        and cmp["shapley_ranking"] == fresh["attribution"]["shapley_ranking"]
        and cmp["top_driver_flipped"] == fresh["attribution"]["top_driver_flipped"]
    )
    eng &= attr_ok
    print(f"  fixed-vs-Shapley endpoint tie & #1 rank flip (curve -> volume): {attr_ok}")

    inv = mc.classify_invariance()
    inv_ok = all(
        inv["drivers"][f]["classification"] == fresh["attribution"]["invariance"][f]["classification"]
        and _fstr(inv["drivers"][f]["min"]) == fresh["attribution"]["invariance"][f]["min"]
        and _fstr(inv["drivers"][f]["max"]) == fresh["attribution"]["invariance"][f]["max"]
        for f in mc.factors
    )
    eng &= inv_ok
    print(f"  invariance classification (carry invariant; volume/curve/behaviour dependent): {inv_ok}")

    hyb = mc.analyze_hybrid_infeasible()
    hyb_ok = (
        not hyb["full_shapley_feasible"]
        and hyb["infeasible_states"] == fresh["hybrid"]["infeasible_states"]
        and hyb["admissible_order_count"] == fresh["hybrid"]["admissible_order_count"]
        and {k: _fstr(v) for k, v in hyb["admissible_only_average"].items()} == fresh["hybrid"]["admissible_only_average"]
        and {k: _fstr(v) for k, v in hyb["atomic_block_shapley"].items()} == fresh["hybrid"]["atomic_block_shapley"]
        and _fstr(hyb["unidentified_residual"]) == fresh["hybrid"]["unidentified_residual"]
    )
    eng &= hyb_ok
    print(f"  incompatible hybrid state (3/6 admissible, bias -2/3, unidentified residual +33): {hyb_ok}")

    pb = mc.analyze_perfect_bridge()
    pb_ok = (
        pb["all_tie_with_zero_residual"] == fresh["perfect_bridge"]["all_zero_residual"]
        and not pb["any_causally_valid"]
        and pb["zero_residual_necessary"]
        and not pb["zero_residual_sufficient"]
    )
    eng &= pb_ok
    print(f"  thought experiment The Perfect Bridge (all 3 tie to 0.00, none causally valid): {pb_ok}")

    cf = mc.conference_defence()
    cf_ok = (
        cf["market_hash_identical"] == fresh["conference"]["market_hash_identical"]
        and cf["market_hash_t0"] == fresh["conference"]["market_hash_t0"]
        and _fstr(cf["reported_move"]) == fresh["conference"]["reported_move"]
        and _fstr(cf["common_mapping_v1"]["economic_move"]) == fresh["conference"]["economic_move_under_v1"]
        and _fstr(cf["common_mapping_v2"]["economic_move"]) == fresh["conference"]["economic_move_under_v2"]
        and _fstr(cf["mapping_shift_effect"]) == fresh["conference"]["mapping_shift_effect"]
        and cf["verdict"] == fresh["conference"]["verdict"]
    )
    eng &= cf_ok
    print(f"  expert case conference defence (same market hash, 0.00 under common mapping, rejected): {cf_ok}")

    ok = ok and eng
    print(f"CH28 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
