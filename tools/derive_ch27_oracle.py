#!/usr/bin/env python3
"""Derive the Chapter 27 oracle independently of src/irr_walk/currency_bridge.py.

Reads data/ch27/{simple_cases.json,fx_rates.csv,group_books.csv,repricing_buckets.csv}
directly using stdlib csv/json/Fraction, derives exact canonical, reciprocal, pure-FX,
cross-border group (local, constant-FX, translated), entity transfer, central hedge, and
repricing-bucket vs full-revaluation figures from first principles, and cross-checks
src/irr_walk/currency_bridge.py under --check.

Usage: python3 tools/derive_ch27_oracle.py [--check]
"""
from __future__ import annotations

import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch27"


def _fstr(x: F) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def _decomp(v0: F, v1: F, f0: F, f1: F) -> dict:
    dv, df = v1 - v0, f1 - f0
    loc = dv * f0
    tr = v0 * df
    inter = dv * df
    tot = v1 * f1 - v0 * f0
    assert loc + tr + inter == tot
    return {
        "v_rep_0": _fstr(v0 * f0),
        "v_rep_1": _fstr(v1 * f1),
        "total": _fstr(tot),
        "local": _fstr(loc),
        "translation": _fstr(tr),
        "interaction": _fstr(inter),
        "forward_local_first": {"local": _fstr(loc), "translation": _fstr(tr + inter)},
        "reverse_fx_first": {"local": _fstr(loc + inter), "translation": _fstr(tr)},
        "shapley": {"local": _fstr(loc + inter / 2), "translation": _fstr(tr + inter / 2)},
    }


def _df(r: F, t: F) -> F:
    return F(1) / (F(1) + r * t) if t <= 1 else F(1) / ((F(1) + r) ** int(t))


def derive() -> dict:
    sc = json.loads((D / "simple_cases.json").read_text(encoding="utf-8"))

    c = sc["canonical"]
    canonical = _decomp(F(c["v_loc_0"]), F(c["v_loc_1"]), F(c["fx_0"]), F(c["fx_1"]))

    r = sc["reciprocal"]
    q0, q1 = F(r["q_0"]), F(r["q_1"])
    v0, v1 = F(r["v_loc_0"]), F(r["v_loc_1"])
    dq = q1 - q0
    naive_tr = -(v0 / q0) * (dq / q0)
    exact_tr = v0 * (F(1) / q1 - F(1) / q0)
    rec = {
        **_decomp(v0, v1, F(1) / q0, F(1) / q1),
        "q_0": _fstr(q0),
        "q_1": _fstr(q1),
        "pct_q_move": _fstr(dq / q0),
        "pct_fx_move": _fstr((F(1) / q1 - F(1) / q0) / (F(1) / q0)),
        "naive_linear_translation": _fstr(naive_tr),
        "convexity_error": _fstr(exact_tr - naive_tr),
    }

    p = sc["pure_fx"]
    pure_fx = _decomp(F(p["v_loc_0"]), F(p["v_loc_1"]), F(p["fx_0"]), F(p["fx_1"]))

    fx_map = {
        row["currency"]: (F(row["fx_0"]), F(row["fx_1"]))
        for row in csv.DictReader(open(D / "fx_rates.csv", encoding="utf-8"))
    }
    books = list(csv.DictReader(open(D / "group_books.csv", encoding="utf-8")))

    local_view = {}
    for ccy in sorted(fx_map):
        bks = [b for b in books if b["currency"] == ccy]
        lv0 = sum((F(b["v_loc_0"]) for b in bks), F(0))
        lv1 = sum((F(b["v_loc_1"]) for b in bks), F(0))
        local_view[ccy] = {"v_loc_0": _fstr(lv0), "v_loc_1": _fstr(lv1), "d_loc": _fstr(lv1 - lv0)}

    def _agg(subset):
        vr0 = vr1 = loc = tr = inter = F(0)
        for b in subset:
            f0, f1 = fx_map[b["currency"]]
            bv0, bv1 = F(b["v_loc_0"]), F(b["v_loc_1"])
            vr0 += bv0 * f0
            vr1 += bv1 * f1
            loc += (bv1 - bv0) * f0
            tr += bv0 * (f1 - f0)
            inter += (bv1 - bv0) * (f1 - f0)
        return {
            "v_rep_0": _fstr(vr0),
            "v_rep_1": _fstr(vr1),
            "total": _fstr(vr1 - vr0),
            "local": _fstr(loc),
            "translation": _fstr(tr),
            "interaction": _fstr(inter),
        }

    const_fx_0 = sum((F(b["v_loc_0"]) * fx_map[b["currency"]][0] for b in books), F(0))
    const_fx_1 = sum((F(b["v_loc_1"]) * fx_map[b["currency"]][0] for b in books), F(0))

    entities = {e: _agg([b for b in books if b["entity"] == e]) for e in sorted({b["entity"] for b in books})}
    categories = {cat: _agg([b for b in books if b["category"] == cat]) for cat in ("CORE_BOOK", "ENTITY_TRANSFER", "CENTRAL_HEDGE")}
    group_total = _agg(books)

    # Repricing buckets vs full revaluation
    b_rows = list(csv.DictReader(open(D / "repricing_buckets.csv", encoding="utf-8")))
    tot_gap = tot_bkt = tot_mid = tot_act = F(0)
    per_bucket = {}
    for row in b_rows:
        gap = F(row["rsa"]) - F(row["rsl"])
        t_mid = F(row["midpoint_years"])
        t_act = F(row["actual_years"])
        r0 = F(row["base_rate"])
        dr = F(row["shock_bp"]) / F(10000)
        r1 = r0 + dr
        deve_bkt = -gap * (t_mid / (F(1) + r0)) * dr
        deve_mid = gap * (_df(r1, t_mid) - _df(r0, t_mid))
        deve_act = gap * (_df(r1, t_act) - _df(r0, t_act))
        tot_gap += gap
        tot_bkt += deve_bkt
        tot_mid += deve_mid
        tot_act += deve_act
        per_bucket[row["bucket_id"]] = {
            "gap": _fstr(gap),
            "deve_bucket": _fstr(deve_bkt),
            "deve_reval_mid": _fstr(deve_mid),
            "deve_reval_actual": _fstr(deve_act),
            "diff_total": _fstr(deve_act - deve_bkt),
        }

    return {
        "canonical": canonical,
        "reciprocal": rec,
        "pure_fx": pure_fx,
        "group": {
            "local_view": local_view,
            "constant_fx_view": {
                "v_rep_0_at_fx0": _fstr(const_fx_0),
                "v_rep_1_at_fx0": _fstr(const_fx_1),
                "constant_fx_move": _fstr(const_fx_1 - const_fx_0),
            },
            "translated_view": group_total,
            "entities": entities,
            "categories": categories,
        },
        "buckets": {
            "total_gap": _fstr(tot_gap),
            "total_deve_bucket": _fstr(tot_bkt),
            "total_deve_reval_mid": _fstr(tot_mid),
            "total_deve_reval_actual": _fstr(tot_act),
            "total_diff": _fstr(tot_act - tot_bkt),
            "total_diff_timing_skew": _fstr(tot_act - tot_mid),
            "total_diff_convexity_and_pv": _fstr(tot_mid - tot_bkt),
            "per_bucket": per_bucket,
        },
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch27/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import currency_bridge as cb_mod

    cb = cb_mod.CurrencyBridge(D)
    eng = True

    can = cb.canonical()
    can_ok = (
        _fstr(can["total"]) == fresh["canonical"]["total"]
        and _fstr(can["local_standalone"]) == fresh["canonical"]["local"]
        and _fstr(can["translation_standalone"]) == fresh["canonical"]["translation"]
        and _fstr(can["interaction"]) == fresh["canonical"]["interaction"]
        and _fstr(can["shapley"]["local"]) == fresh["canonical"]["shapley"]["local"]
        and _fstr(can["shapley"]["translation"]) == fresh["canonical"]["shapley"]["translation"]
    )
    eng &= can_ok
    print(f"  canonical (+20, +10, +2; Shapley +21, +11): {can_ok}")

    rec = cb.reciprocal()
    rec_ok = (
        rec["reconciles_to_direct"]
        and _fstr(rec["naive_linear_translation"]) == fresh["reciprocal"]["naive_linear_translation"]
        and _fstr(rec["convexity_error"]) == fresh["reciprocal"]["convexity_error"]
        and _fstr(rec["translation_standalone"]) == fresh["reciprocal"]["translation"]
    )
    eng &= rec_ok
    print(f"  reciprocal quote nonlinearity (convexity error {fresh['reciprocal']['convexity_error']}) & exact tie-out: {rec_ok}")

    pfx = cb.pure_fx()
    pfx_ok = (
        pfx["order_invariant"]
        and _fstr(pfx["local_standalone"]) == fresh["pure_fx"]["local"]
        and _fstr(pfx["translation_standalone"]) == fresh["pure_fx"]["translation"]
        and _fstr(pfx["interaction"]) == fresh["pure_fx"]["interaction"]
    )
    eng &= pfx_ok
    print(f"  pure FX translation (+10, zero local, zero interaction): {pfx_ok}")

    gv = cb.group_views()
    grp_ok = (
        all(gv["reconciliation_checks"].values())
        and _fstr(gv["constant_fx_view"]["constant_fx_move"]) == fresh["group"]["constant_fx_view"]["constant_fx_move"]
        and _fstr(gv["translated_view"]["total"]) == fresh["group"]["translated_view"]["total"]
        and _fstr(gv["translated_view"]["translation_standalone"]) == fresh["group"]["translated_view"]["translation"]
        and _fstr(gv["categories"]["ENTITY_TRANSFER"]["local_standalone"]) == "0"
    )
    eng &= grp_ok
    print(f"  multi-currency group 3-view reconciliation, entity transfer & central hedge: {grp_ok}")

    bk = cb.buckets_vs_revaluation()
    bkt_ok = (
        _fstr(bk["total_gap"]) == fresh["buckets"]["total_gap"]
        and _fstr(bk["total_deve_bucket"]) == fresh["buckets"]["total_deve_bucket"]
        and _fstr(bk["total_deve_reval_actual"]) == fresh["buckets"]["total_deve_reval_actual"]
        and _fstr(bk["total_diff"]) == fresh["buckets"]["total_diff"]
    )
    eng &= bkt_ok
    print(f"  repricing buckets vs exact discounted full revaluation: {bkt_ok}")

    ok = ok and eng
    print(f"CH27 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
