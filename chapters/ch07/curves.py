"""Chapter 7: curves and scenarios (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A tiny rate grid built from quoted instruments: simple-interest deposits up to twelve months and provider zero
rates beyond. Every pillar is stored as a (date, time in years, discount factor) triple, so that the units of the
quotes never leak into interpolation. Interpolation is a stated choice: linear in annually compounded zero rate,
or linear in the log of the discount factor (piecewise-flat continuously compounded forwards). Scenarios add
basis points to annually compounded zero rates at the pillars and are interpolated afterwards. A curve diff
compares two curves tenor by tenor in one unit and flags pillar moves that an average hides.

Conventions (synthetic, stated so they can be challenged):
- Pillar dates: ON = next business date after the curve date; other tenors = curve date plus whole months,
  rolled modified following on the Chapter 5 calendar CAL-XTS. Time t = actual days / 365 from the curve date.
- Deposit quote q (percent, simple, ACT/365F): DF = 1 / (1 + q/100 * t). Zero quote z (percent, annual): DF = (1 + z/100)^-t.
- Zero rate reported in a named unit: annual (default), continuous, simple.
- Flat zero-rate extrapolation outside the pillars. Floats, compared with tolerance 1e-12 by the oracle.
- Simple forward between t1 < t2 on ACT/365F: (DF(t1) / DF(t2) - 1) / (t2 - t1).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
from pathlib import Path

from .close_calendar import Calendar
from .cash_flows import add_months, adjust

METHODS = ("linear_zero", "log_df")
UNITS = ("annual", "continuous", "simple")


class CurveError(ValueError):
    """The curve, scenario or comparison is not well defined on the stated conventions."""


def tenor_months(tenor: str) -> int | None:
    if tenor == "ON":
        return None
    if tenor.endswith("M"):
        return int(tenor[:-1])
    if tenor.endswith("Y"):
        return 12 * int(tenor[:-1])
    raise CurveError(f"unknown tenor {tenor}")


def pillar_date(cal: Calendar, curve_date: dt.date, tenor: str) -> dt.date:
    m = tenor_months(tenor)
    if m is None:
        d = curve_date + dt.timedelta(days=1)
        while not cal.is_business_day(d):
            d += dt.timedelta(days=1)
        return d
    return adjust(cal, add_months(curve_date, m, False), "modified_following")


class Curve:
    def __init__(self, curve_id, currency, curve_date, pillars, method="log_df", known_at=None):
        """pillars: list of (tenor, date, t, df), strictly increasing in t, t > 0."""
        if method not in METHODS:
            raise CurveError(f"unknown interpolation {method}; choose one of {METHODS}")
        ts = [p[2] for p in pillars]
        if any(b <= a for a, b in zip(ts, ts[1:])) or ts[0] <= 0:
            raise CurveError(f"{curve_id}: pillar times must be positive and strictly increasing")
        self.curve_id, self.currency, self.curve_date, self.method, self.known_at = curve_id, currency, curve_date, method, known_at
        self.pillars = list(pillars)

    # --- units
    def zero(self, t: float, unit: str = "annual") -> float:
        df = self.df(t)
        return to_unit(df, t, unit)

    def pillar_zero(self, i: int, unit: str = "annual") -> float:
        _, _, t, df = self.pillars[i]
        return to_unit(df, t, unit)

    # --- interpolation
    def df(self, t: float) -> float:
        if t <= 0:
            return 1.0
        p = self.pillars
        if t <= p[0][2]:
            return (1.0 + self.pillar_zero(0)) ** (-t)
        if t >= p[-1][2]:
            return (1.0 + self.pillar_zero(len(p) - 1)) ** (-t)
        for i in range(len(p) - 1):
            t0, t1 = p[i][2], p[i + 1][2]
            if t0 <= t <= t1:
                w = (t - t0) / (t1 - t0)
                if self.method == "log_df":
                    return math.exp((1 - w) * math.log(p[i][3]) + w * math.log(p[i + 1][3]))
                z = (1 - w) * self.pillar_zero(i) + w * self.pillar_zero(i + 1)
                return (1.0 + z) ** (-t)
        raise CurveError("interpolation fell through")  # pragma: no cover

    def t_of(self, d: dt.date) -> float:
        return (d - self.curve_date).days / 365.0

    def df_on(self, d: dt.date) -> float:
        return self.df(self.t_of(d))

    def forward(self, d1: dt.date, d2: dt.date) -> float:
        """Simple ACT/365F forward rate for the period d1 -> d2, implied by the ratio of discount factors."""
        if not d1 < d2:
            raise CurveError("forward period must have d1 < d2")
        t1, t2 = self.t_of(d1), self.t_of(d2)
        return (self.df(t1) / self.df(t2) - 1.0) / (t2 - t1)

    def with_method(self, method):
        return Curve(self.curve_id, self.currency, self.curve_date, self.pillars, method, self.known_at)

    def shifted(self, scenario: dict) -> "Curve":
        """Add basis points to annually compounded zero rates at the pillars; interpolate afterwards."""
        new = []
        for i, (ten, d, t, df) in enumerate(self.pillars):
            bp = scenario_bp(scenario, ten)
            z = self.pillar_zero(i) + bp / 10000.0
            if z <= -1:
                raise CurveError(f"{scenario['scenario_id']}: zero rate at {ten} falls to or below -100%")
            new.append((ten, d, t, (1.0 + z) ** (-t)))
        return Curve(f"{self.curve_id}+{scenario['scenario_id']}", self.currency, self.curve_date, new, self.method, self.known_at)


def to_unit(df: float, t: float, unit: str) -> float:
    if unit == "annual":
        return df ** (-1.0 / t) - 1.0
    if unit == "continuous":
        return -math.log(df) / t
    if unit == "simple":
        return (1.0 / df - 1.0) / t
    raise CurveError(f"unknown rate unit {unit}; choose one of {UNITS}")


def scenario_bp(scenario: dict, tenor: str) -> float:
    if "parallel_bp" in scenario:
        return float(scenario["parallel_bp"])
    if tenor not in scenario["pillar_bp"]:
        raise CurveError(f"{scenario['scenario_id']}: no shift given for pillar {tenor}")
    return float(scenario["pillar_bp"][tenor])


# ------------------------------------------------------------------ loading

def load_quotes(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        if r["quote_unit"] != "pct":
            raise CurveError(f"{r['curve_id']} {r['tenor']}: quote unit {r['quote_unit']!r}; this loader reads percent only")
        if r["day_count"] != "ACT/365F":
            raise CurveError(f"{r['curve_id']} {r['tenor']}: day count {r['day_count']} not supported")
        if (r["instrument"], r["compounding"]) not in (("deposit", "simple"), ("zero", "annual")):
            raise CurveError(f"{r['curve_id']} {r['tenor']}: {r['instrument']} quoted {r['compounding']} is not a supported pair")
    return rows


def build(rows, curve_id, cal: Calendar, method="log_df") -> Curve:
    rs = [r for r in rows if r["curve_id"] == curve_id]
    if not rs:
        raise CurveError(f"no quotes for {curve_id}")
    cds = {r["curve_date"] for r in rs}
    ccy = {r["currency"] for r in rs}
    if len(cds) != 1 or len(ccy) != 1:
        raise CurveError(f"{curve_id}: quotes disagree on curve date or currency")
    cd = dt.date.fromisoformat(cds.pop())
    tens = [r["tenor"] for r in rs]
    if len(tens) != len(set(tens)):
        raise CurveError(f"{curve_id}: duplicate tenor")
    pillars = []
    for r in rs:
        d = pillar_date(cal, cd, r["tenor"])
        t = (d - cd).days / 365.0
        q = float(r["quote"]) / 100.0
        df = 1.0 / (1.0 + q * t) if r["instrument"] == "deposit" else (1.0 + q) ** (-t)
        pillars.append((r["tenor"], d, t, df))
    pillars.sort(key=lambda p: p[2])
    return Curve(curve_id, ccy.pop(), cd, pillars, method, rs[0]["known_at"])


def load_scenarios(path) -> dict:
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for x in s["scenarios"]:
        if ("parallel_bp" in x) == ("pillar_bp" in x):
            raise CurveError(f"{x['scenario_id']}: give exactly one of parallel_bp or pillar_bp")
        out[x["scenario_id"]] = x
    return out


def load_policy(folder) -> dict:
    return json.loads((Path(folder) / "curve_policy.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ diff

def curve_diff(a: Curve, b: Curve, policy: dict, unit="annual") -> dict:
    if a.currency != b.currency:
        raise CurveError(f"cannot diff {a.curve_id} ({a.currency}) against {b.curve_id} ({b.currency}): different currencies")
    ta, tb = [p[0] for p in a.pillars], [p[0] for p in b.pillars]
    if ta != tb:
        raise CurveError(f"pillar sets differ: {ta} vs {tb}")
    rows = []
    for i, ten in enumerate(ta):
        za, zb = a.pillar_zero(i, unit), b.pillar_zero(i, unit)
        bp = (zb - za) * 10000.0
        rows.append({"tenor": ten, "date_a": a.pillars[i][1], "date_b": b.pillars[i][1], "zero_a": za, "zero_b": zb, "bp": bp,
                     "flag": abs(bp) >= policy["pillar_alert_bp"]})
    mean = sum(r["bp"] for r in rows) / len(rows)
    big = max(rows, key=lambda r: abs(r["bp"]))
    return {"rows": rows, "mean_bp": mean, "max": big, "flags": [r["tenor"] for r in rows if r["flag"]],
            "average_alert": abs(mean) >= policy["average_alert_bp"]}


# ------------------------------------------------------------------ projection and PV of a Chapter 6 tape

def project_floating(tape_rows, curve: Curve, fixings_known: dict) -> list[dict]:
    """Replace PROJECTED floating flows with curve forwards: amount = notional * F(start, end) * days/365."""
    out = []
    for f in tape_rows:
        if f["leg"] == "FLT" and f["status"] == "PROJECTED":
            fwd = curve.forward(f["accrual_start"], f["accrual_end"])
            amt = float(f["balance"]) * fwd * (f["accrual_end"] - f["accrual_start"]).days / 365.0
            out.append({**f, "rate": fwd, "amount_float": amt, "status": "FORWARD"})
        else:
            out.append({**f, "amount_float": float(f["amount"])})
    return out


def pv(rows, curve: Curve) -> float:
    return sum(r["amount_float"] * curve.df_on(r["pay_date"]) for r in rows if r["pay_date"] > curve.curve_date)


# ------------------------------------------------------------------ CLI

def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk curves", description="Chapter 7: curve grid, interpolation, scenarios, curve diff")
    ap.add_argument("folder", help="folder with curve_quotes.csv, scenarios.json, curve_policy.json")
    ap.add_argument("--calendar", default=None, help="calendar folder (default ../ch05 relative to FOLDER)")
    ap.add_argument("--curve", metavar="ID", help="show the pillars of one curve")
    ap.add_argument("--method", choices=METHODS, default=None, help="interpolation (default: the policy's)")
    ap.add_argument("--at", metavar="DATE", help="discount factor, zero rate in three units at a date")
    ap.add_argument("--forward", metavar="D1,D2", help="simple ACT/365F forward between two dates")
    ap.add_argument("--diff", metavar="A,B", help="tenor-by-tenor curve diff")
    ap.add_argument("--scenario", metavar="ID", help="apply a scenario to --curve and show the shifted pillars")
    a = ap.parse_args(argv)
    f = Path(a.folder)
    try:
        cal = Calendar.load(Path(a.calendar) if a.calendar else (f / ".." / "ch05").resolve())
        pol = load_policy(f)
        method = a.method or pol["interpolation"]
        rows = load_quotes(f / "curve_quotes.csv")
        if a.diff:
            ia, ib = a.diff.split(",")
            d = curve_diff(build(rows, ia, cal, method), build(rows, ib, cal, method), pol)
            print(f"curve diff {ia} -> {ib} ({pol['diff_unit']}); alert at {pol['pillar_alert_bp']} bp per pillar, {pol['average_alert_bp']} bp on the average")
            for r in d["rows"]:
                print(f"  {r['tenor']:<4} {r['date_a']} / {r['date_b']}  {r['zero_a'] * 100:8.4f}% -> {r['zero_b'] * 100:8.4f}%  {r['bp']:+8.2f} bp" + ("  ALERT" if r["flag"] else ""))
            print(f"mean pillar move {d['mean_bp']:+.2f} bp ({'ALERT' if d['average_alert'] else 'no average alert'}); largest {d['max']['tenor']} {d['max']['bp']:+.2f} bp; "
                  f"pillar alerts: {', '.join(d['flags']) or 'none'}")
            return 0
        if not a.curve:
            ap.print_help()
            return 0
        c = build(rows, a.curve, cal, method)
        if a.scenario:
            c = c.shifted(load_scenarios(f / "scenarios.json").get(a.scenario) or (_ for _ in ()).throw(CurveError(f"no scenario {a.scenario}")))
        if a.at:
            d = dt.date.fromisoformat(a.at)
            t = c.t_of(d)
            if t <= 0:
                raise CurveError(f"{a.at} is not after the curve date {c.curve_date}")
            print(f"{c.curve_id} {c.method} at {d} (t = {t:.6f}): DF {c.df(t):.10f}; zero annual {c.zero(t) * 100:.6f}%, "
                  f"continuous {c.zero(t, 'continuous') * 100:.6f}%, simple {c.zero(t, 'simple') * 100:.6f}%")
            return 0
        if a.forward:
            d1, d2 = (dt.date.fromisoformat(x) for x in a.forward.split(","))
            print(f"{c.curve_id} {c.method} forward {d1} -> {d2}: {c.forward(d1, d2) * 100:.6f}% (simple, ACT/365F)")
            return 0
        print(f"{c.curve_id} {c.currency} curve date {c.curve_date} known {c.known_at}; interpolation {c.method}")
        for i, (ten, d, t, df) in enumerate(c.pillars):
            print(f"  {ten:<4} {d} t={t:.6f} DF={df:.10f} zero(annual)={c.pillar_zero(i) * 100:.6f}%")
        return 0
    except CurveError as e:
        print(f"REJECTED: {e}")
        return 2
