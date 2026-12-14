"""Chapter 3: read a daily risk sheet.

A risk-sheet row is only a number until six facts are attached to it: entity, currency, scenario, time,
model and reference case. This module makes those facts explicit (a metric card), converts units exactly
(Decimal, never float), reconstructs raw signs from presentation conventions, and refuses comparisons
between cells that do not measure the same thing (for example local-currency against translated).
All data are synthetic (docs/scope-and-assumptions.md, E-04).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import Decimal, getcontext
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import ComparabilityError, ValidationError

getcontext().prec = 50

RATE_UNITS: Dict[str, Decimal] = {"decimal": Decimal(1), "pct_points": Decimal("0.01"), "bp": Decimal("0.0001")}
MONEY_SCALES: Dict[str, Decimal] = {"unit": Decimal(1), "thousand": Decimal(1000), "mn": Decimal(1000000)}
BASES = ("local", "translated", "constant_fx")
CONVENTIONS = ("shock_minus_base", "adverse_loss", "adverse_loss_floored")
SIX_FACTS = ("entity", "currency", "scenario", "time", "model", "reference case")
SHEET_FIELDS = ("row_id", "entity_id", "currency_basis", "currency", "fx_rate_id", "local_row", "scenario_id",
                "shock_value", "shock_unit", "reporting_date", "known_at", "model_version", "reference_case",
                "metric_id", "value", "value_unit", "sign_convention")
SIX = Decimal("0.000001")


def dec(x, what="value") -> Decimal:
    try:
        d = Decimal(str(x).strip().replace(",", ""))
    except Exception as exc:  # InvalidOperation
        raise ValidationError(f"{what}: not a number: {x!r}") from exc
    if not d.is_finite():
        raise ValidationError(f"{what}: not finite: {x!r}")
    return d


def convert_rate(value, from_unit: str, to_unit: str) -> Decimal:
    """Exact conversion between decimal, pct_points and bp. 0.0025 decimal = 0.25 pct_points = 25 bp."""
    for u in (from_unit, to_unit):
        if u not in RATE_UNITS:
            raise ValidationError(f"unknown rate unit {u!r}; expected one of {sorted(RATE_UNITS)}")
    return dec(value) * RATE_UNITS[from_unit] / RATE_UNITS[to_unit]


def split_money_unit(unit: str) -> Tuple[str, str]:
    ccy, _, scale = unit.partition("_")
    if scale not in MONEY_SCALES or not ccy:
        raise ValidationError(f"unknown money unit {unit!r}; expected <CCY>_<unit|thousand|mn>")
    return ccy, scale


def convert_money(value, from_unit: str, to_unit: str) -> Decimal:
    """Rescale a money amount within one currency; refuses a change of currency (that needs a rate)."""
    (c1, s1), (c2, s2) = split_money_unit(from_unit), split_money_unit(to_unit)
    if c1 != c2:
        raise ValidationError(f"cannot rescale {from_unit} to {to_unit}: different currencies need a stated rate")
    return dec(value) * MONEY_SCALES[s1] / MONEY_SCALES[s2]


def plain(d) -> str:
    """Decimal without exponent notation or trailing zeros: Decimal('2E+2') -> '200'."""
    t = format(dec(d).normalize(), "f")
    return t


def fmt(d: Decimal, places: int = 6, signed: bool = True) -> str:
    q = d.quantize(Decimal(1).scaleb(-places))
    if q == 0:
        q = abs(q)
    return f"{q:+.{places}f}" if signed else f"{q:.{places}f}"


@dataclass(frozen=True)
class MetricCard:
    row_id: str
    entity_id: str
    currency_basis: str
    currency: str
    fx_rate_id: str
    local_row: str
    scenario_id: str
    shock_value: Decimal
    shock_unit: str
    reporting_date: str
    known_at: str
    model_version: str
    reference_case: str
    metric_id: str
    value: Decimal
    value_unit: str
    sign_convention: str

    @property
    def shock_decimal(self) -> Decimal:
        return convert_rate(self.shock_value, self.shock_unit, "decimal")

    @property
    def shock_bp(self) -> Decimal:
        return convert_rate(self.shock_value, self.shock_unit, "bp")

    @property
    def raw_value(self) -> Decimal:
        """The value as shock minus base. Refuses a floored convention, which has destroyed the sign."""
        return raw_from_presented(self.value, self.sign_convention)


def _card(rec: Dict[str, str]) -> MetricCard:
    miss = [k for k in SHEET_FIELDS if k not in rec]
    if miss:
        raise ValidationError(f"risk sheet is missing columns {miss}")
    row = rec["row_id"]
    required = ("row_id", "entity_id", "currency_basis", "currency", "scenario_id", "shock_value", "shock_unit",
                "reporting_date", "known_at", "model_version", "reference_case", "metric_id", "value", "value_unit",
                "sign_convention")
    blank = [k for k in required if not rec[k].strip()]
    if blank:
        raise ValidationError(f"row {row}: missing required fields {blank}")
    if rec["currency_basis"] not in BASES:
        raise ValidationError(f"row {row}: currency_basis {rec['currency_basis']!r} not in {BASES}")
    if rec["sign_convention"] not in CONVENTIONS:
        raise ValidationError(f"row {row}: sign_convention {rec['sign_convention']!r} not in {CONVENTIONS}")
    if rec["shock_unit"] not in RATE_UNITS:
        raise ValidationError(f"row {row}: shock_unit {rec['shock_unit']!r} not in {sorted(RATE_UNITS)}")
    split_money_unit(rec["value_unit"])
    return MetricCard(row, rec["entity_id"], rec["currency_basis"], rec["currency"], rec["fx_rate_id"].strip(),
                      rec["local_row"].strip(), rec["scenario_id"], dec(rec["shock_value"], f"row {row} shock"),
                      rec["shock_unit"], rec["reporting_date"], rec["known_at"], rec["model_version"],
                      rec["reference_case"], rec["metric_id"], dec(rec["value"], f"row {row} value"),
                      rec["value_unit"], rec["sign_convention"])


def read_csv(path) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_sheet(path) -> Dict[str, MetricCard]:
    cards: Dict[str, MetricCard] = {}
    for rec in read_csv(path):
        c = _card(rec)
        if c.row_id in cards:
            raise ValidationError(f"duplicate row id {c.row_id}")
        cards[c.row_id] = c
    return cards


def load_scenarios(path) -> Dict[str, Decimal]:
    return {r["scenario_id"]: dec(r["shock_decimal"]) for r in read_csv(path)}


def load_fx(path) -> Dict[str, dict]:
    return {r["rate_id"]: {"from": r["from_ccy"], "to": r["to_ccy"], "rate": dec(r["rate"]), "kind": r["kind"],
                           "as_of": r["as_of"]} for r in read_csv(path)}


# ---- sign conventions --------------------------------------------------------------------------------------

def adverse_loss(raw: Decimal, floored: bool = False) -> Decimal:
    """Presentation of a raw shock-minus-base value as a loss: positive means worse. Optionally floored at 0."""
    loss = -dec(raw)
    return max(loss, Decimal(0)) if floored else loss


def raw_from_presented(value: Decimal, convention: str) -> Decimal:
    if convention == "shock_minus_base":
        return dec(value)
    if convention == "adverse_loss":
        return -dec(value)
    if convention == "adverse_loss_floored":
        raise ValidationError("adverse_loss_floored cannot be turned into a raw value: the floor destroyed the sign "
                              "of every gain; use recover_interval")
    raise ValidationError(f"unknown sign convention {convention!r}")


def rounding_half_width(text: str) -> Decimal:
    """Half a unit in the last displayed place of a presented number, e.g. '2.77' -> 0.005."""
    t = text.strip().replace(",", "")
    places = len(t.split(".")[1]) if "." in t else 0
    return Decimal(5) * Decimal(10) ** (-(places + 1))


def recover_interval(text: str, convention: str, unit_from: str, unit_to: str) -> Tuple[Optional[Decimal], Optional[Decimal]]:
    """Recover the raw (shock minus base) value from a presented figure, as a closed interval in unit_to.

    None marks an unbounded end. A floored zero says only 'raw is at least -half-width'.
    """
    shown = dec(text)
    hw = convert_money(rounding_half_width(text), unit_from, unit_to)
    v = convert_money(shown, unit_from, unit_to)
    if convention == "shock_minus_base":
        return v - hw, v + hw
    if convention == "adverse_loss":
        return -v - hw, -v + hw
    if convention == "adverse_loss_floored":
        if shown > rounding_half_width(text):
            return -v - hw, -v + hw
        return -hw, None          # shown as zero: raw could be zero or any gain
    raise ValidationError(f"unknown sign convention {convention!r}")


def check_exec_line(line: Dict[str, str], sheet: Dict[str, MetricCard]) -> dict:
    """Match one executive-report line to a sheet cell and test whether they can describe the same raw value."""
    match = [c for c in sheet.values()
             if (c.entity_id, c.currency_basis, c.scenario_id, c.metric_id) ==
             (line["entity_id"], line["currency_basis"], line["scenario_id"], line["metric_id"])
             and c.sign_convention == "shock_minus_base"
             and c.reporting_date == max(x.reporting_date for x in sheet.values())]
    if len(match) != 1:
        raise ValidationError(f"line {line['line_id']}: {len(match)} sheet cells match; need exactly one")
    cell = match[0]
    lo, hi = recover_interval(line["presented_value"], line["presentation"], line["presented_unit"], cell.value_unit)
    raw = cell.raw_value
    inside = (lo is None or raw >= lo) and (hi is None or raw <= hi)
    if line["presentation"] == "adverse_loss_floored" and hi is None:
        status = "NOT RECOVERABLE (floored zero; sheet shows a gain)" if raw > 0 else "NOT RECOVERABLE (floored zero)"
        if not inside:
            status = "CONFLICT"
    else:
        status = "CONSISTENT" if inside else "CONFLICT"
    return {"line_id": line["line_id"], "cell": cell.row_id, "presented": line["presented_value"],
            "presentation": line["presentation"], "interval": (lo, hi), "sheet_raw": raw, "status": status,
            "unit": cell.value_unit}


# ---- findings, annotation ------------------------------------------------------------------------------------

def findings(card: MetricCard, scenarios: Dict[str, Decimal], fx: Dict[str, dict],
             sheet: Optional[Dict[str, MetricCard]] = None) -> List[str]:
    """Defects a careful reader would write in the margin of one row."""
    out: List[str] = []
    reg = scenarios.get(card.scenario_id)
    if reg is None:
        out.append(f"scenario {card.scenario_id} is not in the scenario register")
    elif card.shock_decimal != reg:
        out.append(f"shock {plain(card.shock_value)} {card.shock_unit} = {plain(card.shock_bp)} bp but the register says "
                   f"{plain(convert_rate(reg, 'decimal', 'bp'))} bp for {card.scenario_id}")
    if card.currency_basis == "local":
        if card.fx_rate_id or card.local_row:
            out.append("local row carries an fx rate or a local_row link")
        if card.currency != split_money_unit(card.value_unit)[0]:
            out.append("value unit currency differs from the row currency")
    else:
        if not card.fx_rate_id or card.fx_rate_id not in fx:
            out.append(f"{card.currency_basis} row without a known fx rate id ({card.fx_rate_id or 'blank'})")
        elif fx[card.fx_rate_id]["to"] != card.currency:
            out.append("fx rate target currency differs from the row currency")
        if card.currency_basis == "constant_fx" and fx.get(card.fx_rate_id, {}).get("kind") != "budget":
            out.append("constant_fx row not translated at a budget rate")
        if card.currency_basis == "translated" and fx.get(card.fx_rate_id, {}).get("as_of") not in (None, card.reporting_date):
            out.append("translated at a rate dated differently from the reporting date")
        if sheet is not None and card.local_row and card.fx_rate_id in fx:
            err = translation_error(card, sheet, fx)
            if err is not None and abs(err) > Decimal("0.000001"):
                out.append(f"value differs from the translation of {card.local_row} by {fmt(err)}")
    if card.known_at[:10] < card.reporting_date:
        out.append("known_at precedes the reporting date")
    return out


def translation_error(card: MetricCard, sheet: Dict[str, MetricCard], fx: Dict[str, dict]) -> Optional[Decimal]:
    """Value minus the sum of the linked local rows times the rate (None if the row has no links)."""
    if not card.local_row:
        return None
    parts = [p.strip() for p in card.local_row.split("+")]
    rate = fx[card.fx_rate_id]["rate"]
    expected = Decimal(0)
    for p in parts:
        loc = sheet[p]
        cell = loc
        if loc.currency_basis != "local":
            # a group row is built from translated rows at the same rate: add them as they stand
            expected += convert_money(loc.raw_value, loc.value_unit, card.value_unit)
            continue
        expected += convert_money(loc.raw_value, loc.value_unit, f"{loc.currency}_{split_money_unit(card.value_unit)[1]}") * rate
    return card.raw_value - expected


def annotate(card: MetricCard, scenarios: Dict[str, Decimal], fx: Dict[str, dict], sheet=None) -> List[str]:
    """The annotated metric card: six facts in words, then the number and what it means."""
    ccy, scale = split_money_unit(card.value_unit)
    basis = {"local": "in the entity's own currency (no translation)",
             "translated": f"translated at {card.fx_rate_id} ({fx[card.fx_rate_id]['rate']} {fx[card.fx_rate_id]['to']} per {fx[card.fx_rate_id]['from']}, {fx[card.fx_rate_id]['kind']})" if card.fx_rate_id in fx else "translated (rate unknown)",
             "constant_fx": f"translated at the constant rate {card.fx_rate_id}" if card.fx_rate_id else "constant fx"}[card.currency_basis]
    raw = None if card.sign_convention == "adverse_loss_floored" else card.raw_value
    lines = [
        f"CARD {card.row_id}: {card.metric_id} = {card.value} {card.value_unit} ({card.sign_convention})",
        f"  1 entity          : {card.entity_id}",
        f"  2 currency        : {ccy}, {basis}; scale {scale}",
        f"  3 scenario        : {card.scenario_id}, shock {plain(card.shock_value)} {card.shock_unit} = {plain(card.shock_decimal)} decimal = {plain(card.shock_bp)} bp",
        f"  4 time            : business date {card.reporting_date}; known at {card.known_at}",
        f"  5 model           : {card.model_version}",
        f"  6 reference case  : {card.reference_case}",
    ]
    if raw is not None:
        direction = "rises" if raw > 0 else "falls" if raw < 0 else "does not move"
        lines.append(f"  raw reading       : shock minus base = {fmt(raw)} {card.value_unit}: the measure {direction} under the shock")
    else:
        lines.append("  raw reading       : not recoverable (floored)")
    for f in findings(card, scenarios, fx, sheet):
        lines.append(f"  FINDING           : {f}")
    return lines


# ---- comparison ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class CellComparison:
    a: str
    b: str
    unit: str
    raw_a: Decimal
    raw_b: Decimal
    delta: Decimal
    notes: Tuple[str, ...]


def compare_cells(a: MetricCard, b: MetricCard, allow_model_change: bool = False) -> CellComparison:
    """Delta from a to b in a's unit, or ComparabilityError naming every reason the two cells are not comparable.

    A sign-convention difference that loses nothing (shock_minus_base against adverse_loss) is normalised and noted.
    """
    why: List[str] = []
    notes: List[str] = []
    if a.entity_id != b.entity_id:
        why.append(f"entity {a.entity_id} vs {b.entity_id}")
    if a.metric_id != b.metric_id:
        why.append(f"metric {a.metric_id} vs {b.metric_id}")
    if a.scenario_id != b.scenario_id or a.shock_decimal != b.shock_decimal:
        why.append(f"scenario {a.scenario_id} ({plain(a.shock_bp)} bp) vs {b.scenario_id} ({plain(b.shock_bp)} bp)")
    if a.currency != b.currency:
        why.append(f"currency {a.currency} vs {b.currency}")
    if a.currency_basis != b.currency_basis:
        why.append(f"currency basis {a.currency_basis} vs {b.currency_basis}")
    elif a.currency_basis != "local" and a.fx_rate_id != b.fx_rate_id:
        why.append(f"{a.currency_basis} at different rates ({a.fx_rate_id} vs {b.fx_rate_id}): the difference would mix "
                   "the local movement with a translation effect; use fx_bridge")
    if a.reference_case != b.reference_case:
        why.append(f"reference case {a.reference_case} vs {b.reference_case}")
    if a.model_version != b.model_version:
        if allow_model_change:
            notes.append(f"model changed {a.model_version} -> {b.model_version}: the delta includes a model transition")
        else:
            why.append(f"model version {a.model_version} vs {b.model_version}")
    if "adverse_loss_floored" in (a.sign_convention, b.sign_convention):
        why.append("a floored loss measure has lost the sign of every gain")
    if why:
        raise ComparabilityError("; ".join(why))
    if a.sign_convention != b.sign_convention:
        notes.append(f"sign normalised: {a.sign_convention} and {b.sign_convention} both read as shock minus base")
    if split_money_unit(a.value_unit)[1] != split_money_unit(b.value_unit)[1]:
        notes.append(f"scale normalised: {b.value_unit} read in {a.value_unit}")
    ra = a.raw_value
    rb = convert_money(b.raw_value, b.value_unit, a.value_unit)
    return CellComparison(a.row_id, b.row_id, a.value_unit, ra, rb, rb - ra, tuple(notes))


def fx_bridge(prior: MetricCard, new: MetricCard, sheet: Dict[str, MetricCard], fx: Dict[str, dict]) -> dict:
    """Split a change in a translated cell into a local effect and a translation (rate) effect.

    translated_new - translated_prior = (local_new - local_prior) x rate_new  +  local_prior x (rate_new - rate_prior)
    The identity is exact; the remaining line is the rounding of the stored translated values.
    """
    for c in (prior, new):
        if c.currency_basis != "translated" or not c.local_row or "+" in c.local_row:
            raise ValidationError(f"{c.row_id}: fx_bridge needs a translated row linked to one local row")
    lp, ln = sheet[prior.local_row], sheet[new.local_row]
    if (prior.entity_id, prior.metric_id, prior.scenario_id) != (new.entity_id, new.metric_id, new.scenario_id):
        raise ComparabilityError("fx_bridge needs the same entity, metric and scenario")
    rp, rn = fx[prior.fx_rate_id]["rate"], fx[new.fx_rate_id]["rate"]
    unit = f"{split_money_unit(new.value_unit)[0]}_{split_money_unit(new.value_unit)[1]}"
    lvp = convert_money(lp.raw_value, lp.value_unit, f"{lp.currency}_mn")
    lvn = convert_money(ln.raw_value, ln.value_unit, f"{ln.currency}_mn")
    local_eff = (lvn - lvp) * rn
    rate_eff = lvp * (rn - rp)
    total = new.raw_value - prior.raw_value
    return {"local_prior": lvp, "local_new": lvn, "rate_prior": rp, "rate_new": rn, "local_effect": local_eff,
            "translation_effect": rate_eff, "explained": local_eff + rate_eff, "actual": total,
            "rounding": total - (local_eff + rate_eff), "unit": unit}


# ---- the Part I first attempt at the expert case conference -------------------------------------------------------

def conference_first_calculation(path) -> dict:
    """Label the four cells, then separate the same-day scenario difference from the day-to-day change of it."""
    rows = read_csv(path)
    cells = {r["cell_id"]: {"day": r["weekday"], "scenario": r["scenario_id"], "shock_bp": dec(r["shock_bp"]),
                            "value": dec(r["value"])} for r in rows}
    if len({r["entity_id"] for r in rows}) != 1 or len({r["value_unit"] for r in rows}) != 1:
        raise ComparabilityError("conference cells must share one entity and one unit")
    shocks = {c["shock_bp"] for c in cells.values() if c["shock_bp"] != 0}
    if len(shocks) != 1:
        raise ComparabilityError(f"the shock must be the same on both days; found {sorted(shocks)}")
    by = {(c["day"], c["shock_bp"] != 0): c["value"] for c in cells.values()}
    mon_s, tue_s = by[("Monday", True)] - by[("Monday", False)], by[("Tuesday", True)] - by[("Tuesday", False)]
    d_shock = by[("Tuesday", True)] - by[("Monday", True)]
    d_base = by[("Tuesday", False)] - by[("Monday", False)]
    return {"cells": cells, "sens_monday": mon_s, "sens_tuesday": tue_s, "sens_change": tue_s - mon_s,
            "change_in_shocked": d_shock, "change_in_base": d_base,
            "identity_holds": tue_s - mon_s == d_shock - d_base, "shock_bp": shocks.pop()}
