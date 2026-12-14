"""Chapter 2, Two clocks for rates: dated cash-flow calendars, an earnings window and a value stream.

The earnings clock accrues interest inside a window (reporting date, horizon end] on a constant
balance sheet: maturing positions are replaced and demand balances roll. The value clock discounts
every remaining contractual cash flow of the positions that exist on the reporting date, principal
included, with no replacements. Each measure keeps its own unit, horizon and owner.

Conventions (synthetic, stated so they can be challenged):
- Dates are calendar dates; no business-day adjustment (holiday calendars arrive in Chapter 5).
- Accrual uses the position's day count (ACT/365F default, ACT/360 allowed); discounting time is
  always ACT/365F from the reporting date; zero rates are annually compounded, linearly
  interpolated between pillars and flat beyond the last pillar.
- The overnight fixing is the curve's zero rate at pillar 0.
- Scenarios are instantaneous: every accrual after the reporting date and every projected
  post-reset coupon uses the shifted rate; past fixings and accrued interest do not change.
- A cash flow dated on the reporting date has settled and is excluded from value.
Floats are used and compared with tolerance, as in dual_metric.py.
"""
from __future__ import annotations

import calendar as _cal
import copy
import datetime as dt
import json
from pathlib import Path
from typing import Dict, List, Optional

from .models import ValidationError

VALUE_METRIC = "EV_SENS"
DAY_COUNTS = {"ACT/365F": 365.0, "ACT/360": 360.0}
KINDS = ("fixed", "demand")


def parse_date(s) -> dt.date:
    if isinstance(s, dt.date):
        return s
    try:
        return dt.date.fromisoformat(str(s))
    except ValueError as exc:
        raise ValidationError(f"not an ISO date: {s!r}") from exc


def is_month_end(d: dt.date) -> bool:
    return d.day == _cal.monthrange(d.year, d.month)[1]


def add_months(d: dt.date, n: int, eom: Optional[bool] = None) -> dt.date:
    """Calendar month arithmetic. A month-end date stays at month end (31 Jan + 1M = 28/29 Feb)."""
    eom = is_month_end(d) if eom is None else eom
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    last = _cal.monthrange(y, m)[1]
    return dt.date(y, m, last if eom else min(d.day, last))


def earn_metric_id(horizon_months: int) -> str:
    return f"EARN_SENS_{int(horizon_months)}M"


def year_fraction(a: dt.date, b: dt.date, basis: str = "ACT/365F") -> float:
    return (b - a).days / DAY_COUNTS[basis]


class Curve:
    """Annually compounded zero rates at pillars in years; pillar 0 is the overnight fixing."""

    def __init__(self, pillars):
        pts = sorted((float(t), float(r)) for t, r in pillars)
        if not pts or pts[0][0] != 0.0:
            raise ValidationError("curve must have a pillar at 0 years (the overnight fixing)")
        if len({t for t, _ in pts}) != len(pts):
            raise ValidationError("curve pillars must be distinct")
        self.pillars = pts

    def zero(self, t: float) -> float:
        p = self.pillars
        if t <= p[0][0]:
            return p[0][1]
        for (t0, r0), (t1, r1) in zip(p, p[1:]):
            if t <= t1:
                return r0 + (r1 - r0) * (t - t0) / (t1 - t0)
        return p[-1][1]

    def df(self, t: float) -> float:
        return (1.0 + self.zero(t)) ** (-t)

    def shifted(self, scenario: Optional[dict]) -> "Curve":
        return Curve([(t, r + shift_at(scenario, t)) for t, r in self.pillars])


def shift_at(scenario: Optional[dict], t: float) -> float:
    """Scenario shift in decimal at time t (years): parallel_bp, or pillar_bp interpolated linearly."""
    if not scenario:
        return 0.0
    if "parallel_bp" in scenario:
        return float(scenario["parallel_bp"]) / 10000.0
    pts = sorted((float(k), float(v) / 10000.0) for k, v in scenario["pillar_bp"].items())
    return Curve(pts).zero(t) if pts[0][0] == 0.0 else Curve([(0.0, pts[0][1])] + pts).zero(t)


def _check_scenario(scenario):
    if scenario is None:
        return
    if not isinstance(scenario, dict) or not scenario.get("scenario_id"):
        raise ValidationError("scenario must have a scenario_id")
    if ("parallel_bp" in scenario) == ("pillar_bp" in scenario):
        raise ValidationError(f"scenario {scenario.get('scenario_id')}: give exactly one of parallel_bp or pillar_bp")


def load_fixture(path) -> dict:
    with open(Path(path), encoding="utf-8") as fh:
        fx = json.load(fh)
    validate_fixture(fx)
    return fx


def validate_fixture(fx: dict) -> None:
    if not fx.get("positions"):
        raise ValidationError("fixture has no positions")
    if not fx.get("currency"):
        raise ValidationError("fixture must state its currency")
    for p in fx["positions"]:
        pid = p.get("position_id", "?")
        if p.get("currency", fx["currency"]) != fx["currency"]:
            raise ValidationError(f"position {pid}: currency {p.get('currency')} differs from {fx['currency']}; "
                                  "translate in a separate, labelled step")
        if p.get("side") not in ("asset", "liability"):
            raise ValidationError(f"position {pid}: side must be asset or liability")
        if not float(p.get("balance", 0)) > 0:
            raise ValidationError(f"position {pid}: balance must be positive")
        if p.get("kind") not in KINDS:
            raise ValidationError(f"position {pid}: kind must be one of {KINDS}")
        if p.get("day_count", "ACT/365F") not in DAY_COUNTS:
            raise ValidationError(f"position {pid}: unsupported day count {p.get('day_count')!r}")
        if int(p.get("pay_months", 0)) <= 0:
            raise ValidationError(f"position {pid}: pay_months must be a positive whole number")
        if p["kind"] == "fixed":
            s, m = parse_date(p["start"]), parse_date(p["maturity"])
            if not s < m:
                raise ValidationError(f"position {pid}: start must be before maturity")
            k = int(p["pay_months"])
            months = (m.year - s.year) * 12 + (m.month - s.month)
            if months % k or add_months(s, months, is_month_end(s)) != m:
                raise ValidationError(f"position {pid}: maturity is not on the payment schedule (start plus whole periods)")
            sched = pay_dates(p)
            if p.get("reset"):
                r = parse_date(p["reset"]["date"])
                if not (s < r < m) or r not in sched:
                    raise ValidationError(f"position {pid}: reset date must be a payment date strictly inside the life")
    for m in fx.get("metrics", {}).values():
        if not all(m.get(k) for k in ("unit", "horizon", "owner")):
            raise ValidationError("every metric must state unit, horizon and owner")
    if "EARN_SENS" not in fx.get("metrics", {}) or VALUE_METRIC not in fx.get("metrics", {}):
        raise ValidationError("fixture must define both EARN_SENS and EV_SENS metadata")
    for c in fx.get("market_curves", {}).values():
        Curve(c["pillars"])


def pay_dates(p: dict) -> List[dt.date]:
    s, m, k = parse_date(p["start"]), parse_date(p["maturity"]), int(p["pay_months"])
    eom = is_month_end(s)
    out, i = [], 1
    while True:
        d = add_months(s, i * k, eom)
        if d >= m:
            out.append(m)
            return out
        out.append(d)
        i += 1


def periods(p: dict):
    """(period_start, period_end) accrual periods of a fixed position."""
    ds = [parse_date(p["start"])] + pay_dates(p)
    return list(zip(ds, ds[1:]))


def coupon_rate(p: dict, period_start: dt.date, d0: dt.date, scenario: Optional[dict]) -> float:
    """Rate set for an accrual period of a fixed position; after a contractual reset, base rule plus beta x shift."""
    rs = p.get("reset")
    if rs and period_start >= parse_date(rs["date"]):
        t = max(0.0, year_fraction(d0, parse_date(rs["date"])))
        return float(rs["base_rate"]) + float(rs.get("beta", 1.0)) * shift_at(scenario, t)
    return float(p["rate"])


def demand_rate(p: dict, curve: Curve, scenario: Optional[dict]) -> float:
    base = float(p["base_rate"]) if "base_rate" in p else curve.zero(0.0) + float(p.get("spread", 0.0))
    return base + float(p.get("beta", 1.0)) * shift_at(scenario, 0.0)


def last_pay_on_or_before(p: dict, d0: dt.date) -> dt.date:
    """Demand positions pay interest at month end every pay_months; the anchor is the month end on or before d0."""
    d = d0 if is_month_end(d0) else add_months(d0, -1, eom=True)
    return d


def contractual_calendar(p: dict, d0: dt.date, curve: Curve, scenario: Optional[dict] = None) -> List[dict]:
    """Every remaining contractual cash flow of an existing position after d0 (run-off view, no replacement)."""
    d0 = parse_date(d0)
    dc = DAY_COUNTS[p.get("day_count", "ACT/365F")]
    bal = float(p["balance"])
    rows = []
    if p["kind"] == "fixed":
        for ps, pe in periods(p):
            if pe <= d0:
                continue
            r = coupon_rate(p, ps, d0, scenario)
            days = (pe - ps).days
            rows.append({"date": pe, "kind": "interest", "amount": bal * r * days / dc, "rate": r,
                         "period_start": ps, "period_end": pe, "days": days,
                         "days_before_d0": max(0, (min(d0, pe) - ps).days)})
        m = parse_date(p["maturity"])
        if m > d0:
            rows.append({"date": m, "kind": "principal", "amount": bal, "rate": None,
                         "period_start": None, "period_end": None, "days": 0, "days_before_d0": 0})
        return rows
    # demand: repayable at the next day; past fixings (accrued since the last payment) are unchanged
    nd = d0 + dt.timedelta(days=1)
    last = last_pay_on_or_before(p, d0)
    past_days = (d0 - last).days
    base_r = demand_rate(p, curve, None)
    r = demand_rate(p, curve, scenario)
    amt = bal * (base_r * past_days + r * 1) / dc
    rows.append({"date": nd, "kind": "interest", "amount": amt, "rate": r, "period_start": last,
                 "period_end": nd, "days": past_days + 1, "days_before_d0": past_days})
    rows.append({"date": nd, "kind": "principal", "amount": bal, "rate": None,
                 "period_start": None, "period_end": None, "days": 0, "days_before_d0": 0})
    return rows


def present_value(p: dict, d0, curve: Curve, scenario: Optional[dict] = None) -> float:
    d0 = parse_date(d0)
    c = curve.shifted(scenario)
    return sum(r["amount"] * c.df(year_fraction(d0, r["date"])) for r in contractual_calendar(p, d0, curve, scenario))


def _sign(p):
    return 1.0 if p["side"] == "asset" else -1.0


def economic_value(positions, d0, curve: Curve, scenario: Optional[dict] = None) -> float:
    return sum(_sign(p) * present_value(p, d0, curve, scenario) for p in positions)


def horizon_end(d0, horizon_months: int) -> dt.date:
    if int(horizon_months) <= 0:
        raise ValidationError("horizon must be a positive number of months")
    return add_months(parse_date(d0), int(horizon_months))


def _overlap(a0, a1, b0, b1) -> int:
    return max(0, (min(a1, b1) - max(a0, b0)).days)


def window_interest(p: dict, d0, horizon_months: int, curve: Curve, scenario: Optional[dict] = None) -> dict:
    """Interest accrued by one position inside (d0, dH] on a constant balance sheet, split by source."""
    d0 = parse_date(d0)
    dH = horizon_end(d0, horizon_months)
    dc = DAY_COUNTS[p.get("day_count", "ACT/365F")]
    bal = float(p["balance"])
    out = {"contractual": 0.0, "replacement": 0.0, "contractual_days": 0, "replacement_days": 0, "rollover_days": 0}
    if p["kind"] == "demand":
        days = (dH - d0).days
        out["rollover"] = bal * demand_rate(p, curve, scenario) * days / dc
        out["rollover_days"] = days
        out["total"] = out["rollover"]
        return out
    for ps, pe in periods(p):
        n = _overlap(ps, pe, d0, dH)
        if n:
            out["contractual"] += bal * coupon_rate(p, ps, d0, scenario) * n / dc
            out["contractual_days"] += n
    m = parse_date(p["maturity"])
    if m < dH:
        n = (dH - max(m, d0)).days
        t = max(0.0, year_fraction(d0, m))
        rate = float(p.get("replacement_rate", p["rate"])) + shift_at(scenario, t)
        out["replacement"] = bal * rate * n / dc
        out["replacement_days"] = n
    out["total"] = out["contractual"] + out["replacement"]
    return out


def net_interest_income(positions, d0, horizon_months, curve, scenario=None) -> float:
    return sum(_sign(p) * window_interest(p, d0, horizon_months, curve, scenario)["total"] for p in positions)


def market_curve(fx: dict, name: Optional[str] = None, d0=None) -> Curve:
    """The named market curve; when d0 is given, the curve must describe that date (no stale curves)."""
    curves = fx["market_curves"]
    name = name or fx.get("default_curve") or next(iter(curves))
    if name not in curves:
        raise ValidationError(f"unknown curve {name!r}; available: {sorted(curves)}")
    as_of = curves[name].get("as_of")
    if d0 is not None and as_of and parse_date(as_of) != parse_date(d0):
        raise ValidationError(f"curve {name} is as of {as_of}, not the reporting date {parse_date(d0)}")
    return Curve(curves[name]["pillars"])


def curve_for_date(fx: dict, d0) -> str:
    """The default curve if it describes d0, otherwise the unique curve whose as_of is d0."""
    d0 = parse_date(d0)
    curves = fx["market_curves"]
    dflt = fx.get("default_curve")
    if dflt and parse_date(curves[dflt].get("as_of", d0)) == d0:
        return dflt
    same = [k for k, v in curves.items() if v.get("as_of") and parse_date(v["as_of"]) == d0]
    if len(same) == 1:
        return same[0]
    if not same:
        raise ValidationError(f"no market curve is as of {d0}")
    raise ValidationError(f"several curves are as of {d0} ({', '.join(sorted(same))}); name one")


def _active(fx, d0):
    d0 = parse_date(d0)
    act = []
    for p in fx["positions"]:
        if p["kind"] == "fixed" and parse_date(p["maturity"]) <= d0:
            continue
        if p["kind"] == "fixed" and parse_date(p["start"]) > d0:
            raise ValidationError(f"position {p['position_id']}: starts after the reporting date {d0}; "
                                  "a forward-starting position needs its own treatment")
        act.append(p)
    if not act:
        raise ValidationError(f"no position is alive on {d0}")
    return act


def two_horizon_worksheet(fx: dict, d0, horizon_months: int, scenario: dict, curve_name: Optional[str] = None) -> dict:
    """The chapter's work product: one earnings window and one value stream, from the same positions and scenario."""
    _check_scenario(scenario)
    d0 = parse_date(d0)
    curve_name = curve_name or curve_for_date(fx, d0)
    curve = market_curve(fx, curve_name, d0)
    act = _active(fx, d0)
    dH = horizon_end(d0, horizon_months)
    rows = []
    for p in act:
        wb = window_interest(p, d0, horizon_months, curve, None)
        ws = window_interest(p, d0, horizon_months, curve, scenario)
        vb = present_value(p, d0, curve, None)
        vs = present_value(p, d0, curve, scenario)
        s = _sign(p)
        covered = wb["contractual_days"] + wb["replacement_days"] + wb["rollover_days"]
        if covered != (dH - d0).days:
            raise ValidationError(f"DEFECT day audit: {p['position_id']} covers {covered} of {(dH - d0).days} window days")
        rows.append({"position_id": p["position_id"], "side": p["side"], "kind": p["kind"],
                     "nii_base": s * wb["total"] + 0.0, "nii_shock": s * ws["total"] + 0.0,
                     "earn_sens": s * (ws["total"] - wb["total"]) + 0.0,
                     "pv_base": s * vb + 0.0, "pv_shock": s * vs + 0.0, "ev_sens": s * (vs - vb) + 0.0,
                     "replacement_days": wb["replacement_days"], "days_covered": covered})
    earn = sum(r["earn_sens"] for r in rows)
    ev = sum(r["ev_sens"] for r in rows)
    sg = lambda x: "+" if x > 1e-12 else "-" if x < -1e-12 else "0"
    return {"reporting_date": d0.isoformat(), "horizon_end": dH.isoformat(), "horizon_days": (dH - d0).days,
            "scenario_id": scenario["scenario_id"], "curve": curve_name,
            "currency": fx["currency"], "rows": rows,
            "earn_metric": earn_metric_id(horizon_months), "EARN_SENS": earn, "EV_SENS": ev,
            "nii_base": sum(r["nii_base"] for r in rows), "ev_base": sum(r["pv_base"] for r in rows),
            "signs": sg(earn) + "/" + sg(ev), "signs_disagree": sg(earn) != sg(ev) and "0" not in (sg(earn), sg(ev)),
            "prediction": predict_signs(fx, d0, horizon_months, scenario, curve_name),
            "metrics": fx["metrics"]}


def repricing_date(p: dict, d0) -> dt.date:
    """Date from which the position's rate can next change: tomorrow for demand, reset or maturity for fixed."""
    d0 = parse_date(d0)
    if p["kind"] == "demand":
        return d0 + dt.timedelta(days=1)
    rs = p.get("reset")
    if rs and parse_date(rs["date"]) > d0:
        return parse_date(rs["date"])
    return parse_date(p["maturity"])


def predict_signs(fx: dict, d0, horizon_months: int, scenario: dict, curve_name=None) -> dict:
    """Pencil rule before any revaluation. Earnings: balance x time left in the window after repricing.
    Value: minus balance x time to repricing (a crude duration; principal-weighted, coupons ignored)."""
    d0 = parse_date(d0)
    dH = horizon_end(d0, horizon_months)
    s = shift_at(scenario, 0.0) if "parallel_bp" in scenario else shift_at(scenario, 1.0)
    e = v = 0.0
    for p in _active(fx, d0):
        rd = repricing_date(p, d0)
        e += _sign(p) * float(p["balance"]) * max(0, (dH - rd).days + (1 if p["kind"] == "demand" else 0)) / 365.0
        v -= _sign(p) * float(p["balance"]) * max(0.0, year_fraction(d0, rd))
    sg = lambda x: "+" if x > 1e-12 else "-" if x < -1e-12 else "0"
    return {"earnings_gap_years": e, "value_gap_years": v,
            "predicted_signs": sg(e * s) + "/" + sg(v * s)}


def slide_horizon(fx: dict, d0, horizons: List[int], scenario: dict, curve_name=None) -> List[dict]:
    out = []
    for h in horizons:
        w = two_horizon_worksheet(fx, d0, h, scenario, curve_name)
        out.append({"horizon_months": h, "horizon_end": w["horizon_end"], "days": w["horizon_days"],
                    "EARN_SENS": w["EARN_SENS"], "EV_SENS": w["EV_SENS"],
                    "by_position": {r["position_id"]: r["earn_sens"] for r in w["rows"]},
                    "replacement_days": {r["position_id"]: r["replacement_days"] for r in w["rows"]}})
    return out


def classify_flows(fx: dict, d0, horizon_months: int, curve_name=None) -> List[dict]:
    """Which flows enter earnings, which survive into value, and which do both, in base amounts."""
    d0 = parse_date(d0)
    dH = horizon_end(d0, horizon_months)
    curve_name = curve_name or curve_for_date(fx, d0)
    curve = market_curve(fx, curve_name, d0)
    out = []
    for p in _active(fx, d0):
        dc = DAY_COUNTS[p.get("day_count", "ACT/365F")]
        bal = float(p["balance"])
        for r in contractual_calendar(p, d0, curve):
            if r["kind"] == "principal":
                out.append({"position_id": p["position_id"], "date": r["date"].isoformat(), "flow": "principal",
                            "amount": r["amount"], "earnings": 0.0, "value": True,
                            "note": "exchange of principal: never income"})
                continue
            if p["kind"] == "demand":
                inwin = bal * r["rate"] * 1 / dc
            else:
                inwin = bal * r["rate"] * _overlap(r["period_start"], r["period_end"], d0, dH) / dc
            before = bal * (r["rate"] if p["kind"] == "fixed" else demand_rate(p, curve, None)) * r["days_before_d0"] / dc
            after = r["amount"] - inwin - before
            note = []
            if before > 1e-12:
                note.append(f"{r['days_before_d0']}d earned before the reporting date")
            if after > 1e-12:
                note.append("part accrues after the horizon")
            out.append({"position_id": p["position_id"], "date": r["date"].isoformat(), "flow": "interest",
                        "amount": r["amount"], "earnings": inwin, "value": True, "note": "; ".join(note) or "inside the window"})
        w = window_interest(p, d0, horizon_months, curve)
        if p["kind"] == "demand":
            extra = w["rollover"] - bal * demand_rate(p, curve, None) / dc
            out.append({"position_id": p["position_id"], "date": f"to {dH.isoformat()}", "flow": "rollover interest",
                        "amount": extra, "earnings": extra, "value": False,
                        "note": "constant balance sheet: balance assumed re-borrowed daily"})
        elif w["replacement_days"]:
            out.append({"position_id": p["position_id"], "date": f"to {dH.isoformat()}", "flow": "replacement interest",
                        "amount": w["replacement"], "earnings": w["replacement"], "value": False,
                        "note": f"constant balance sheet: {w['replacement_days']}d of a replacement position"})
    return out


def compare_dates(fx: dict, d0, c0: str, d1, c1: str, horizon_months: int, scenario: dict) -> dict:
    """Two reporting dates: contractual interest rates, economic value and both sensitivities."""
    d0, d1 = parse_date(d0), parse_date(d1)
    if not d1 > d0:
        raise ValidationError("the closing date must be after the opening date")
    out = {}
    for tag, d, cn in (("open", d0, c0), ("close", d1, c1)):
        cv = market_curve(fx, cn, d)
        act = _active(fx, d)
        rates = {}
        for p in act:
            if p["kind"] == "demand":
                rates[p["position_id"]] = demand_rate(p, cv, None)
            else:
                nxt = [ps for ps, pe in periods(p) if pe > d][0]
                rates[p["position_id"]] = coupon_rate(p, nxt, d, None)
        w = two_horizon_worksheet(fx, d, horizon_months, scenario, cn)
        out[tag] = {"date": d.isoformat(), "curve": cn, "contractual_rates": rates,
                    "EV": economic_value(act, d, cv), "EV_SENS": w["EV_SENS"], "EARN_SENS": w["EARN_SENS"],
                    "nii_base": w["nii_base"]}
    o, c = out["open"], out["close"]
    out["contractual_interest_unchanged"] = o["contractual_rates"] == c["contractual_rates"]
    out["moves"] = {k: c[k] - o[k] for k in ("EV", "EV_SENS", "EARN_SENS", "nii_base")}
    return out


def with_overrides(fx: dict, overrides: Dict[str, dict]) -> dict:
    """Copy of a fixture with selected position fields replaced; the original is never mutated."""
    new = copy.deepcopy(fx)
    for p in new["positions"]:
        p.update(overrides.get(p["position_id"], {}))
    validate_fixture(new)
    return new
