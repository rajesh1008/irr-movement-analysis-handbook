#!/usr/bin/env python3
"""Chapter 3 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch03_risk_sheet.py {units,mislabel,loss-measures,floor,exec-report,translation,
       naive-mix,per-bp,ratio,facet-diff,conference,key-answers} [args]
Every probe reads data/ch03 (and the Chapter 2 fixtures); nothing is typed in. Money in millions of the stated currency.
"""
import sys
from decimal import Decimal
from pathlib import Path

from irr_walk import risk_sheet as rs
from irr_walk import two_clocks as tc

ROOT = Path(__file__).resolve().parents[1]
D3, D2 = ROOT / "data" / "ch03", ROOT / "data" / "ch02"
SHEET = rs.load_sheet(D3 / "daily_risk_sheet.csv")
SCN = rs.load_scenarios(D3 / "scenarios.csv")
FX = rs.load_fx(D3 / "fx_rates.csv")
P = rs.plain


def units():
    print("The same shock written three ways, converted exactly")
    for v, u in (("0.0025", "decimal"), ("0.25", "pct_points"), ("25", "bp")):
        print(f"{v:>7} {u:<10} = " + " = ".join(f"{P(rs.convert_rate(v, u, t))} {t}" for t in rs.RATE_UNITS))
    print("Scenario register read back in basis points:")
    for k, v in SCN.items():
        print(f"  {k:<15} {P(v):>6} decimal = {P(rs.convert_rate(v, 'decimal', 'bp')):>5} bp = {P(rs.convert_rate(v, 'decimal', 'pct_points')):>4} pct_points")
    print("Money scales: 2.772257 XTS_mn =", P(rs.convert_money("2.772257", "XTS_mn", "XTS_thousand")), "XTS_thousand =",
          P(rs.convert_money("2.772257", "XTS_mn", "XTS_unit")), "XTS_unit")


def mislabel():
    print("What a wrong unit label does to a 25 bp parallel shock (a quarter of a percentage point)")
    for label in ("decimal", "pct_points", "bp"):
        print(f"  figure 0.25 read as {label:<10}: {P(rs.convert_rate('0.25', label, 'bp')):>8} bp")
    print("  reading 0.25 as decimal gives a shock 100 times the percentage-point reading and 10000 times the bp reading of the same digits.")
    c = SHEET["R16"]
    print(f"Row R16 declares shock {P(c.shock_value)} {c.shock_unit} for {c.scenario_id}: that is {P(c.shock_bp)} bp; the register says "
          f"{P(rs.convert_rate(SCN[c.scenario_id], 'decimal', 'bp'))} bp; ratio {P(rs.convert_rate(SCN[c.scenario_id], 'decimal', 'bp') / c.shock_bp)}")
    print("  the stated unit is wrong or the scenario is; either way the cell must not be compared until one is fixed.")


def loss_measures():
    print("Raw (shock minus base) against adverse-loss presentations, ENT-DRB, 31 December 2026, XTS mn")
    print("row  scenario        metric          raw        loss(unfloored)  loss(floored at 0)")
    for rid in ("R01", "R03", "R02", "R04"):
        c = SHEET[rid]
        raw = c.raw_value
        print(f"{rid}  {c.scenario_id:<15} {c.metric_id:<14} {rs.fmt(raw)}  {rs.fmt(rs.adverse_loss(raw)):>14}  {rs.fmt(rs.adverse_loss(raw, True)):>16}")
    r = [SHEET[x].raw_value for x in ("R01", "R03")]
    print(f"worst-case floored earnings loss over the two scenarios = {rs.fmt(max(rs.adverse_loss(x, True) for x in r))}; "
          f"it equals the unfloored loss of the +200 bp scenario ({rs.fmt(rs.adverse_loss(r[0]))}) and says nothing about the -200 bp row.")
    print(f"sum of the two raw earnings cells = {rs.fmt(sum(r))}; sum of their floored losses = {rs.fmt(sum(rs.adverse_loss(x, True) for x in r))}")


def floor():
    print("Information destroyed by a floor: different raw values, one presented figure")
    for raw in ("+2.000000", "+0.300000", "+0.000000", "-0.004000"):
        print(f"  raw {raw} -> floored loss {rs.fmt(rs.adverse_loss(Decimal(raw), True))}")
    print("  Inverse: a presented floored loss of 0.00 means raw >= -0.005 only:", rs.recover_interval("0.00", "adverse_loss_floored", "XTS_mn", "XTS_mn"))
    print("  A presented floored loss of 2.00 means raw = -2.00 +/- 0.005:", rs.recover_interval("2.00", "adverse_loss_floored", "XTS_mn", "XTS_mn"))


def exec_report():
    for line in rs.read_csv(D3 / "executive_report.csv"):
        r = rs.check_exec_line(line, SHEET)
        lo, hi = r["interval"]
        print(f"{r['line_id']} {line['headline']:<52} {r['presented']:>6} {r['presentation']:<21} raw in [{'-inf' if lo is None else P(lo)}, {'+inf' if hi is None else P(hi)}] sheet {r['cell']} {rs.fmt(r['sheet_raw'])} {r['status']}")


def translation():
    print("Translation of ENT-CBG (local XTS) into XTR, EARN_SENS_12M, +200 bp, 31 December 2026")
    loc = SHEET["R05"]
    for rid in ("R05", "R07", "R09"):
        c = SHEET[rid]
        rate = FX[c.fx_rate_id]["rate"] if c.fx_rate_id else Decimal(1)
        print(f"  {rid} {c.currency_basis:<12} rate {rate} {c.fx_rate_id or '-':<22} value {rs.fmt(c.raw_value)} {c.value_unit}")
        err = rs.translation_error(c, SHEET, FX)
        if err is not None:
            print(f"      check: stored minus (local x rate) = {rs.fmt(err, 8)}")
    print("  Group row R11 = R10 + R07 (both already translated at the same rate):", rs.fmt(SHEET["R11"].raw_value), "; check", rs.fmt(rs.translation_error(SHEET["R11"], SHEET, FX), 8))
    print("  Bridge of the translated change R13 (30 Dec) -> R07 (31 Dec):")
    b = rs.fx_bridge(SHEET["R13"], SHEET["R07"], SHEET, FX)
    for k in ("local_prior", "local_new", "rate_prior", "rate_new"):
        print(f"    {k:<20} {b[k]}")
    for k in ("local_effect", "translation_effect", "explained", "actual", "rounding"):
        print(f"    {k:<20} {rs.fmt(b[k], 8)}")
    print("  Bridge of the constant-FX change: same rate on both days gives translation effect 0 by construction.")
    print(f"    constant-fx cell R09 = {rs.fmt(SHEET['R09'].raw_value)} equals local {rs.fmt(loc.raw_value)} x 0.800000 = {rs.fmt(loc.raw_value * FX['FXR-XTS-XTR-BUDGET']['rate'])} (to 6 dp)")


def naive_mix():
    print("The comparison the acceptance challenge forbids: translated cell today against local cell yesterday")
    a, b = SHEET["R12"], SHEET["R07"]
    naive = b.raw_value - a.raw_value
    print(f"  R12 (XTS, 30 Dec) {rs.fmt(a.raw_value)}  ->  R07 (XTR, 31 Dec) {rs.fmt(b.raw_value)}  naive delta {rs.fmt(naive)}")
    true_local = SHEET["R05"].raw_value - a.raw_value
    print(f"  like for like in XTS (R05 - R12) = {rs.fmt(true_local)}; the naive delta has the opposite sign and {P((abs(naive) / abs(true_local)).quantize(Decimal('0.1')))} times the size")
    try:
        rs.compare_cells(a, b)
    except Exception as exc:
        print("  the checker rejects it:", exc)
    try:
        rs.compare_cells(SHEET["R13"], b)
    except Exception as exc:
        print("  and rejects the like-for-like translated pair at two rates:", exc)


def per_bp():
    fx = tc.load_fixture(D2 / "two_clocks_fixture.json")
    d0 = tc.parse_date("2026-12-31")
    print("Sensitivity per basis point, ENT-DRB base case, 12 months (XTS mn); EARN is linear in the shock here, EV is not")
    print("scenario        shock bp   EARN_SENS_12M  per bp        EV_SENS        per bp")
    for sid in ("SCN-PAR-UP-100", "SCN-PAR-UP-200", "SCN-PAR-DN-200"):
        s = fx["scenarios"][sid]
        w = tc.two_horizon_worksheet(fx, d0, 12, s)
        bp = s["parallel_bp"]
        print(f"{sid:<15} {bp:>7}   {w['EARN_SENS']:+13.6f}  {w['EARN_SENS'] / bp:+.8f}  {w['EV_SENS']:+13.6f}  {w['EV_SENS'] / bp:+.8f}")


def ratio():
    fx = tc.load_fixture(D2 / "two_clocks_fixture.json")
    w = tc.two_horizon_worksheet(fx, tc.parse_date("2026-12-31"), 12, fx["scenarios"]["SCN-PAR-UP-200"])
    print(f"ENT-DRB: base NII {w['nii_base']:+.6f}, EARN_SENS_12M {w['EARN_SENS']:+.6f} -> {w['EARN_SENS'] / w['nii_base'] * 100:+.2f} per cent of base NII")
    print(f"         base EV {w['ev_base']:+.6f}, EV_SENS {w['EV_SENS']:+.6f} -> {w['EV_SENS'] / w['ev_base'] * 100:+.2f} per cent of base EV")
    for half in (Decimal("0.5"), Decimal("1.5")):
        n = Decimal(str(w["nii_base"])) * half
        print(f"  if base NII were {n:.6f} (x{half}), the same EARN_SENS would read {Decimal(str(w['EARN_SENS'])) / n * 100:+.2f} per cent")


def facet_diff(a, b):
    x, y = SHEET[a], SHEET[b]
    pairs = (("entity", x.entity_id, y.entity_id), ("currency", f"{x.currency}/{x.currency_basis}/{x.fx_rate_id or '-'}", f"{y.currency}/{y.currency_basis}/{y.fx_rate_id or '-'}"),
             ("scenario", f"{x.scenario_id}/{P(x.shock_bp)}bp", f"{y.scenario_id}/{P(y.shock_bp)}bp"), ("time", x.reporting_date, y.reporting_date),
             ("model", x.model_version, y.model_version), ("reference case", x.reference_case, y.reference_case),
             ("metric", x.metric_id, y.metric_id), ("sign", x.sign_convention, y.sign_convention), ("scale", x.value_unit, y.value_unit))
    print(f"{a} vs {b}")
    for name, p, q in pairs:
        print(f"  {name:<15} {'same' if p == q else 'DIFFERS':<8} {p} | {q}")


def conference():
    r = rs.conference_first_calculation(D3 / "conference_case.csv")
    print("Expert case conference, first calculation (ENT-CNF, EARN_LEVEL_12M, XTS mn, shock +100 bp both days)")
    print(f"  Monday : base {P(r['cells']['C1']['value'])}, shocked {P(r['cells']['C2']['value'])}, sensitivity {P(r['sens_monday'])}")
    print(f"  Tuesday: base {P(r['cells']['C3']['value'])}, shocked {P(r['cells']['C4']['value'])}, sensitivity {P(r['sens_tuesday'])}")
    print(f"  sensitivity moved by {P(r['sens_change'])}; shocked level moved by {r['change_in_shocked']:+}; base level moved by {r['change_in_base']:+}")
    print(f"  {r['change_in_shocked']:+} - {r['change_in_base']:+} = {P(r['change_in_shocked'] - r['change_in_base'])}")
    print("  A report that says 'earnings sensitivity moved +6' has read the shocked cell as the movement.")
    c = {k: v["value"] for k, v in r["cells"].items()}
    print("  Relative sensitivity (per cent of the base level): Monday", f"{r['sens_monday'] / c['C1'] * 100:.2f}", "Tuesday", f"{r['sens_tuesday'] / c['C3'] * 100:.2f}")


def key_answers():
    print("Key figures for the Section 3.12 exercises (all computed from data/ch03)")
    print("G1: R06 x spot rate =", rs.fmt(SHEET["R06"].raw_value * FX["FXR-XTS-XTR-20261231"]["rate"]), "against stored R08", rs.fmt(SHEET["R08"].raw_value),
          "| stored minus recomputed", rs.fmt(rs.translation_error(SHEET["R08"], SHEET, FX), 8))
    print("G2: 0.0125 decimal =", P(rs.convert_rate("0.0125", "decimal", "bp")), "bp; 0.5 pct_points =", P(rs.convert_rate("0.5", "pct_points", "bp")), "bp; 80 bp = 80 bp")
    e = SHEET["R01"].raw_value + SHEET["R03"].raw_value
    v = SHEET["R02"].raw_value + SHEET["R04"].raw_value
    print("G3: earnings sum", rs.fmt(e), "| value sum", rs.fmt(v))
    print("G5: R01 raw", rs.fmt(SHEET["R01"].raw_value), "loss", rs.fmt(rs.adverse_loss(SHEET["R01"].raw_value)), "floored", rs.fmt(rs.adverse_loss(SHEET["R01"].raw_value, True)),
          "| R03 raw", rs.fmt(SHEET["R03"].raw_value), "loss", rs.fmt(rs.adverse_loss(SHEET["R03"].raw_value)), "floored", rs.fmt(rs.adverse_loss(SHEET["R03"].raw_value, True)))
    chg = rs.convert_money(SHEET["R02"].raw_value - rs.convert_money(SHEET["R16"].raw_value, "XTS_thousand", "XTS_mn"), "XTS_mn", "XTS_unit")
    print("R1: R02 minus R16 (if the shock label is a slip) =", rs.fmt(rs.convert_money(SHEET["R02"].raw_value, "XTS_mn", "XTS_mn") - rs.convert_money(SHEET["R16"].raw_value, "XTS_thousand", "XTS_mn")), "XTS_mn =", P(chg), "XTS_unit")
    b = rs.fx_bridge(SHEET["R13"], SHEET["R07"], SHEET, FX)
    alt_local = (b["local_new"] - b["local_prior"]) * b["rate_prior"]
    alt_rate = b["local_new"] * (b["rate_new"] - b["rate_prior"])
    print("R2: other order: local effect at old rate", rs.fmt(alt_local, 8), "| rate effect on new local", rs.fmt(alt_rate, 8), "| sum", rs.fmt(alt_local + alt_rate, 8),
          "| cross term", rs.fmt(b["local_effect"] - alt_local, 8))
    print("I2: recovery of new report lines against the 31 December sheet")
    for lid, ent, scn_id, met, val, unit, pres in (("X1", "ENT-DRB", "SCN-PAR-UP-200", "EV_SENS", "2.8", "XTS_mn", "adverse_loss"),
                                                  ("X2", "ENT-DRB", "SCN-PAR-UP-200", "EV_SENS", "2,772", "XTS_thousand", "adverse_loss"),
                                                  ("X3", "ENT-DRB", "SCN-PAR-UP-200", "EV_SENS", "-2.77", "XTS_mn", "shock_minus_base"),
                                                  ("X4", "ENT-DRB", "SCN-PAR-DN-200", "EV_SENS", "0.10", "XTS_mn", "adverse_loss_floored")):
        r = rs.check_exec_line({"line_id": lid, "entity_id": ent, "currency_basis": "local", "scenario_id": scn_id, "metric_id": met,
                                "presented_value": val, "presented_unit": unit, "presentation": pres}, SHEET)
        lo, hi = r["interval"]
        print(f"  {lid}: {val} {unit} {pres:<21} raw in [{P(lo)}, {'+inf' if hi is None else P(hi)}] sheet {r['cell']} {rs.fmt(r['sheet_raw'])} {r['status']}")
    base = {"C1": Decimal(102), "C2": Decimal(109)}
    tb, ts = Decimal(108), Decimal(118)
    print(f"I3: Tuesday base {tb}, shocked {ts}: sensitivity {P(ts - tb)}; change in sensitivity {P((ts - tb) - (base['C2'] - base['C1']))}; "
          f"shocked cell moved {P(ts - base['C2'])}; base cell moved {P(tb - base['C1'])}")
    r2 = rs.convert_rate("0.0025", "decimal", "bp")
    print("Reassessment: 0.0075 decimal =", P(rs.convert_rate("0.0075", "decimal", "bp")), "bp; 0.35 pct_points =", P(rs.convert_rate("0.35", "pct_points", "bp")), "bp; R03 floored loss", rs.fmt(rs.adverse_loss(SHEET["R03"].raw_value, True)))
    x = SHEET["R10"].raw_value / FX["FXR-XTS-XTR-20261231"]["rate"]
    print("Reassessment: R10 / 0.82 =", rs.fmt(x), "which equals R01", rs.fmt(SHEET["R01"].raw_value))


PROBES = {"units": units, "mislabel": mislabel, "loss-measures": loss_measures, "floor": floor, "exec-report": exec_report,
          "translation": translation, "naive-mix": naive_mix, "per-bp": per_bp, "ratio": ratio, "conference": conference,
          "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) < 2 or (sys.argv[1] not in PROBES and sys.argv[1] != "facet-diff"):
        raise SystemExit(f"usage: {sys.argv[0]} {{{','.join(list(PROBES) + ['facet-diff'])}}}")
    if sys.argv[1] == "facet-diff":
        facet_diff(sys.argv[2], sys.argv[3])
    else:
        PROBES[sys.argv[1]]()
