"""Command line: python -m irr_walk {walk,dual-metric,lab1,route,two-clocks,risk-sheet,ledger,close-calendar,cash-flows,curves,behaviour,earnings,value,lineage,bridge,counterfactual,interactions,aggregation,baselines,triage,rootcause,restatement,case-engine,retrieval,commentary,alert-eval,controls,adoption,quiet-day,currency-bridge,method-challenge,incident-recon,capstone} ..."""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal

from .dual_metric import dual_metric_report, load_fixture
from .lab1 import attribute_product
from .routing import route_movements
from .workflow import run_workflow_traced
from . import two_clocks as tc
from . import risk_sheet as rs
from .models import ValidationError


def _default(o):
    if isinstance(o, Decimal):
        return str(o)
    raise TypeError(type(o))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "ledger":
        from .walk_ledger import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "cash-flows":
        from .cash_flows import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "curves":
        from .curves import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "behaviour":
        from .behaviour import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "earnings":
        from .earnings import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "lineage":
        from .lineage import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "counterfactual":
        from .counterfactual import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "interactions":
        from .interactions import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "baselines":
        from .baselines import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "triage":
        from .triage import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "rootcause":
        from .rootcause import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "restatement":
        from .restatement import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "case-engine":
        from .case_engine import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "retrieval":
        from .evidence_retrieval import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "commentary":
        from .commentary import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "alert-eval":
        from .alert_eval import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "controls":
        from .controls import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "adoption":
        from .adoption import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "quiet-day":
        from .quiet_day import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "currency-bridge":
        from .currency_bridge import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "method-challenge":
        from .method_challenge import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "incident-recon":
        from .incident_recon import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "capstone":
        from .capstone import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "aggregation":
        from .aggregation import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "bridge":
        from .bridge import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "value":
        from .value import main as _m
        return _m(argv[1:])
    if argv and argv[0] == "close-calendar":
        from .close_calendar import main as _m
        return _m(argv[1:])
    ap = argparse.ArgumentParser(prog="irr_walk")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("walk", help="run the walk workflow on a walk definition JSON")
    w.add_argument("path")
    w.add_argument("--strict", action="store_true", help="exit 3 when the walk is open")
    w.add_argument("--json", action="store_true", help="also print the issue record as JSON")
    w.add_argument("--trace", action="store_true", help="print the transition trace")
    d = sub.add_parser("dual-metric", help="earnings vs economic-value sensitivity for one loan and one deposit")
    d.add_argument("path")
    l = sub.add_parser("lab1", help="attribution of f(q, r) = q * r")
    for n in ("q0", "r0", "q1", "r1"):
        l.add_argument(n)
    r = sub.add_parser("route", help="two-level routing for a case packet JSON")
    r.add_argument("path")
    r.add_argument("--suppress-group-alert", action="store_true")
    t = sub.add_parser("two-clocks", help="Chapter 2: two-horizon worksheet, calendars, flow map, horizon slide, date comparison")
    t.add_argument("path")
    t.add_argument("--date", help="reporting date (default: fixture reporting_date)")
    t.add_argument("--horizon", type=int, default=12, help="earnings window in months (default 12)")
    t.add_argument("--scenario", default="SCN-PAR-UP-200")
    t.add_argument("--curve", help="market curve id for the reporting date")
    t.add_argument("--calendar", action="store_true", help="print each position's contractual cash-flow calendar")
    t.add_argument("--flows", action="store_true", help="classify flows: earnings, value or both")
    t.add_argument("--slide", help="comma-separated horizons in months")
    t.add_argument("--compare", metavar="DATE:CURVE", help="second reporting date and its curve")
    k = sub.add_parser("risk-sheet", help="Chapter 3: annotate, convert, compare and recover signs on a daily risk sheet")
    k.add_argument("path", nargs="?", help="daily risk sheet CSV")
    k.add_argument("--card", metavar="ROW", help="print the annotated metric card of one row")
    k.add_argument("--compare", metavar="A:B", help="compare two rows (exit 2 if not comparable)")
    k.add_argument("--allow-model-change", action="store_true")
    k.add_argument("--fx-bridge", metavar="PRIOR:NEW", help="split a translated change into local and translation effects")
    k.add_argument("--convert", metavar="VALUE:FROM:TO", help="exact unit conversion, e.g. 0.0025:decimal:bp")
    k.add_argument("--exec", dest="exec_report", metavar="CSV", help="check an executive report against the sheet and recover raw signs")
    k.add_argument("--conference", metavar="CSV", help="the first calculation of the expert case conference")
    k.add_argument("--scenarios", default="data/ch03/scenarios.csv")
    k.add_argument("--fx", default="data/ch03/fx_rates.csv")
    a = ap.parse_args(argv)
    if a.cmd == "risk-sheet":
        try:
            return _risk_sheet(a)
        except ValidationError as exc:
            print(f"REJECTED: {exc}", file=sys.stderr)
            return 2
    if a.cmd == "two-clocks":
        try:
            return _two_clocks(a)
        except ValidationError as exc:
            print(f"REJECTED: {exc}", file=sys.stderr)
            return 2
    if a.cmd == "walk":
        out = run_workflow_traced(a.path)
        if a.trace:
            for t in out["trace"]:
                print(f"TRACE {t['transition']:<20} {t['from']:>15} -> {t['to']:<16} {t['outcome']:<8} authority: {t['authority']} | {t['detail']}")
        if out["state"] == "REJECTED":
            print(f"REJECTED: {out['trace'][-1]['detail']}", file=sys.stderr)
            return 2
        if out["state"] == "DEFECT":
            print(f"FAILED: {out['trace'][-1]['detail']}", file=sys.stderr)
            return 4
        res = out["result"]
        print(res["draft"])
        print(f"FINAL STATE: {out['state']}")
        if a.json and res["issue"]:
            print(json.dumps(res["issue"], indent=2, default=_default))
        return 3 if (a.strict and res["walk"].status == "open") else 0
    if a.cmd == "dual-metric":
        fx = load_fixture(a.path)
        for m, meta in fx["metrics"].items():
            print(f"{m}: unit={meta['unit']} | horizon={meta['horizon']} | owner={meta['owner']}")
        for scen, vals in dual_metric_report(fx).items():
            print(scen, " ".join(f"{k}={v:+.6f}" for k, v in vals.items()))
        return 0
    if a.cmd == "route":
        with open(a.path, encoding="utf-8") as fh:
            pk = json.load(fh)
        st = route_movements(pk["group_id"], pk["local_moves"], pk["local_trigger"], pk["group_trigger"],
                             a.suppress_group_alert)
        print(json.dumps(st, indent=2, default=_default))
        return 0
    print(json.dumps(attribute_product(a.q0, a.r0, a.q1, a.r1), indent=2, default=_default))
    return 0


def _risk_sheet(a) -> int:
    from decimal import Decimal
    if a.convert:
        v, f, t = a.convert.split(":")
        fam = rs.RATE_UNITS if f in rs.RATE_UNITS else None
        out = rs.convert_rate(v, f, t) if fam else rs.convert_money(v, f, t)
        print(f"{v} {f} = {rs.plain(out)} {t}")
        return 0
    if a.conference:
        r = rs.conference_first_calculation(a.conference)
        for cid, c in r["cells"].items():
            print(f"{cid}  {c['day']:<8} {c['scenario']:<15} shock {rs.plain(c['shock_bp']):>3} bp  value {rs.plain(c['value'])}")
        print(f"sensitivity Monday  = shocked - base = {rs.plain(r['sens_monday'])}")
        print(f"sensitivity Tuesday = shocked - base = {rs.plain(r['sens_tuesday'])}")
        print(f"change in sensitivity (Tuesday - Monday) = {rs.plain(r['sens_change'])}")
        print(f"change in shocked cell alone             = {r['change_in_shocked']:+}")
        print(f"change in base cell                      = {r['change_in_base']:+}")
        print(f"identity: change in sensitivity = change in shocked - change in base: {r['identity_holds']}")
        return 0
    sheet = rs.load_sheet(a.path)
    scn, fxr = rs.load_scenarios(a.scenarios), rs.load_fx(a.fx)
    if a.card:
        if a.card not in sheet:
            raise ValidationError(f"no row {a.card} in {a.path}")
        print("\n".join(rs.annotate(sheet[a.card], scn, fxr, sheet)))
        return 0
    if a.compare:
        x, y = a.compare.split(":")
        c = rs.compare_cells(sheet[x], sheet[y], a.allow_model_change)
        print(f"{x} -> {y}: {rs.fmt(c.raw_a)} -> {rs.fmt(c.raw_b)} = delta {rs.fmt(c.delta)} {c.unit}")
        for n in c.notes:
            print(f"  note: {n}")
        return 0
    if a.fx_bridge:
        x, y = a.fx_bridge.split(":")
        b = rs.fx_bridge(sheet[x], sheet[y], sheet, fxr)
        print(f"translated change {x} -> {y} ({b['unit']})")
        print(f"  local {b['local_prior']} -> {b['local_new']}; rate {b['rate_prior']} -> {b['rate_new']}")
        print(f"  local effect       (new local - prior local) x new rate  = {rs.fmt(b['local_effect'], 8)}")
        print(f"  translation effect prior local x (new rate - prior rate) = {rs.fmt(b['translation_effect'], 8)}")
        print(f"  explained = {rs.fmt(b['explained'], 8)}; actual change = {rs.fmt(b['actual'], 8)}; rounding of stored values = {rs.fmt(b['rounding'], 8)}")
        return 0
    if a.exec_report:
        for line in rs.read_csv(a.exec_report):
            r = rs.check_exec_line(line, sheet)
            lo, hi = r["interval"]
            iv = f"[{'-inf' if lo is None else rs.plain(lo)}, {'+inf' if hi is None else rs.plain(hi)}]"
            print(f"{r['line_id']}: presented {r['presented']} as {r['presentation']:<20} -> raw {iv} {r['unit']} | sheet {r['cell']} {rs.fmt(r['sheet_raw'])} | {r['status']}")
        return 0
    print(f"Daily risk sheet {a.path}: {len(sheet)} rows")
    print("row  entity   basis        ccy  scenario        shock(bp)  date        model        metric          value        unit          convention")
    for c in sheet.values():
        print(f"{c.row_id:<4} {c.entity_id:<8} {c.currency_basis:<12} {c.currency:<4} {c.scenario_id:<15} {rs.plain(c.shock_bp):>8}  {c.reporting_date}  {c.model_version:<11}  {c.metric_id:<14} {c.value:>12} {c.value_unit:<13} {c.sign_convention}")
    n = 0
    for c in sheet.values():
        for f in rs.findings(c, scn, fxr, sheet):
            n += 1
            print(f"FINDING {c.row_id}: {f}")
    print(f"findings: {n}")
    return 0


def _two_clocks(a) -> int:
    fx = tc.load_fixture(a.path)
    d0 = a.date or fx["reporting_date"]
    if a.scenario not in fx.get("scenarios", {}):
        raise ValidationError(f"unknown scenario {a.scenario!r}")
    scn = fx["scenarios"][a.scenario]
    cn = a.curve or tc.curve_for_date(fx, d0)
    if a.calendar:
        cv = tc.market_curve(fx, cn, d0)
        for p in tc._active(fx, d0):
            print(f"{p['position_id']} ({p['side']}, {p['product']}): contractual calendar after {d0}, base curve {cn}")
            print("  pay date    kind       period                    days  rate     amount      t(yrs)   DF        PV")
            for r in tc.contractual_calendar(p, d0, cv):
                t = tc.year_fraction(tc.parse_date(d0), r["date"])
                per = f"{r['period_start']}..{r['period_end']}" if r["period_start"] else "-"
                rate = f"{r['rate']:.4%}" if r["rate"] is not None else "-"
                print(f"  {r['date']}  {r['kind']:<9}  {per:<24}  {r['days']:>4}  {rate:<7}  {r['amount']:>10.6f}  {t:7.4f}  {cv.df(t):.6f}  {r['amount'] * cv.df(t):10.6f}")
            print(f"  PV {tc.present_value(p, d0, cv):.6f}")
        return 0
    if a.flows:
        print(f"Flow map at {d0}, window to {tc.horizon_end(d0, a.horizon)}, base curve {cn} (XTS mn)")
        print("position   date            flow                  amount    in earnings  in value  note")
        for r in tc.classify_flows(fx, d0, a.horizon, cn):
            print(f"{r['position_id']:<10} {r['date']:<15} {r['flow']:<20} {r['amount']:>9.6f}  {r['earnings']:>10.6f}  {'yes' if r['value'] else 'no':<8}  {r['note']}")
        return 0
    if a.slide:
        hs = [int(h) for h in a.slide.split(",")]
        print(f"Horizon slide at {d0}, scenario {a.scenario} (XTS mn; EV_SENS does not depend on the window)")
        ids = [p["position_id"] for p in tc._active(fx, d0)]
        print("H(m)  window end   days  " + "  ".join(f"{i:>10}" for i in ids) + "   EARN_SENS    EV_SENS")
        for r in tc.slide_horizon(fx, d0, hs, scn, cn):
            print(f"{r['horizon_months']:>4}  {r['horizon_end']}  {r['days']:>4}  " + "  ".join(f"{r['by_position'][i]:>+10.6f}" for i in ids)
                  + f"  {r['EARN_SENS']:>+10.6f} {r['EV_SENS']:>+10.6f}")
        return 0
    if a.compare:
        d1, c1 = a.compare.split(":", 1)
        out = tc.compare_dates(fx, d0, cn, d1, c1, a.horizon, scn)
        for k in ("open", "close"):
            o = out[k]
            rates = ", ".join(f"{p} {r:.4%}" for p, r in o["contractual_rates"].items())
            print(f"{k:<5} {o['date']} curve {o['curve']}: contractual rates [{rates}] | EV {o['EV']:+.6f} | "
                  f"{tc.earn_metric_id(a.horizon)} {o['EARN_SENS']:+.6f} | EV_SENS {o['EV_SENS']:+.6f}")
        m = out["moves"]
        print(f"contractual interest unchanged: {out['contractual_interest_unchanged']}")
        print(f"moves: EV {m['EV']:+.6f} | {tc.earn_metric_id(a.horizon)} {m['EARN_SENS']:+.6f} | EV_SENS {m['EV_SENS']:+.6f} | base NII {m['nii_base']:+.6f}")
        return 0
    w = tc.two_horizon_worksheet(fx, d0, a.horizon, scn, cn)
    em = w["earn_metric"]
    print(f"Two-horizon worksheet {fx['fixture_id']} | entity {fx.get('entity_id')} | {w['currency']} mn | reporting date {w['reporting_date']} | scenario {w['scenario_id']} | curve {w['curve']}")
    print(f"{em}: window ({w['reporting_date']}, {w['horizon_end']}] = {w['horizon_days']} days | owner: {fx['metrics']['EARN_SENS']['owner']}")
    print(f"EV_SENS: all remaining contractual flows, valued at {w['reporting_date']} | owner: {fx['metrics']['EV_SENS']['owner']}")
    print("position   side       NII base    NII shock   EARN_SENS    PV base      PV shock     EV_SENS")
    for r in w["rows"]:
        print(f"{r['position_id']:<10} {r['side']:<9} {r['nii_base']:>+10.6f} {r['nii_shock']:>+10.6f} {r['earn_sens']:>+10.6f}  {r['pv_base']:>+11.6f} {r['pv_shock']:>+11.6f} {r['ev_sens']:>+10.6f}")
    print(f"total                {w['nii_base']:>+10.6f} {w['nii_base'] + w['EARN_SENS']:>+10.6f} {w['EARN_SENS']:>+10.6f}  {w['ev_base']:>+11.6f} {w['ev_base'] + w['EV_SENS']:>+11.6f} {w['EV_SENS']:>+10.6f}")
    pr = w["prediction"]
    print(f"pencil prediction (gap rule): earnings gap {pr['earnings_gap_years']:+.2f} mn-years, value gap {pr['value_gap_years']:+.2f} mn-years -> {pr['predicted_signs']}")
    print(f"computed signs {em}/EV_SENS: {w['signs']} | disagree in sign: {w['signs_disagree']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
