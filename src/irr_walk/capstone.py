"""Chapter 30: capstone daily walk (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Cold end-to-end daily dual-metric (EARN_SENS_12M and EV_SENS) investigation pack for two dates
(2027-03-04 -> 2027-03-05), two currencies (XTS home, XTR overseas), and two legal-entity perimeters
(BANK-NORTH, BANK-SOUTH) plus GROUP consolidation.

Simultaneously exercises all five capstone elements:
  1. XTS curve revision (CRV-XTS-20270305v2 superseding CRV-XTS-20270305v1).
  2. Entity product transfer (LN-TFR-01 moved BANK-NORTH -> BANK-SOUTH; exact zero at GROUP).
  3. Nonlinear floored exposure (DEP-FLOOR-01 with a binding 2.50% deposit rate floor).
  4. Quiet GROUP headline hiding opposing BANK-NORTH and BANK-SOUTH moves breaching local triggers.
  5. Open material residual (UNEXPLAINED exceeding tolerance and escalation threshold) forcing
     disposition = HOLD_CAUSAL_CLOSURE (causal closure explicitly withheld).

Implements both the production transform and a fully independent benchmark repricer that reads raw
CSV/JSON inputs directly using independent exact Fraction logic without invoking the production transform.
Also implements examiner defence tests:
  - Mid-defence assumption change (--vary-beta 0.55): shifts DEP-FLOOR-01 beta from 0.35 to 0.55,
    recomputes both horizons, and produces a revised signed conclusion with explicit diff.
  - Post-approval vintage change (--vintage-after-approval): mutates the snapshot vintage hash after
    draft approval -> triggers VINTAGE-CHANGED-POST-APPROVAL (exit 2), blocks release on the old draft,
    generates a new evidence pack ID, and preserves the original approved decision immutably.

Every calculation uses exact Fraction arithmetic; display rounds half-up via baselines.fmt. Synthetic throughout.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import baselines as bl

fmt = bl.fmt

EARN_METRIC = "EARN_SENS_12M"
VALUE_METRIC = "EV_SENS"
METRICS = (EARN_METRIC, VALUE_METRIC)
LOCAL_ENTITIES = ("BANK-NORTH", "BANK-SOUTH")
ALL_PERIMETERS = ("BANK-NORTH", "BANK-SOUTH", "GROUP")

DISPOSITION_HOLD_CAUSAL_CLOSURE = "HOLD_CAUSAL_CLOSURE"
DISPOSITION_CLOSED = "CLOSED"
ROUTING_ESCALATE = "ESCALATE"
ROUTING_HOLD = "HOLD"
ROUTING_ROUTINE = "ROUTINE"

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "ch30"


class CapstoneError(ValueError):
    """Base error for Chapter 30 capstone daily walk violations."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


class VintageChangedPostApprovalError(CapstoneError):
    """Raised when snapshot vintage hash changes after draft approval."""

    def __init__(self, message: str, audit_record: Optional[dict] = None):
        self.audit_record = audit_record or {}
        super().__init__("VINTAGE-CHANGED-POST-APPROVAL", message)


# ---------------------------------------------------------------------------
# Canonical exact-rational serialization and SHA-256 hashing
# ---------------------------------------------------------------------------

def _canon_val(v: Any) -> Any:
    if isinstance(v, F):
        return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
    if isinstance(v, dict):
        return {str(k): _canon_val(val) for k, val in sorted(v.items())}
    if isinstance(v, (list, tuple)):
        return [_canon_val(x) for x in v]
    return v


def canonical_json(obj: Any) -> str:
    return json.dumps(_canon_val(obj), sort_keys=True, separators=(",", ":"))


def sha256_canonical(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _read_csv(path: Path) -> List[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# Production Transform (exact Fraction valuation)
# ---------------------------------------------------------------------------

def _prod_pv(cashflows: Sequence[Tuple[int, F]], discount_rate: F) -> F:
    one_plus_r = F(1) + discount_rate
    return sum((cf / (one_plus_r ** t) for t, cf in cashflows), F(0))


def _prod_floored_rate(market_r0: F, beta: F, margin: F, floor_rate: F) -> Tuple[F, bool]:
    unconstrained = beta * market_r0 + margin
    if unconstrained < floor_rate:
        return floor_rate, True
    return unconstrained, False


def _prod_value_position(
    pos: dict,
    curve_pillars: Dict[str, str],
    fx_rate: F,
    shock: F,
    beta_override: Optional[F] = None,
    ignore_floor: bool = False,
) -> Tuple[F, F]:
    """Production transform for a single position returning (EARN_SENS_12M_kXTS, EV_SENS_kXTS)."""
    sign = F(1) if pos["side"] == "asset" else F(-1)
    bal = F(pos["balance"])
    kind = pos["kind"]

    if kind == "fixed":
        mat = int(pos["maturity_years"])
        cpn = F(pos["rate"])
        r_mat = F(curve_pillars[str(mat)])
        cfs = [(t, bal * cpn + (bal if t == mat else F(0))) for t in range(1, mat + 1)]
        ev_local = sign * (_prod_pv(cfs, r_mat + shock) - _prod_pv(cfs, r_mat))
        earn_local = sign * bal * shock * max(F(0), F(1) - F(mat))
        return earn_local * fx_rate, ev_local * fx_rate

    if kind == "floating":
        reset_y = F(pos["reset_years"])
        earn_local = sign * bal * shock * max(F(0), F(1) - reset_y)
        if reset_y == 0:
            ev_local = F(0)
        else:
            r1 = F(curve_pillars["1"])
            cpn = r1 + F(pos["spread"])
            stub_cf = bal * (F(1) + cpn * reset_y)
            ev_local = sign * (
                stub_cf / (F(1) + (r1 + shock) * reset_y)
                - stub_cf / (F(1) + r1 * reset_y)
            )
        return earn_local * fx_rate, ev_local * fx_rate

    if kind == "floored_deposit":
        beta = beta_override if beta_override is not None else F(pos["beta"])
        margin = F(pos["margin"])
        floor_r = F(pos["floor_rate"])
        bmat = int(pos["behavioural_maturity_years"])
        r0 = F(curve_pillars["0"])
        r_disc = F(curve_pillars[str(bmat)])

        if ignore_floor:
            pr_base = beta * r0 + margin
            pr_shock = beta * (r0 + shock) + margin
        else:
            pr_base, _ = _prod_floored_rate(r0, beta, margin, floor_r)
            pr_shock, _ = _prod_floored_rate(r0 + shock, beta, margin, floor_r)

        earn_local = sign * bal * (pr_shock - pr_base)
        cfs_base = [(t, bal * pr_base + (bal if t == bmat else F(0))) for t in range(1, bmat + 1)]
        cfs_shock = [(t, bal * pr_shock + (bal if t == bmat else F(0))) for t in range(1, bmat + 1)]
        ev_local = sign * (_prod_pv(cfs_shock, r_disc + shock) - _prod_pv(cfs_base, r_disc))
        return earn_local * fx_rate, ev_local * fx_rate

    raise CapstoneError("UNSUPPORTED-POSITION-KIND", f"position {pos.get('position_id')}: unknown kind {kind!r}")


def production_transform(
    positions: Sequence[dict],
    curves_by_ccy: Dict[str, Dict[str, str]],
    fx_by_ccy: Dict[str, F],
    shock_bp: int = 200,
    beta_override: Optional[F] = None,
    ignore_floor: bool = False,
) -> Dict[str, Dict[str, F]]:
    """Aggregate exact EARN_SENS_12M and EV_SENS across BANK-NORTH, BANK-SOUTH, and GROUP."""
    shock = F(shock_bp, 10000)
    out: Dict[str, Dict[str, F]] = {
        m: {p: F(0) for p in ALL_PERIMETERS} for m in METRICS
    }
    for pos in positions:
        ccy = pos["currency"]
        ent = pos["entity"]
        earn_v, ev_v = _prod_value_position(
            pos,
            curves_by_ccy[ccy],
            fx_by_ccy[ccy],
            shock,
            beta_override=beta_override,
            ignore_floor=ignore_floor,
        )
        out[EARN_METRIC][ent] += earn_v
        out[EARN_METRIC]["GROUP"] += earn_v
        out[VALUE_METRIC][ent] += ev_v
        out[VALUE_METRIC]["GROUP"] += ev_v
    return out


# ---------------------------------------------------------------------------
# Independent Benchmark Repricer (NO calls to production_transform or its helpers!)
# ---------------------------------------------------------------------------

def independent_benchmark_reprice(
    folder: str | Path = DEFAULT_DATA_DIR,
    beta_override: Optional[str | F] = None,
    xts_close_curve_id: Optional[str] = None,
) -> dict:
    """Re-value the entire t0 and t1 books directly from raw CSV/JSON inputs using independent Fraction algebra.

    Explicitly does NOT call production_transform, _prod_value_position, _prod_pv, or _prod_floored_rate.
    """
    base = Path(folder)
    pol = json.loads((base / "policy.json").read_text(encoding="utf-8"))
    crvs = json.loads((base / "curves.json").read_text(encoding="utf-8"))
    fx_all = json.loads((base / "fx_rates.json").read_text(encoding="utf-8"))
    asm = json.loads((base / "assumptions.json").read_text(encoding="utf-8"))

    shock_dec = F(int(asm["shock_bp"]), 10000)
    b_ov = F(str(beta_override)) if beta_override is not None else None

    def _raw_csv(fname: str) -> List[dict]:
        with open(base / fname, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def _bench_annuity_pv(principal: F, coupon_rate: F, years: int, yld: F) -> F:
        # Independent closed-form geometric series + principal PV:
        # PV = coupon * (1 - (1+y)^(-n)) / y + principal / (1+y)^n
        df_n = F(1) / ((F(1) + yld) ** years)
        if yld == 0:
            annuity_factor = F(years)
        else:
            annuity_factor = (F(1) - df_n) / yld
        return principal * coupon_rate * annuity_factor + principal * df_n

    def _bench_eval_date(rows: List[dict], curve_ids: Dict[str, str], fx_raw: Dict[str, str]) -> Dict[str, Dict[str, F]]:
        totals = {
            "EARN_SENS_12M": {"BANK-NORTH": F(0), "BANK-SOUTH": F(0), "GROUP": F(0)},
            "EV_SENS": {"BANK-NORTH": F(0), "BANK-SOUTH": F(0), "GROUP": F(0)},
        }
        for row in rows:
            ccy = row["currency"]
            ent = row["entity"]
            fx = F(fx_raw[ccy])
            direction = F(1) if row["side"] == "asset" else F(-1)
            notional = F(row["balance"])
            pillars = crvs[curve_ids[ccy]]["pillars"]
            k = row["kind"]

            if k == "fixed":
                n_yr = int(row["maturity_years"])
                c_rate = F(row["rate"])
                y0 = F(pillars[str(n_yr)])
                pv0 = _bench_annuity_pv(notional, c_rate, n_yr, y0)
                pv1 = _bench_annuity_pv(notional, c_rate, n_yr, y0 + shock_dec)
                ev_ccy = direction * (pv1 - pv0)
                rem = F(1) - F(n_yr)
                earn_ccy = direction * notional * shock_dec * (rem if rem > 0 else F(0))
            elif k == "floating":
                tau = F(row["reset_years"])
                frac_yr = F(1) - tau
                earn_ccy = direction * notional * shock_dec * (frac_yr if frac_yr > 0 else F(0))
                if tau == 0:
                    ev_ccy = F(0)
                else:
                    y1 = F(pillars["1"])
                    pay = notional + notional * (y1 + F(row["spread"])) * tau
                    # Algebraic identity: pay/(1+(y1+s)*tau) - pay/(1+y1*tau)
                    ev_ccy = direction * (
                        pay / (F(1) + y1 * tau + shock_dec * tau) - pay / (F(1) + y1 * tau)
                    )
            elif k == "floored_deposit":
                beta = b_ov if b_ov is not None else F(row["beta"])
                mgn = F(row["margin"])
                flr = F(row["floor_rate"])
                n_beh = int(row["behavioural_maturity_years"])
                r_on = F(pillars["0"])
                r_b = F(pillars[str(n_beh)])
                r_paid_0 = max(flr, beta * r_on + mgn)
                r_paid_1 = max(flr, beta * (r_on + shock_dec) + mgn)
                earn_ccy = direction * notional * (r_paid_1 - r_paid_0)
                pv_0 = _bench_annuity_pv(notional, r_paid_0, n_beh, r_b)
                pv_1 = _bench_annuity_pv(notional, r_paid_1, n_beh, r_b + shock_dec)
                ev_ccy = direction * (pv_1 - pv_0)
            else:
                raise ValueError(f"unsupported kind {k}")

            totals["EARN_SENS_12M"][ent] += earn_ccy * fx
            totals["EARN_SENS_12M"]["GROUP"] += earn_ccy * fx
            totals["EV_SENS"][ent] += ev_ccy * fx
            totals["EV_SENS"]["GROUP"] += ev_ccy * fx
        return totals

    t0_rows = _raw_csv("positions_t0.csv")
    t1_rows = _raw_csv("positions_t1.csv")
    c_t0 = {"XTS": pol["xts_curve_open"], "XTR": pol["xtr_curve_open"]}
    c_t1 = {"XTS": xts_close_curve_id or pol["xts_curve_close_v2"], "XTR": pol["xtr_curve_close"]}

    val_t0 = _bench_eval_date(t0_rows, c_t0, fx_all[pol["open_date"]])
    val_t1 = _bench_eval_date(t1_rows, c_t1, fx_all[pol["close_date"]])

    return {
        "method": "INDEPENDENT-CLOSED-FORM-ANNUITY-FRACTION",
        "open_date": pol["open_date"],
        "close_date": pol["close_date"],
        "open_values": val_t0,
        "close_values": val_t1,
    }


# ---------------------------------------------------------------------------
# Capstone Investigation Engine
# ---------------------------------------------------------------------------

class CapstoneEngine:
    """End-to-end Chapter 30 daily dual-metric investigation pack engine."""

    def __init__(self, folder: str | Path = DEFAULT_DATA_DIR):
        self.folder = Path(folder)
        self.policy = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.curves = json.loads((self.folder / "curves.json").read_text(encoding="utf-8"))
        self.fx_rates = json.loads((self.folder / "fx_rates.json").read_text(encoding="utf-8"))
        self.assumptions = json.loads((self.folder / "assumptions.json").read_text(encoding="utf-8"))
        self.reported_close = json.loads((self.folder / "reported_close.json").read_text(encoding="utf-8"))
        self.positions_t0 = _read_csv(self.folder / "positions_t0.csv")
        self.positions_t1 = _read_csv(self.folder / "positions_t1.csv")

    def _fx_map(self, date_str: str) -> Dict[str, F]:
        return {k: F(v) for k, v in self.fx_rates[date_str].items()}

    def _curves_map(self, xts_id: str, xtr_id: str) -> Dict[str, Dict[str, str]]:
        return {
            "XTS": self.curves[xts_id]["pillars"],
            "XTR": self.curves[xtr_id]["pillars"],
        }

    def snapshot_vintage_hash(
        self,
        xts_close_curve_id: Optional[str] = None,
        beta_override: Optional[F] = None,
    ) -> str:
        """Compute deterministic SHA-256 hash over the complete input snapshot vintage."""
        xts_id = xts_close_curve_id or self.policy["xts_curve_close_v2"]
        payload = {
            "open_date": self.policy["open_date"],
            "close_date": self.policy["close_date"],
            "positions_t0": self.positions_t0,
            "positions_t1": self.positions_t1,
            "xts_curve_open": self.curves[self.policy["xts_curve_open"]],
            "xtr_curve_open": self.curves[self.policy["xtr_curve_open"]],
            "xts_curve_close": self.curves[xts_id],
            "xtr_curve_close": self.curves[self.policy["xtr_curve_close"]],
            "fx_rates": self.fx_rates,
            "assumptions": self.assumptions,
            "beta_override": beta_override if beta_override is not None else F(self.assumptions["deposit_beta"]),
        }
        return sha256_canonical(payload)

    # ------------------------------------------------------------------ Floor nonlinearity analysis
    def analyze_floor_nonlinearity(self, beta_override: Optional[F] = None) -> dict:
        """Analyze DEP-FLOOR-01 binding 2.50% floor vs naive linear pass-through on both dates."""
        dep_id = self.policy["floored_position_id"]
        pos_t0 = [p for p in self.positions_t0 if p["position_id"] == dep_id][0]
        pos_t1 = [p for p in self.positions_t1 if p["position_id"] == dep_id][0]
        shock = F(int(self.assumptions["shock_bp"]), 10000)
        beta = beta_override if beta_override is not None else F(pos_t0["beta"])
        margin = F(pos_t0["margin"])
        floor_r = F(pos_t0["floor_rate"])

        results = {}
        for label, pos, crv_id in (
            ("open", pos_t0, self.policy["xts_curve_open"]),
            ("close_v1", pos_t1, self.policy["xts_curve_close_v1"]),
            ("close_v2", pos_t1, self.policy["xts_curve_close_v2"]),
        ):
            pillars = self.curves[crv_id]["pillars"]
            r0 = F(pillars["0"])
            pr_base, base_binds = _prod_floored_rate(r0, beta, margin, floor_r)
            pr_shock, shock_binds = _prod_floored_rate(r0 + shock, beta, margin, floor_r)
            earn_floored, ev_floored = _prod_value_position(pos, pillars, F(1), shock, beta_override=beta, ignore_floor=False)
            earn_linear, ev_linear = _prod_value_position(pos, pillars, F(1), shock, beta_override=beta, ignore_floor=True)
            results[label] = {
                "curve_id": crv_id,
                "market_r0": r0,
                "unconstrained_base_rate": beta * r0 + margin,
                "effective_base_rate": pr_base,
                "effective_shock_rate": pr_shock,
                "floor_binds_base": base_binds,
                "floor_binds_shock": shock_binds,
                "earn_floored": earn_floored,
                "earn_linear": earn_linear,
                "earn_nonlinearity": earn_floored - earn_linear,
                "ev_floored": ev_floored,
                "ev_linear": ev_linear,
                "ev_nonlinearity": ev_floored - ev_linear,
            }

        return {
            "position_id": dep_id,
            "beta": beta,
            "floor_rate": floor_r,
            "margin": margin,
            "dates": results,
            "curve_move_earn_floored": results["close_v2"]["earn_floored"] - results["open"]["earn_floored"],
            "curve_move_earn_linear": results["close_v2"]["earn_linear"] - results["open"]["earn_linear"],
            "curve_revision_v1_to_v2_earn": results["close_v2"]["earn_floored"] - results["close_v1"]["earn_floored"],
        }

    # ------------------------------------------------------------------ Signed Driver Ledger
    def build_driver_ledger(
        self,
        beta_override: Optional[F] = None,
        xts_close_curve_id: Optional[str] = None,
    ) -> dict:
        """Compute exact ordered counterfactual driver bridge for both metrics and all perimeters."""
        shock_bp = int(self.assumptions["shock_bp"])
        fx0 = self._fx_map(self.policy["open_date"])
        fx1 = self._fx_map(self.policy["close_date"])
        c0 = self._curves_map(self.policy["xts_curve_open"], self.policy["xtr_curve_open"])
        c1_v1 = self._curves_map(self.policy["xts_curve_close_v1"], self.policy["xtr_curve_close"])
        xts_final = xts_close_curve_id or self.policy["xts_curve_close_v2"]
        c1_v2 = self._curves_map(xts_final, self.policy["xtr_curve_close"])

        # Transfer counterfactual: move ONLY LN-TFR-01 from BANK-NORTH to BANK-SOUTH on t0 book
        tfr_id = self.policy["transfer_position_id"]
        pos_tfr = []
        for p in self.positions_t0:
            row = dict(p)
            if row["position_id"] == tfr_id:
                row["entity"] = "BANK-SOUTH"
            pos_tfr.append(row)

        s0 = production_transform(self.positions_t0, c0, fx0, shock_bp, beta_override=beta_override)
        s1 = production_transform(pos_tfr, c0, fx0, shock_bp, beta_override=beta_override)
        s2 = production_transform(self.positions_t1, c0, fx0, shock_bp, beta_override=beta_override)
        s3 = production_transform(self.positions_t1, c1_v1, fx0, shock_bp, beta_override=beta_override)
        s4 = production_transform(self.positions_t1, c1_v2, fx0, shock_bp, beta_override=beta_override)
        s5 = production_transform(self.positions_t1, c1_v2, fx1, shock_bp, beta_override=beta_override)

        # Official reported close (for default beta=0.35 & official curve, official_close includes the unmapped feed residual;
        # for counterfactual beta variations we preserve the exact upstream unmapped feed discrepancy on BANK-SOUTH so the
        # unexplained residual stays transparent and exact).
        default_s0 = production_transform(self.positions_t0, c0, fx0, shock_bp)
        default_s5 = production_transform(self.positions_t1, self._curves_map(self.policy["xts_curve_close_v2"], self.policy["xtr_curve_close"]), fx1, shock_bp)
        unmapped_feed_delta: Dict[str, Dict[str, F]] = {m: {} for m in METRICS}
        for m in METRICS:
            for per in ALL_PERIMETERS:
                rep_t1 = F(self.reported_close[self.policy["close_date"]][m][per])
                unmapped_feed_delta[m][per] = rep_t1 - default_s5[m][per]

        ledger: Dict[str, Dict[str, dict]] = {}
        for m in METRICS:
            ledger[m] = {}
            for per in ALL_PERIMETERS:
                opening = s0[m][per]
                if beta_override is None and xts_close_curve_id is None:
                    # Assert opening ties identically to upstream reported t0
                    rep_open = F(self.reported_close[self.policy["open_date"]][m][per])
                    assert opening == rep_open, f"opening mismatch for {m} {per}"
                    closing = F(self.reported_close[self.policy["close_date"]][m][per])
                else:
                    closing = s5[m][per] + unmapped_feed_delta[m][per]

                steps = [
                    ("ENTITY_TRANSFER", s1[m][per] - s0[m][per]),
                    ("VOLUME_AND_MIX", s2[m][per] - s1[m][per]),
                    ("CURVE_MOVE_INITIAL", s3[m][per] - s2[m][per]),
                    ("CURVE_REVISION_XTS", s4[m][per] - s3[m][per]),
                    ("FX_TRANSLATION", s5[m][per] - s4[m][per]),
                ]
                explained_total = sum((d for _, d in steps), F(0))
                modelled_close = s5[m][per]
                unexplained = closing - modelled_close
                observed_total_move = closing - opening

                # Exact mathematical bridge tie-out invariant
                assert opening + explained_total + unexplained == closing
                assert explained_total == modelled_close - opening

                ledger[m][per] = {
                    "metric": m,
                    "perimeter": per,
                    "opening": opening,
                    "steps": [{"driver": name, "signed_delta": val} for name, val in steps],
                    "steps_by_name": {name: val for name, val in steps},
                    "explained_total": explained_total,
                    "modelled_close": modelled_close,
                    "unexplained": unexplained,
                    "closing": closing,
                    "observed_total_move": observed_total_move,
                    "exact_tie_out": (opening + explained_total + unexplained == closing),
                }

        return {
            "open_date": self.policy["open_date"],
            "close_date": self.policy["close_date"],
            "xts_curve_revision": {
                "from": self.policy["xts_curve_close_v1"],
                "to": xts_final,
                "supersedes": self.curves[xts_final]["supersedes"],
            },
            "metrics": ledger,
        }

    # ------------------------------------------------------------------ Benchmark Verification
    def verify_benchmark(
        self,
        beta_override: Optional[F] = None,
        xts_close_curve_id: Optional[str] = None,
    ) -> dict:
        """Compare production transform against independent benchmark repricer within exact tolerance."""
        tol = F(self.policy["benchmark_tolerance_kxts"])
        ledger = self.build_driver_ledger(beta_override=beta_override, xts_close_curve_id=xts_close_curve_id)
        bench = independent_benchmark_reprice(
            self.folder,
            beta_override=beta_override,
            xts_close_curve_id=xts_close_curve_id,
        )

        comparisons: List[dict] = []
        max_abs_diff = F(0)
        for m in METRICS:
            for per in ALL_PERIMETERS:
                prod_open = ledger["metrics"][m][per]["opening"]
                bench_open = bench["open_values"][m][per]
                diff_open = prod_open - bench_open

                prod_close = ledger["metrics"][m][per]["modelled_close"]
                bench_close = bench["close_values"][m][per]
                diff_close = prod_close - bench_close

                max_abs_diff = max(max_abs_diff, abs(diff_open), abs(diff_close))
                comparisons.append({
                    "metric": m,
                    "perimeter": per,
                    "prod_open": prod_open,
                    "bench_open": bench_open,
                    "diff_open": diff_open,
                    "prod_modelled_close": prod_close,
                    "bench_modelled_close": bench_close,
                    "diff_close": diff_close,
                    "within_tolerance": (abs(diff_open) <= tol) and (abs(diff_close) <= tol),
                })

        return {
            "benchmark_method": bench["method"],
            "tolerance_kxts": tol,
            "max_abs_diff": max_abs_diff,
            "exact_zero_diff": max_abs_diff == F(0),
            "all_within_tolerance": all(c["within_tolerance"] for c in comparisons),
            "comparisons": comparisons,
        }

    # ------------------------------------------------------------------ Residual Register
    def build_residual_register(self, ledger: dict) -> dict:
        """Classify every residual, assign named owner, and enforce HOLD_CAUSAL_CLOSURE if material."""
        entries: List[dict] = []
        has_open_material = False
        idx = 1
        for m in METRICS:
            m_pol = self.policy["metrics"][m]
            tol = F(m_pol["residual_tolerance"])
            esc = F(m_pol["residual_escalation"])
            for per in ALL_PERIMETERS:
                res = ledger["metrics"][m][per]["unexplained"]
                abs_res = abs(res)
                if abs_res == F(0):
                    status = "EXPLAINED"
                    material = False
                    escalated = False
                elif abs_res <= tol:
                    status = "WITHIN_TOLERANCE"
                    material = False
                    escalated = False
                elif abs_res <= esc:
                    status = "OPEN_ABOVE_TOLERANCE"
                    material = True
                    escalated = False
                else:
                    status = "OPEN_MATERIAL"
                    material = True
                    escalated = True

                if material and per == "GROUP":
                    has_open_material = True
                if material:
                    has_open_material = True

                if abs_res > F(0):
                    entries.append({
                        "residual_id": f"RES-20270305-{idx:02d}",
                        "metric": m,
                        "perimeter": per,
                        "signed_amount": res,
                        "tolerance": tol,
                        "escalation_threshold": esc,
                        "status": status,
                        "material": material,
                        "exceeds_escalation": escalated,
                        "owner": self.policy["residual_owner"],
                        "due_date": self.policy["residual_due_date"],
                        "next_evidence": (
                            f"Reconcile BANK-SOUTH unmapped legacy sub-ledger feed against upstream {m} engine dump"
                        ),
                    })
                    idx += 1

        disposition = DISPOSITION_HOLD_CAUSAL_CLOSURE if has_open_material else DISPOSITION_CLOSED
        return {
            "disposition": disposition,
            "causal_closure_withheld": has_open_material,
            "open_material_count": sum(1 for e in entries if e["material"]),
            "entries": entries,
        }

    # ------------------------------------------------------------------ Two-Level Routing
    def build_routing(self, ledger: dict, residuals: dict) -> dict:
        """Two-level routing across GROUP headline, local perimeters, and residual gate (ESCALATE / HOLD / ROUTINE)."""
        by_metric: Dict[str, dict] = {}
        all_dispositions_present: set[str] = set()

        for m in METRICS:
            m_pol = self.policy["metrics"][m]
            lt = F(m_pol["local_trigger"])
            gt = F(m_pol["group_trigger"])

            grp_move = ledger["metrics"][m]["GROUP"]["observed_total_move"]
            grp_route = ROUTING_ESCALATE if abs(grp_move) >= gt else ROUTING_ROUTINE
            all_dispositions_present.add(grp_route)

            local_cases: Dict[str, dict] = {}
            opposing_local_breaches = False
            north_move = ledger["metrics"][m]["BANK-NORTH"]["observed_total_move"]
            south_move = ledger["metrics"][m]["BANK-SOUTH"]["observed_total_move"]
            if (
                abs(north_move) >= lt
                and abs(south_move) >= lt
                and (north_move * south_move < F(0))
                and abs(grp_move) < gt
            ):
                opposing_local_breaches = True

            for ent in LOCAL_ENTITIES:
                mv = ledger["metrics"][m][ent]["observed_total_move"]
                route = ROUTING_ESCALATE if abs(mv) >= lt else ROUTING_ROUTINE
                all_dispositions_present.add(route)
                local_cases[ent] = {
                    "entity": ent,
                    "observed_move": mv,
                    "local_trigger": lt,
                    "routing": route,
                    "investigation_open": route == ROUTING_ESCALATE,
                }

            grp_res_entries = [
                e for e in residuals["entries"] if e["metric"] == m and e["perimeter"] == "GROUP"
            ]
            res_route = (
                ROUTING_HOLD
                if any(e["material"] for e in grp_res_entries)
                else ROUTING_ROUTINE
            )
            all_dispositions_present.add(res_route)

            by_metric[m] = {
                "group_observed_move": grp_move,
                "group_trigger": gt,
                "group_headline_routing": grp_route,
                "quiet_group_hiding_local_breaches": opposing_local_breaches,
                "local_routing": local_cases,
                "residual_routing": res_route,
            }

        return {
            "pack_disposition": residuals["disposition"],
            "causal_closure_withheld": residuals["causal_closure_withheld"],
            "dispositions_observed": sorted(all_dispositions_present),
            "by_metric": by_metric,
        }

    # ------------------------------------------------------------------ Full Signed Pack
    def build_pack(
        self,
        pack_id: Optional[str] = None,
        beta_override: Optional[F] = None,
        xts_close_curve_id: Optional[str] = None,
        supersedes: Optional[str] = None,
    ) -> dict:
        """Assemble and sign the complete daily dual-metric investigation pack."""
        pid = pack_id or self.policy["pack_id"]
        beta_used = beta_override if beta_override is not None else F(self.assumptions["deposit_beta"])
        xts_id = xts_close_curve_id or self.policy["xts_curve_close_v2"]

        ledger = self.build_driver_ledger(beta_override=beta_override, xts_close_curve_id=xts_close_curve_id)
        benchmark = self.verify_benchmark(beta_override=beta_override, xts_close_curve_id=xts_close_curve_id)
        residuals = self.build_residual_register(ledger)
        routing = self.build_routing(ledger, residuals)
        floor_analysis = self.analyze_floor_nonlinearity(beta_override=beta_used)
        vintage_hash = self.snapshot_vintage_hash(xts_close_curve_id=xts_id, beta_override=beta_used)

        # Transfer reconciliation summary
        tfr_summary = {
            "position_id": self.policy["transfer_position_id"],
            "from_entity": "BANK-NORTH",
            "to_entity": "BANK-SOUTH",
            "by_metric": {
                m: {
                    "BANK-NORTH": ledger["metrics"][m]["BANK-NORTH"]["steps_by_name"]["ENTITY_TRANSFER"],
                    "BANK-SOUTH": ledger["metrics"][m]["BANK-SOUTH"]["steps_by_name"]["ENTITY_TRANSFER"],
                    "GROUP": ledger["metrics"][m]["GROUP"]["steps_by_name"]["ENTITY_TRANSFER"],
                    "nets_to_zero": ledger["metrics"][m]["GROUP"]["steps_by_name"]["ENTITY_TRANSFER"] == F(0),
                }
                for m in METRICS
            },
        }

        pack = {
            "pack_id": pid,
            "supersedes": supersedes,
            "open_date": self.policy["open_date"],
            "close_date": self.policy["close_date"],
            "reporting_currency": self.policy["reporting_currency"],
            "currencies": list(self.policy["currencies"]),
            "perimeters": list(ALL_PERIMETERS),
            "deposit_beta": beta_used,
            "xts_close_curve_id": xts_id,
            "snapshot_vintage_hash": vintage_hash,
            "disposition": residuals["disposition"],
            "causal_closure_withheld": residuals["causal_closure_withheld"],
            "ledger": ledger,
            "benchmark": benchmark,
            "transfer_reconciliation": tfr_summary,
            "floor_analysis": floor_analysis,
            "residuals": residuals,
            "routing": routing,
        }
        pack["signature_sha256"] = sha256_canonical(pack)
        return pack

    # ------------------------------------------------------------------ Examiner Defence 1: Vary Beta
    def vary_deposit_beta(self, new_beta: str | F = "0.55") -> dict:
        """Mid-defence assumption change: shift DEP-FLOOR-01 beta and produce revised signed conclusion with diff."""
        orig_beta = F(self.assumptions["deposit_beta"])
        rev_beta = F(str(new_beta))

        orig_pack = self.build_pack(pack_id=self.policy["pack_id"])
        rev_pack_id = f"{self.policy['pack_id']}-BETA-{str(rev_beta).replace('/', '_')}"
        rev_pack = self.build_pack(
            pack_id=rev_pack_id,
            beta_override=rev_beta,
            supersedes=self.policy["pack_id"],
        )

        diff_by_metric: Dict[str, dict] = {}
        for m in METRICS:
            orig_g = orig_pack["ledger"]["metrics"][m]["GROUP"]
            rev_g = rev_pack["ledger"]["metrics"][m]["GROUP"]
            orig_n = orig_pack["ledger"]["metrics"][m]["BANK-NORTH"]
            rev_n = rev_pack["ledger"]["metrics"][m]["BANK-NORTH"]
            step_diffs = {
                name: rev_g["steps_by_name"][name] - orig_g["steps_by_name"][name]
                for name in orig_g["steps_by_name"]
            }
            diff_by_metric[m] = {
                "group_opening_orig": orig_g["opening"],
                "group_opening_revised": rev_g["opening"],
                "group_opening_diff": rev_g["opening"] - orig_g["opening"],
                "group_closing_orig": orig_g["closing"],
                "group_closing_revised": rev_g["closing"],
                "group_closing_diff": rev_g["closing"] - orig_g["closing"],
                "group_move_orig": orig_g["observed_total_move"],
                "group_move_revised": rev_g["observed_total_move"],
                "group_move_diff": rev_g["observed_total_move"] - orig_g["observed_total_move"],
                "north_move_diff": rev_n["observed_total_move"] - orig_n["observed_total_move"],
                "step_diffs_group": step_diffs,
            }

        conclusion = {
            "original_pack_id": orig_pack["pack_id"],
            "original_signature_sha256": orig_pack["signature_sha256"],
            "revised_pack_id": rev_pack["pack_id"],
            "revised_signature_sha256": rev_pack["signature_sha256"],
            "original_beta": orig_beta,
            "revised_beta": rev_beta,
            "floor_binds_open_orig": orig_pack["floor_analysis"]["dates"]["open"]["floor_binds_base"],
            "floor_binds_open_revised": rev_pack["floor_analysis"]["dates"]["open"]["floor_binds_base"],
            "floor_binds_close_orig": orig_pack["floor_analysis"]["dates"]["close_v2"]["floor_binds_base"],
            "floor_binds_close_revised": rev_pack["floor_analysis"]["dates"]["close_v2"]["floor_binds_base"],
            "original_disposition": orig_pack["disposition"],
            "revised_disposition": rev_pack["disposition"],
            "diff_by_metric": diff_by_metric,
            "revised_pack": rev_pack,
        }
        return conclusion

    # ------------------------------------------------------------------ Examiner Defence 2: Post-Approval Vintage Change
    def simulate_post_approval_vintage_change(
        self,
        approved_at: str = "2027-03-05T19:30:00",
        release_attempted_at: str = "2027-03-05T21:15:00",
    ) -> dict:
        """Simulate examiner mutating snapshot vintage hash AFTER draft approval.

        Behavior:
          1. Builds and freezes the approved draft decision (CAP-20270305-P1) immutably with SHA-256 digest.
          2. Mutates the active XTS close curve vintage from CRV-XTS-20270305v2 -> CRV-XTS-20270305v3 after approval.
          3. Release gate compares live snapshot_vintage_hash against approved_decision['snapshot_vintage_hash']:
             detects VINTAGE-CHANGED-POST-APPROVAL, blocks release on the old draft (release_allowed = False).
          4. Generates a new evidence pack ID (CAP-20270305-P2, supersedes CAP-20270305-P1) on the new vintage.
          5. Proves the original approved decision remains intact with identical SHA-256 digest.
        """
        draft_pack = self.build_pack(pack_id=self.policy["pack_id"])
        approved_decision = {
            "decision_id": f"DEC-{draft_pack['pack_id']}",
            "pack_id": draft_pack["pack_id"],
            "approved_by": self.policy["approver"],
            "approved_at": approved_at,
            "disposition": draft_pack["disposition"],
            "snapshot_vintage_hash": draft_pack["snapshot_vintage_hash"],
            "pack_signature_sha256": draft_pack["signature_sha256"],
        }
        approved_decision_sha256 = sha256_canonical(approved_decision)
        immutable_decision_copy = copy.deepcopy(approved_decision)

        # Examiner mutates snapshot vintage after draft approval
        mutated_curve_id = self.policy["xts_curve_post_approval_v3"]
        current_vintage_hash = self.snapshot_vintage_hash(xts_close_curve_id=mutated_curve_id)

        vintage_changed = current_vintage_hash != approved_decision["snapshot_vintage_hash"]
        assert vintage_changed, "post-approval mutation must change snapshot vintage hash"

        # Generate new evidence pack ID on the new vintage
        new_pack_id = self.policy["pack_id"].replace("-P1", "-P2")
        if new_pack_id == self.policy["pack_id"]:
            new_pack_id = f"{self.policy['pack_id']}-V2"
        new_evidence_pack = self.build_pack(
            pack_id=new_pack_id,
            xts_close_curve_id=mutated_curve_id,
            supersedes=draft_pack["pack_id"],
        )

        # Verify original approved decision was never altered
        recomputed_decision_sha = sha256_canonical(immutable_decision_copy)
        original_decision_intact = (
            recomputed_decision_sha == approved_decision_sha256
            and immutable_decision_copy == approved_decision
        )

        return {
            "error_code": "VINTAGE-CHANGED-POST-APPROVAL",
            "release_allowed": False,
            "blocked_draft_pack_id": draft_pack["pack_id"],
            "release_attempted_at": release_attempted_at,
            "approved_vintage_hash": approved_decision["snapshot_vintage_hash"],
            "current_vintage_hash": current_vintage_hash,
            "mutated_curve_id": mutated_curve_id,
            "new_evidence_pack_id": new_evidence_pack["pack_id"],
            "new_evidence_pack_signature": new_evidence_pack["signature_sha256"],
            "new_evidence_pack_supersedes": new_evidence_pack["supersedes"],
            "original_approved_decision": immutable_decision_copy,
            "original_decision_sha256": approved_decision_sha256,
            "original_decision_recomputed_sha256": recomputed_decision_sha,
            "original_decision_intact": original_decision_intact,
            "new_evidence_pack": new_evidence_pack,
        }

    def release_draft(self, approved_decision: dict, live_vintage_hash: str) -> dict:
        """Enforce release gate: raises VintageChangedPostApprovalError if vintage hash drifted post-approval."""
        if live_vintage_hash != approved_decision["snapshot_vintage_hash"]:
            audit = self.simulate_post_approval_vintage_change()
            raise VintageChangedPostApprovalError(
                f"draft {approved_decision['pack_id']} cannot be released: "
                f"approved vintage {approved_decision['snapshot_vintage_hash'][:16]} != "
                f"live vintage {live_vintage_hash[:16]}; issued new evidence pack {audit['new_evidence_pack_id']}",
                audit_record=audit,
            )
        return {
            "release_allowed": True,
            "pack_id": approved_decision["pack_id"],
            "snapshot_vintage_hash": live_vintage_hash,
        }


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk capstone")
    ap.add_argument("folder", nargs="?", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--pack", action="store_true", help="build and print the signed daily dual-metric investigation pack")
    ap.add_argument("--benchmark", action="store_true", help="run independent benchmark repricer and verify agreement")
    ap.add_argument("--ledger", action="store_true", help="print exact signed driver ledger for both horizons")
    ap.add_argument("--residuals", action="store_true", help="print residual register with named owner and disposition")
    ap.add_argument("--routing", action="store_true", help="print two-level routing dispositions (ESCALATE / HOLD / ROUTINE)")
    ap.add_argument("--vary-beta", metavar="BETA", default=None, help="mid-defence assumption change on DEP-FLOOR-01 beta (e.g. 0.55)")
    ap.add_argument("--vintage-after-approval", action="store_true", help="trigger post-approval vintage change gate (exits 2)")
    ap.add_argument("--defence", action="store_true", help="print complete examiner defence summary")
    a = ap.parse_args(argv)

    try:
        eng = CapstoneEngine(a.folder)
        pack = eng.build_pack()

        if a.pack:
            print(
                f"SIGNED CAPSTONE PACK {pack['pack_id']} ({pack['open_date']} -> {pack['close_date']}) "
                f"disposition={pack['disposition']} causal_closure_withheld={pack['causal_closure_withheld']}"
            )
            print(f"  vintage_hash={pack['snapshot_vintage_hash'][:16]} signature={pack['signature_sha256'][:16]}")
            for m in METRICS:
                g = pack["ledger"]["metrics"][m]["GROUP"]
                print(
                    f"  {m:<14} GROUP open={fmt(g['opening'], 2):>11} close={fmt(g['closing'], 2):>11} "
                    f"move={fmt(g['observed_total_move'], 2, True):>10} residual={fmt(g['unexplained'], 2, True):>9}"
                )

        if a.benchmark:
            bm = pack["benchmark"]
            print(
                f"BENCHMARK REPRICE ({bm['benchmark_method']}): "
                f"within_tolerance={bm['all_within_tolerance']} exact_zero_diff={bm['exact_zero_diff']} "
                f"max_abs_diff={fmt(bm['max_abs_diff'], 4)}"
            )
            for c in bm["comparisons"]:
                print(
                    f"  {c['metric']:<14} {c['perimeter']:<11} "
                    f"open prod={fmt(c['prod_open'], 2):>11} bench={fmt(c['bench_open'], 2):>11} diff={fmt(c['diff_open'], 4, True)} | "
                    f"close prod={fmt(c['prod_modelled_close'], 2):>11} bench={fmt(c['bench_modelled_close'], 2):>11} diff={fmt(c['diff_close'], 4, True)}"
                )

        if a.ledger:
            print(f"SIGNED DRIVER LEDGER ({pack['open_date']} -> {pack['close_date']})")
            for m in METRICS:
                print(f"  [{m}]")
                for per in ALL_PERIMETERS:
                    row = pack["ledger"]["metrics"][m][per]
                    step_txt = "  ".join(f"{s['driver']}={fmt(s['signed_delta'], 2, True)}" for s in row["steps"])
                    print(
                        f"    {per:<11} open={fmt(row['opening'], 2):>11}  {step_txt}  "
                        f"UNEXPLAINED={fmt(row['unexplained'], 2, True)}  close={fmt(row['closing'], 2):>11}  tie={row['exact_tie_out']}"
                    )

        if a.residuals:
            res = pack["residuals"]
            print(
                f"RESIDUAL REGISTER disposition={res['disposition']} "
                f"causal_closure_withheld={res['causal_closure_withheld']} open_material={res['open_material_count']}"
            )
            for e in res["entries"]:
                print(
                    f"  {e['residual_id']} {e['metric']:<14} {e['perimeter']:<11} "
                    f"amt={fmt(e['signed_amount'], 2, True):>9} tol={fmt(e['tolerance'], 2)} "
                    f"esc={fmt(e['escalation_threshold'], 2)} status={e['status']} owner={e['owner']}"
                )

        if a.routing:
            rt = pack["routing"]
            print(
                f"TWO-LEVEL ROUTING pack_disposition={rt['pack_disposition']} "
                f"dispositions={','.join(rt['dispositions_observed'])}"
            )
            for m in METRICS:
                mr = rt["by_metric"][m]
                print(
                    f"  {m:<14} GROUP={mr['group_headline_routing']} (move={fmt(mr['group_observed_move'], 2, True)}, trigger={fmt(mr['group_trigger'], 2)}) "
                    f"quiet_group_hiding_local={mr['quiet_group_hiding_local_breaches']} residual={mr['residual_routing']}"
                )
                for ent, lc in mr["local_routing"].items():
                    print(
                        f"    {ent:<11} routing={lc['routing']:<8} move={fmt(lc['observed_move'], 2, True):>10} "
                        f"trigger={fmt(lc['local_trigger'], 2)} open={lc['investigation_open']}"
                    )

        if a.vary_beta is not None:
            vb = eng.vary_deposit_beta(a.vary_beta)
            print(
                f"MID-DEFENCE BETA SHIFT {vb['original_beta']} -> {vb['revised_beta']} "
                f"revised_pack={vb['revised_pack_id']} sig={vb['revised_signature_sha256'][:16]}"
            )
            print(
                f"  floor_binds_open: {vb['floor_binds_open_orig']} -> {vb['floor_binds_open_revised']} | "
                f"floor_binds_close: {vb['floor_binds_close_orig']} -> {vb['floor_binds_close_revised']}"
            )
            for m in METRICS:
                dm = vb["diff_by_metric"][m]
                print(
                    f"  {m:<14} GROUP open_diff={fmt(dm['group_opening_diff'], 2, True):>10} "
                    f"close_diff={fmt(dm['group_closing_diff'], 2, True):>10} "
                    f"move_diff={fmt(dm['group_move_diff'], 2, True):>9} "
                    f"rev_disposition={vb['revised_disposition']}"
                )

        if a.defence:
            vb = eng.vary_deposit_beta("0.55")
            pv = eng.simulate_post_approval_vintage_change()
            print(f"EXAMINER DEFENCE SUMMARY pack={pack['pack_id']} disposition={pack['disposition']}")
            print(
                f"  1) Mid-defence beta 0.35->0.55: EARN move_diff={fmt(vb['diff_by_metric'][EARN_METRIC]['group_move_diff'], 2, True)}, "
                f"EV move_diff={fmt(vb['diff_by_metric'][VALUE_METRIC]['group_move_diff'], 2, True)}, "
                f"revised_pack={vb['revised_pack_id']}"
            )
            print(
                f"  2) Post-approval vintage gate: code={pv['error_code']} release_allowed={pv['release_allowed']} "
                f"new_pack={pv['new_evidence_pack_id']} original_decision_intact={pv['original_decision_intact']}"
            )

        if a.vintage_after_approval:
            pv = eng.simulate_post_approval_vintage_change()
            print(
                f"ERROR {pv['error_code']}: blocked release of {pv['blocked_draft_pack_id']} "
                f"(approved_vintage={pv['approved_vintage_hash'][:16]} != current_vintage={pv['current_vintage_hash'][:16]})"
            )
            print(
                f"  new_evidence_pack_id={pv['new_evidence_pack_id']} supersedes={pv['new_evidence_pack_supersedes']} "
                f"sig={pv['new_evidence_pack_signature'][:16]}"
            )
            print(
                f"  original_decision_intact={pv['original_decision_intact']} "
                f"decision_sha256={pv['original_decision_sha256'][:16]}"
            )
            return 2

        return 0
    except CapstoneError as exc:
        print(f"error: {exc}")
        return 2
    except (KeyError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
