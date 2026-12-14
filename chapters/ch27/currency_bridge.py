"""Chapter 27: two books of business — multi-currency FX translation bridge
(The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Exact Fraction arithmetic for:
  1. Direct-quote decomposition of V_rep = V_loc * FX into standalone local move,
     standalone FX translation, and cross-factor interaction, plus forward (local-first),
     reverse (FX-first), and symmetric Shapley allocations.
  2. Reciprocal-quote division V_rep = V_loc / q (where q = 1 / FX), proving nonlinearity
     of reciprocal quotes (first-order linear approximation error vs exact reconciliation).
  3. Pure translation acceptance challenge (unchanged local risk V_loc 100 -> 100, FX 1.00 -> 1.10).
  4. Multi-currency cross-border group (BANK-HOME in XTS, BANK-OVERSEAS in XTR) with an
     internal entity transfer and a centrally booked hedge, reconciling local, constant-FX,
     and translated views identically.
  5. Repricing-bucket gap approximation (RBI ALM style) vs exact discounted full revaluation.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "ch27"


class CurrencyBridgeError(ValueError):
    """Raised when FX quote or currency-bridge inputs are invalid."""


def fr(x) -> F:
    if isinstance(x, F):
        return x
    return F(str(x).strip())


def fmt(x: F, places: int = 2, signed: bool = False) -> str:
    """Half-up decimal display of an exact Fraction (display only)."""
    scaled = x * (10 ** places)
    n, d = scaled.numerator, scaled.denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    whole = abs(r) // (10 ** places)
    frac = abs(r) % (10 ** places)
    s = f"{whole:,}" + (f".{frac:0{places}d}" if places else "")
    if r < 0:
        return "-" + s
    if signed and r > 0:
        return "+" + s
    return s


def decompose_direct(v_loc_0, v_loc_1, fx_0, fx_1) -> dict:
    """Exact Fraction decomposition of V_rep = V_loc * FX."""
    v0, v1 = fr(v_loc_0), fr(v_loc_1)
    f0, f1 = fr(fx_0), fr(fx_1)
    if f0 <= 0 or f1 <= 0:
        raise CurrencyBridgeError("FX rates must be strictly positive")

    dv = v1 - v0
    df = f1 - f0
    v_rep_0 = v0 * f0
    v_rep_1 = v1 * f1
    total = v_rep_1 - v_rep_0

    local_standalone = dv * f0
    translation_standalone = v0 * df
    interaction = dv * df
    assert local_standalone + translation_standalone + interaction == total

    forward_local_first = {
        "local": local_standalone,
        "translation": translation_standalone + interaction,
    }
    reverse_fx_first = {
        "local": local_standalone + interaction,
        "translation": translation_standalone,
    }
    shapley = {
        "local": local_standalone + interaction / F(2),
        "translation": translation_standalone + interaction / F(2),
    }
    assert forward_local_first["local"] + forward_local_first["translation"] == total
    assert reverse_fx_first["local"] + reverse_fx_first["translation"] == total
    assert shapley["local"] + shapley["translation"] == total

    return {
        "v_loc_0": v0,
        "v_loc_1": v1,
        "d_loc": dv,
        "fx_0": f0,
        "fx_1": f1,
        "d_fx": df,
        "pct_fx_move": df / f0,
        "v_rep_0": v_rep_0,
        "v_rep_1": v_rep_1,
        "total": total,
        "local_standalone": local_standalone,
        "translation_standalone": translation_standalone,
        "interaction": interaction,
        "forward_local_first": forward_local_first,
        "reverse_fx_first": reverse_fx_first,
        "shapley": shapley,
        "order_invariant": interaction == 0,
    }


def decompose_reciprocal(v_loc_0, v_loc_1, q_0, q_1) -> dict:
    """Exact Fraction decomposition of V_rep = V_loc / q (where q = 1 / FX).

    Proves nonlinearity of reciprocal quotes by contrasting the naive first-order
    approximation -V0 * (dq / q0) against exact translation V0 * (1/q1 - 1/q0),
    and reconciles identically to direct-quote decomposition.
    """
    v0, v1 = fr(v_loc_0), fr(v_loc_1)
    q0, q1 = fr(q_0), fr(q_1)
    if q0 <= 0 or q1 <= 0:
        raise CurrencyBridgeError("Reciprocal quote q must be strictly positive")

    fx0 = F(1) / q0
    fx1 = F(1) / q1
    direct = decompose_direct(v0, v1, fx0, fx1)

    dq = q1 - q0
    pct_q_move = dq / q0
    pct_fx_move = (fx1 - fx0) / fx0
    asymmetry_gap = pct_fx_move + pct_q_move  # non-zero whenever q1 != q0

    v_rep_0 = v0 / q0
    v_rep_1 = v1 / q1
    total = v_rep_1 - v_rep_0

    # Exact reciprocal formulas
    local_exact = (v1 - v0) / q0
    translation_exact = v0 * (F(1) / q1 - F(1) / q0)
    interaction_exact = (v1 - v0) * (F(1) / q1 - F(1) / q0)

    # Naive first-order linear approximation in q: d(V0/q) ≈ -(V0/q0) * (dq/q0)
    naive_linear_translation = -(v0 / q0) * (dq / q0)
    convexity_error = translation_exact - naive_linear_translation
    # Closed-form Jensen/convexity identity: (V0/q0) * (dq/q0)^2 / (1 + dq/q0)
    convexity_formula = (v0 / q0) * (pct_q_move * pct_q_move) / (F(1) + pct_q_move)
    assert convexity_error == convexity_formula

    reconciles_to_direct = (
        v_rep_0 == direct["v_rep_0"]
        and v_rep_1 == direct["v_rep_1"]
        and total == direct["total"]
        and local_exact == direct["local_standalone"]
        and translation_exact == direct["translation_standalone"]
        and interaction_exact == direct["interaction"]
    )

    return {
        "v_loc_0": v0,
        "v_loc_1": v1,
        "q_0": q0,
        "q_1": q1,
        "d_q": dq,
        "implied_fx_0": fx0,
        "implied_fx_1": fx1,
        "pct_q_move": pct_q_move,
        "pct_fx_move": pct_fx_move,
        "nonlinearity_asymmetry_gap": asymmetry_gap,
        "v_rep_0": v_rep_0,
        "v_rep_1": v_rep_1,
        "total": total,
        "local_standalone": local_exact,
        "translation_standalone": translation_exact,
        "interaction": interaction_exact,
        "naive_linear_translation": naive_linear_translation,
        "convexity_error": convexity_error,
        "convexity_formula_check": convexity_error == convexity_formula,
        "forward_local_first": direct["forward_local_first"],
        "reverse_fx_first": direct["reverse_fx_first"],
        "shapley": direct["shapley"],
        "reconciles_to_direct": reconciles_to_direct,
    }


def _discount_factor(rate: F, years: F) -> F:
    """Exact rational discount factor: simple money-market for t <= 1Y, annual compounding for integer t > 1Y."""
    if years <= 1:
        return F(1) / (F(1) + rate * years)
    if years.denominator != 1:
        raise CurrencyBridgeError(f"Non-integer tenor > 1Y not supported in exact rational DF: {years}")
    t = int(years)
    return F(1) / ((F(1) + rate) ** t)


class CurrencyBridge:
    """Chapter 27 currency bridge engine for standalone cases, cross-border group, and repricing buckets."""

    def __init__(self, folder: Path | str = DEFAULT_DATA_DIR):
        self.folder = Path(folder)
        self.simple_cases = json.loads((self.folder / "simple_cases.json").read_text(encoding="utf-8"))

        self.fx_rates: dict[str, dict] = {}
        with open(self.folder / "fx_rates.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                ccy = r["currency"].strip()
                self.fx_rates[ccy] = {
                    "currency": ccy,
                    "reporting_ccy": r["reporting_ccy"].strip(),
                    "fx_0": fr(r["fx_0"]),
                    "fx_1": fr(r["fx_1"]),
                }

        self.books: list[dict] = []
        with open(self.folder / "group_books.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.books.append(
                    {
                        "book_id": r["book_id"].strip(),
                        "entity": r["entity"].strip(),
                        "currency": r["currency"].strip(),
                        "category": r["category"].strip(),
                        "label": r["label"].strip(),
                        "v_loc_0": fr(r["v_loc_0"]),
                        "v_loc_1": fr(r["v_loc_1"]),
                    }
                )

        self.buckets_raw: list[dict] = []
        with open(self.folder / "repricing_buckets.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.buckets_raw.append(
                    {
                        "bucket_id": r["bucket_id"].strip(),
                        "label": r["label"].strip(),
                        "rsa": fr(r["rsa"]),
                        "rsl": fr(r["rsl"]),
                        "midpoint_years": fr(r["midpoint_years"]),
                        "actual_years": fr(r["actual_years"]),
                        "base_rate": fr(r["base_rate"]),
                        "shock_bp": fr(r["shock_bp"]),
                    }
                )

    def canonical(self) -> dict:
        c = self.simple_cases["canonical"]
        res = decompose_direct(c["v_loc_0"], c["v_loc_1"], c["fx_0"], c["fx_1"])
        res["id"] = c["id"]
        res["description"] = c["description"]
        return res

    def reciprocal(self) -> dict:
        c = self.simple_cases["reciprocal"]
        res = decompose_reciprocal(c["v_loc_0"], c["v_loc_1"], c["q_0"], c["q_1"])
        res["id"] = c["id"]
        res["description"] = c["description"]
        return res

    def pure_fx(self) -> dict:
        c = self.simple_cases["pure_fx"]
        res = decompose_direct(c["v_loc_0"], c["v_loc_1"], c["fx_0"], c["fx_1"])
        res["id"] = c["id"]
        res["description"] = c["description"]
        return res

    def group_views(self) -> dict:
        """Reconcile local, constant-FX, and translated views across BANK-HOME, BANK-OVERSEAS, and Group."""
        book_rows = []
        for b in self.books:
            fx = self.fx_rates[b["currency"]]
            d = decompose_direct(b["v_loc_0"], b["v_loc_1"], fx["fx_0"], fx["fx_1"])
            book_rows.append({**b, **d})

        # 1. Local view grouped by native currency
        local_by_ccy: dict[str, dict] = {}
        for ccy in sorted(self.fx_rates):
            rows = [r for r in book_rows if r["currency"] == ccy]
            v0 = sum((r["v_loc_0"] for r in rows), F(0))
            v1 = sum((r["v_loc_1"] for r in rows), F(0))
            local_by_ccy[ccy] = {"v_loc_0": v0, "v_loc_1": v1, "d_loc": v1 - v0}

        # Per-entity breakdown (translated to reporting currency XTS)
        entities: dict[str, dict] = {}
        for ent in sorted({b["entity"] for b in book_rows}):
            rows = [r for r in book_rows if r["entity"] == ent]
            entities[ent] = self._sum_rows(rows)

        # Per-category breakdown (CORE_BOOK, ENTITY_TRANSFER, CENTRAL_HEDGE)
        categories: dict[str, dict] = {}
        for cat in ("CORE_BOOK", "ENTITY_TRANSFER", "CENTRAL_HEDGE"):
            rows = [r for r in book_rows if r["category"] == cat]
            categories[cat] = self._sum_rows(rows)

        # Group totals
        group_tot = self._sum_rows(book_rows)

        # Constant-FX view: every position at t0 and t1 valued at opening FX_0
        const_fx_0 = sum((r["v_loc_0"] * r["fx_0"] for r in book_rows), F(0))
        const_fx_1 = sum((r["v_loc_1"] * r["fx_0"] for r in book_rows), F(0))
        const_fx_move = const_fx_1 - const_fx_0

        # Group-level decomposition directly from consolidated local currency totals
        group_from_ccy_local = F(0)
        group_from_ccy_trans = F(0)
        group_from_ccy_inter = F(0)
        for ccy, agg in local_by_ccy.items():
            fx = self.fx_rates[ccy]
            d = decompose_direct(agg["v_loc_0"], agg["v_loc_1"], fx["fx_0"], fx["fx_1"])
            group_from_ccy_local += d["local_standalone"]
            group_from_ccy_trans += d["translation_standalone"]
            group_from_ccy_inter += d["interaction"]

        reconciliation_checks = {
            "const_fx_equals_local_standalone": const_fx_move == group_tot["local_standalone"],
            "books_sum_equals_entities_sum": (
                sum((e["total"] for e in entities.values()), F(0)) == group_tot["total"]
            ),
            "books_sum_equals_ccy_consolidated": (
                group_tot["local_standalone"] == group_from_ccy_local
                and group_tot["translation_standalone"] == group_from_ccy_trans
                and group_tot["interaction"] == group_from_ccy_inter
            ),
            "translated_identity": (
                const_fx_move + group_tot["translation_standalone"] + group_tot["interaction"]
                == group_tot["total"]
            ),
            "entity_transfer_net_local_zero": (
                categories["ENTITY_TRANSFER"]["local_standalone"] == 0
                and categories["ENTITY_TRANSFER"]["interaction"] == 0
            ),
            "central_hedge_offsets_overseas_corp": (
                next(r for r in book_rows if r["book_id"] == "OVS-CORP")["d_loc"]
                + next(r for r in book_rows if r["book_id"] == "HDG-CENTRAL-XTR")["d_loc"]
                == 0
            ),
        }

        return {
            "reporting_ccy": "XTS",
            "books": book_rows,
            "local_view": local_by_ccy,
            "constant_fx_view": {
                "v_rep_0_at_fx0": const_fx_0,
                "v_rep_1_at_fx0": const_fx_1,
                "constant_fx_move": const_fx_move,
            },
            "translated_view": group_tot,
            "entities": entities,
            "categories": categories,
            "reconciliation_checks": reconciliation_checks,
        }

    @staticmethod
    def _sum_rows(rows: list[dict]) -> dict:
        v_rep_0 = sum((r["v_rep_0"] for r in rows), F(0))
        v_rep_1 = sum((r["v_rep_1"] for r in rows), F(0))
        total = sum((r["total"] for r in rows), F(0))
        loc = sum((r["local_standalone"] for r in rows), F(0))
        tr = sum((r["translation_standalone"] for r in rows), F(0))
        inter = sum((r["interaction"] for r in rows), F(0))
        return {
            "v_rep_0": v_rep_0,
            "v_rep_1": v_rep_1,
            "total": total,
            "local_standalone": loc,
            "translation_standalone": tr,
            "interaction": inter,
            "forward_local_first": {"local": loc, "translation": tr + inter},
            "reverse_fx_first": {"local": loc + inter, "translation": tr},
            "shapley": {"local": loc + inter / F(2), "translation": tr + inter / F(2)},
        }

    def entity_transfer_summary(self) -> dict:
        gv = self.group_views()
        xfer_rows = [r for r in gv["books"] if r["category"] == "ENTITY_TRANSFER"]
        out_row = next(r for r in xfer_rows if r["book_id"] == "XFER-OUT-OVS")
        in_row = next(r for r in xfer_rows if r["book_id"] == "XFER-IN-HOME")
        net = gv["categories"]["ENTITY_TRANSFER"]
        stationary = decompose_direct(F("-50"), F("-50"), self.fx_rates["XTR"]["fx_0"], self.fx_rates["XTR"]["fx_1"])
        return {
            "out_entity": out_row["entity"],
            "in_entity": in_row["entity"],
            "out_book": out_row,
            "in_book": in_row,
            "group_net": net,
            "stationary_equivalent": stationary,
            "group_invariant_to_transfer": (
                net["total"] == stationary["total"]
                and net["local_standalone"] == 0
                and net["interaction"] == 0
                and net["translation_standalone"] == stationary["translation_standalone"]
            ),
        }

    def central_hedge_summary(self) -> dict:
        gv = self.group_views()
        underlying = next(r for r in gv["books"] if r["book_id"] == "OVS-CORP")
        hedge = next(r for r in gv["books"] if r["book_id"] == "HDG-CENTRAL-XTR")
        combined = self._sum_rows([underlying, hedge])
        return {
            "underlying": underlying,
            "hedge": hedge,
            "combined": combined,
            "net_d_loc": underlying["d_loc"] + hedge["d_loc"],
            "net_constant_fx_move": combined["local_standalone"],
            "net_interaction": combined["interaction"],
            "local_risk_fully_offset": (underlying["d_loc"] + hedge["d_loc"] == 0),
        }

    def buckets_vs_revaluation(self) -> dict:
        """Compare RBI-style repricing bucket gap approximation against exact discounted full revaluation."""
        rows = []
        for b in self.buckets_raw:
            gap = b["rsa"] - b["rsl"]
            r0 = b["base_rate"]
            dr = b["shock_bp"] / F(10000)
            r1 = r0 + dr

            # RBI-style modified duration bucket approximation: dEVE_bucket = -gap * (t_mid / (1 + r0)) * dr
            mod_dur_mid = b["midpoint_years"] / (F(1) + r0)
            deve_bucket = -gap * mod_dur_mid * dr

            # Full revaluation at bucket midpoint maturity (isolates discounting/convexity vs linear duration)
            pv0_mid = gap * _discount_factor(r0, b["midpoint_years"])
            pv1_mid = gap * _discount_factor(r1, b["midpoint_years"])
            deve_reval_mid = pv1_mid - pv0_mid

            # Full revaluation at actual contractual maturity (includes intra-bucket timing skew)
            pv0_act = gap * _discount_factor(r0, b["actual_years"])
            pv1_act = gap * _discount_factor(r1, b["actual_years"])
            deve_reval_act = pv1_act - pv0_act

            diff_total = deve_reval_act - deve_bucket
            diff_timing = deve_reval_act - deve_reval_mid
            diff_convexity_pv = deve_reval_mid - deve_bucket
            assert diff_timing + diff_convexity_pv == diff_total

            rows.append(
                {
                    "bucket_id": b["bucket_id"],
                    "label": b["label"],
                    "rsa": b["rsa"],
                    "rsl": b["rsl"],
                    "gap": gap,
                    "midpoint_years": b["midpoint_years"],
                    "actual_years": b["actual_years"],
                    "deve_bucket": deve_bucket,
                    "deve_reval_mid": deve_reval_mid,
                    "deve_reval_actual": deve_reval_act,
                    "diff_total": diff_total,
                    "diff_timing_skew": diff_timing,
                    "diff_convexity_and_pv": diff_convexity_pv,
                }
            )

        tot_rsa = sum((r["rsa"] for r in rows), F(0))
        tot_rsl = sum((r["rsl"] for r in rows), F(0))
        tot_gap = sum((r["gap"] for r in rows), F(0))
        tot_bucket = sum((r["deve_bucket"] for r in rows), F(0))
        tot_reval_mid = sum((r["deve_reval_mid"] for r in rows), F(0))
        tot_reval_act = sum((r["deve_reval_actual"] for r in rows), F(0))
        tot_diff = tot_reval_act - tot_bucket
        tot_timing = tot_reval_act - tot_reval_mid
        tot_conv = tot_reval_mid - tot_bucket
        assert tot_timing + tot_conv == tot_diff

        return {
            "buckets": rows,
            "total_rsa": tot_rsa,
            "total_rsl": tot_rsl,
            "total_gap": tot_gap,
            "total_deve_bucket": tot_bucket,
            "total_deve_reval_mid": tot_reval_mid,
            "total_deve_reval_actual": tot_reval_act,
            "total_diff": tot_diff,
            "total_diff_timing_skew": tot_timing,
            "total_diff_convexity_and_pv": tot_conv,
        }

    def verify(self) -> list[tuple[str, str]]:
        issues: list[tuple[str, str]] = []
        can = self.canonical()
        rec = self.reciprocal()
        pfx = self.pure_fx()
        gv = self.group_views()
        if not rec["reconciles_to_direct"]:
            issues.append(("RECIPROCAL-MISMATCH", "Reciprocal decomposition failed to reconcile to direct"))
        if can["local_standalone"] != F(20) or can["translation_standalone"] != F(10) or can["interaction"] != F(2):
            issues.append(("CANONICAL-MISMATCH", "Canonical numbers differ from +20, +10, +2"))
        if pfx["local_standalone"] != 0 or pfx["interaction"] != 0 or pfx["translation_standalone"] != F(10):
            issues.append(("PURE-FX-MISMATCH", "Pure FX case failed to isolate +10 translation"))
        for k, ok in gv["reconciliation_checks"].items():
            if not ok:
                issues.append(("GROUP-RECON", f"Group reconciliation check failed: {k}"))
        return issues


def _json_default(obj):
    if isinstance(obj, F):
        return str(obj.numerator) if obj.denominator == 1 else f"{obj.numerator}/{obj.denominator}"
    raise TypeError(f"Not JSON serialisable: {type(obj)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="irr_walk currency-bridge",
        description="Chapter 27: multi-currency FX translation bridge and repricing-bucket comparison",
    )
    ap.add_argument("folder", nargs="?", default=str(DEFAULT_DATA_DIR), help="path to Chapter 27 data folder")
    ap.add_argument("--simple", action="store_true", help="canonical V_loc*FX decomposition (100->120, 1.00->1.10)")
    ap.add_argument("--reciprocal", action="store_true", help="reciprocal quote V_loc/q nonlinearity and reconciliation")
    ap.add_argument("--pure-fx", action="store_true", help="acceptance challenge: unchanged local risk, pure translation")
    ap.add_argument("--group-views", action="store_true", help="multi-currency group local, constant-FX and translated views")
    ap.add_argument("--buckets", action="store_true", help="RBI-style repricing bucket gaps vs discounted full revaluation")
    ap.add_argument("--verify", action="store_true", help="verify all exact Fraction identities")
    ap.add_argument("--json", action="store_true", help="emit JSON output")
    args = ap.parse_args(argv)

    cb = CurrencyBridge(args.folder)
    any_flag = any((args.simple, args.reciprocal, args.pure_fx, args.group_views, args.buckets, args.verify))
    if not any_flag:
        args.simple = True

    out = {}
    if args.verify:
        issues = cb.verify()
        out["verify"] = {"valid": not issues, "issues": issues}
        if not args.json:
            print("VERIFICATION: PASS" if not issues else f"VERIFICATION: FAIL ({len(issues)} issues)")
            for c, m in issues:
                print(f"  {c}: {m}")
        if issues:
            return 2

    if args.simple:
        c = cb.canonical()
        out["simple"] = c
        if not args.json:
            print(f"Canonical V_rep = V_loc * FX: {fmt(c['v_rep_0'])} -> {fmt(c['v_rep_1'])} (total {fmt(c['total'], 2, True)})")
            print(
                f"  Standalone: local {fmt(c['local_standalone'], 2, True)}, "
                f"translation {fmt(c['translation_standalone'], 2, True)}, "
                f"interaction {fmt(c['interaction'], 2, True)}"
            )
            print(
                f"  Forward (local-first): local {fmt(c['forward_local_first']['local'], 2, True)}, "
                f"translation {fmt(c['forward_local_first']['translation'], 2, True)}"
            )
            print(
                f"  Reverse (FX-first):    local {fmt(c['reverse_fx_first']['local'], 2, True)}, "
                f"translation {fmt(c['reverse_fx_first']['translation'], 2, True)}"
            )
            print(
                f"  Shapley (symmetric):   local {fmt(c['shapley']['local'], 2, True)}, "
                f"translation {fmt(c['shapley']['translation'], 2, True)}"
            )

    if args.reciprocal:
        r = cb.reciprocal()
        out["reciprocal"] = r
        if not args.json:
            print(f"Reciprocal V_rep = V_loc / q (q: {r['q_0']} -> {r['q_1']}): total {fmt(r['total'], 2, True)}")
            print(
                f"  pct FX move = {fmt(r['pct_fx_move'] * 100, 4, True)}%, "
                f"pct q move = {fmt(r['pct_q_move'] * 100, 4, True)}% "
                f"(nonlinearity gap = {r['nonlinearity_asymmetry_gap']})"
            )
            print(
                f"  Naive linear translation = {fmt(r['naive_linear_translation'], 4, True)} ({r['naive_linear_translation']}); "
                f"exact = {fmt(r['translation_standalone'], 4, True)}; "
                f"convexity error = {fmt(r['convexity_error'], 4, True)} ({r['convexity_error']})"
            )
            print(
                f"  Reconciles identically to direct (+20, +10, +2): {r['reconciles_to_direct']}"
            )

    if args.pure_fx:
        p = cb.pure_fx()
        out["pure_fx"] = p
        if not args.json:
            print(
                f"Pure FX (V_loc {fmt(p['v_loc_0'])} -> {fmt(p['v_loc_1'])}, FX {fmt(p['fx_0'])} -> {fmt(p['fx_1'])}): "
                f"total {fmt(p['total'], 2, True)} | local {fmt(p['local_standalone'], 2, True)} | "
                f"translation {fmt(p['translation_standalone'], 2, True)} | interaction {fmt(p['interaction'], 2, True)} | "
                f"order_invariant={p['order_invariant']}"
            )

    if args.group_views:
        gv = cb.group_views()
        out["group_views"] = gv
        if not args.json:
            print("Multi-currency group reconciliation (BANK-HOME XTS, BANK-OVERSEAS XTR; reporting XTS):")
            for ccy, agg in gv["local_view"].items():
                print(f"  Local view [{ccy}]: {fmt(agg['v_loc_0'])} -> {fmt(agg['v_loc_1'])} (move {fmt(agg['d_loc'], 2, True)} {ccy})")
            cfx = gv["constant_fx_view"]
            print(f"  Constant-FX view [XTS @ FX0]: {fmt(cfx['v_rep_0_at_fx0'])} -> {fmt(cfx['v_rep_1_at_fx0'])} (move {fmt(cfx['constant_fx_move'], 2, True)} XTS)")
            tv = gv["translated_view"]
            print(
                f"  Translated view  [XTS]:       {fmt(tv['v_rep_0'])} -> {fmt(tv['v_rep_1'])} "
                f"(move {fmt(tv['total'], 2, True)} = local {fmt(tv['local_standalone'], 2, True)} + "
                f"trans {fmt(tv['translation_standalone'], 2, True)} + inter {fmt(tv['interaction'], 2, True)})"
            )
            print(f"  All 6 reconciliation checks PASS: {all(gv['reconciliation_checks'].values())}")

    if args.buckets:
        bk = cb.buckets_vs_revaluation()
        out["buckets"] = bk
        if not args.json:
            print(f"Repricing buckets vs full revaluation (+200 bp parallel shock from 5.00%):")
            print(f"  {'Bucket':<8} {'Gap':>8} {'Bucket dEVE':>13} {'Reval(act)':>13} {'Diff':>11} {'Timing':>11} {'Conv/PV':>11}")
            for r in bk["buckets"]:
                print(
                    f"  {r['label']:<8} {fmt(r['gap'], 2, True):>8} {fmt(r['deve_bucket'], 4, True):>13} "
                    f"{fmt(r['deve_reval_actual'], 4, True):>13} {fmt(r['diff_total'], 4, True):>11} "
                    f"{fmt(r['diff_timing_skew'], 4, True):>11} {fmt(r['diff_convexity_and_pv'], 4, True):>11}"
                )
            print(
                f"  {'TOTAL':<8} {fmt(bk['total_gap'], 2, True):>8} {fmt(bk['total_deve_bucket'], 4, True):>13} "
                f"{fmt(bk['total_deve_reval_actual'], 4, True):>13} {fmt(bk['total_diff'], 4, True):>11} "
                f"{fmt(bk['total_diff_timing_skew'], 4, True):>11} {fmt(bk['total_diff_convexity_and_pv'], 4, True):>11}"
            )

    if args.json:
        print(json.dumps(out, indent=2, default=_json_default))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
