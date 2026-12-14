"""Chapter 10: economic value sensitivity (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

EV_SENS = V(shock) - V(base), where V is the present value at the as-of date of every remaining receipt less every
remaining payment, discounted on the leg's curve with ACT/365F discount factors. No flow is dropped for lying beyond the
earnings horizon; that is what separates this measure from EARN_SENS_12M.

Three calculations answer three different questions for one scenario:
- discount-only bump: base cash flows, shocked discount factors (what is a fixed stream worth if only the market's price
  of time moves?);
- cash-flow change: shocked cash flows (floating projections and behavioural cash flows re-derived), base discount
  factors;
- full reprice: shocked cash flows and shocked discount factors (the measure itself).
The two orders of the first two steps differ by an interaction term, which the decomposition reports explicitly.

Behaviour-dependent cash flows: DP-0002 as a behavioural run-off with an administered rate (Chapter 8 rule extended to
60 months) and LN-0002 with the candidate prepayment parameters of Chapter 8 (cpr = clamp(base + slope x incentive)).
"""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal as D
from pathlib import Path

from . import behaviour as bh
from . import cash_flows as cf
from . import curves as cv


class ValueError_(ValueError):
    """The state, convention or request is not well defined for a value calculation."""


def _d(s):
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(s)


class Book:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.policy = json.loads((self.folder / "value_policy.json").read_text(encoding="utf-8"))
        d6, d7, d8, d9 = (self.folder / ".." / f"ch0{n}" for n in (6, 7, 8, 9))
        self.pf = cf.load_portfolio(d6)
        self.events = cf.load_events(d6 / "events.csv", self.pf)
        self.cal = self.pf["calendar"]
        self.quotes = cv.load_quotes(d7 / "curve_quotes.csv")
        self.scen = {**cv.load_scenarios(d7 / "scenarios.json"), **cv.load_scenarios(d9 / "scenarios.json")}
        self.register = bh.load_register(d8 / "parameters.csv")
        self.loan = json.loads((d9 / "commercial_book.json").read_text(encoding="utf-8"))["positions"][0]
        self.notes = json.loads((self.folder / "instruments.json").read_text(encoding="utf-8"))["positions"]
        self.as_of = _d(self.policy["as_of"])
        self.horizon_end = cf.add_months(self.as_of, self.policy["earnings_horizon_months"], False)

    def curve(self, scenario_id="SCN-BASE", curve_id=None):
        scen = self.scen.get(scenario_id)
        if scen is None:
            raise ValueError_(f"no scenario {scenario_id}")
        c = cv.build(self.quotes, curve_id or self.policy["curve"], self.cal)
        return c.shifted(scen)

    def params(self):
        return bh.deposit_params(self.register, _d(self.policy["params_date"]))

    def candidate(self, param_id):
        v = self.policy["mortgage_behaviour"]["version"]
        rows = [r for r in self.register if r["param_id"] == param_id and r["version"] == v]
        if not rows:
            raise ValueError_(f"no version {v} of {param_id} in the register")
        return float(rows[0]["value"])


def pillar_scenario(tenor_bp: dict) -> dict:
    return {"scenario_id": "SCN-KEY-" + "-".join(f"{k}{v:+g}" for k, v in tenor_bp.items()), "kind": "shaped",
            "pillar_bp": {t: float(tenor_bp.get(t, 0.0)) for t in ("ON", "1M", "3M", "6M", "12M", "2Y", "3Y", "5Y", "7Y", "10Y")}}


# ------------------------------------------------------------------ cash flows

def _row(pid, kind, pay, amount, status="CONTRACTUAL", leg=""):
    return {"position_id": pid, "kind": kind, "pay_date": pay, "amount": float(amount), "status": status, "leg": leg}


def loan_flows(book: Book, proj: cv.Curve, as_of=None) -> list[dict]:
    """LN-0005: floating loan, reference fixing plus spread; periods that start on or before the as-of date use their
    fixing, later ones the projection curve's forward; principal at maturity."""
    as_of = as_of or book.as_of
    p = book.loan
    start, mat = _d(p["start"]), _d(p["maturity"])
    out, prev, k = [], start, 0
    while True:
        k += 1
        end = cf.adjust(book.cal, min(cf.add_months(start, 3 * k, False), mat), p["bdc"])
        s, e, prev = prev, end, end
        if e > as_of:
            fx = p["fixings"].get(s.isoformat()) if s <= as_of else None
            if s <= as_of and fx is None:
                raise ValueError_(f"LN-0005: no fixing recorded for the period starting {s}")
            ref = float(fx) if fx is not None else proj.forward(s, e)
            status = "FIXED" if fx is not None else "PROJECTED"
            out.append(_row("LN-0005", "INT", e, float(p["principal"]) * (ref + float(p["spread"])) * (e - s).days / 365.0, status, "FLT"))
        if e >= mat:
            break
    out.append(_row("LN-0005", "PRIN", cf.adjust(book.cal, mat, p["bdc"]), float(p["principal"])))
    return out


def note_flows(book: Book) -> list[dict]:
    out = []
    for n in book.notes:
        s, m = _d(n["start"]), _d(n["maturity"])
        pay = cf.adjust(book.cal, m, n["bdc"])
        out.append(_row(n["position_id"], "INT", pay, float(n["principal"]) * float(n["rate"]) * (m - s).days / 365.0))
        out.append(_row(n["position_id"], "PRIN", pay, float(n["principal"])))
    return out


def deposit_flows(book: Book, proj: cv.Curve, base: cv.Curve, bal: float, beta=None) -> list[dict]:
    """DP-0002 as a behavioural run-off: monthly balance (1 - runoff)^j, interest at the administered rate on the
    projection curve (anchored on the base curve), paid at each month end; the remainder at the end of the life."""
    pol = book.policy["deposit_behaviour"]
    prm = book.params()
    if beta is not None:
        prm = {**prm, "beta": float(beta)}
    r0 = float(cf.pos(book.pf, pol["position"])["rate"])
    life, run = int(pol["life_months"]), float(pol["monthly_runoff"])
    path = bh.deposit_rates(r0, prm["beta"], prm["lag"], prm["floor"], base, proj, book.as_of, life)
    out, b = [], bal
    for j, seg in enumerate(path):
        days = (seg["end"] - seg["start"]).days
        pay = cf.adjust(book.cal, seg["end"], "following")
        out.append(_row(pol["position"], "INT", pay, -b * seg["rate"] * days / 365.0, "BEHAVIOURAL", "ADMIN"))
        last = j == life - 1
        out.append(_row(pol["position"], "PRIN", pay, -(b if last else b * run), "BEHAVIOURAL"))
        b = b * (1.0 - run)
    return out


def mortgage_cpr(book: Book, curve: cv.Curve) -> dict:
    pol = book.policy["mortgage_behaviour"]
    base_cpr, slope = book.candidate(pol["cpr_param"]), book.candidate(pol["slope_param"])
    contract = float(cf.pos(book.pf, pol["position"])["rate"])
    refi = curve.zero(curve.t_of(next(p[1] for p in curve.pillars if p[0] == pol["refinancing_tenor"]))) + float(pol["refinancing_margin"])
    cpr = bh.cpr_incentive(base_cpr, slope, contract, refi, pol["cap"])
    return {"base_cpr": base_cpr, "slope": slope, "contract": contract, "refi": refi, "cpr": cpr}


def mortgage_flows(book: Book, curve: cv.Curve, bal) -> tuple[list[dict], dict]:
    pol = book.policy["mortgage_behaviour"]
    info = mortgage_cpr(book, curve)
    rows = bh.mortgage_projection(bal, cf.pos(book.pf, pol["position"])["rate"], int(pol["remaining"]), _d(pol["first_due"]), int(pol["remaining"]),
                                  info["cpr"], book.cal)
    out = []
    for r in rows:
        out.append(_row(pol["position"], "INT", r["pay"], float(r["interest"]), "BEHAVIOURAL"))
        out.append(_row(pol["position"], "PRIN", r["pay"], float(r["scheduled"] + r["prepay"]), "BEHAVIOURAL"))
    return out, info


def flows(book: Book, proj: cv.Curve, base: cv.Curve, behavioural=False, include=None, beta=None, as_of=None) -> list[dict]:
    """Every remaining flow at the as-of date. Floating flows are projected on `proj`; with behavioural=True the two
    behaviour-dependent positions use their behavioural flows derived on `proj` (anchored on `base`)."""
    as_of = as_of or book.as_of
    if proj.curve_date > as_of or base.curve_date > as_of:
        raise ValueError_(f"infeasible state: curve dated {max(proj.curve_date, base.curve_date)} is after the as-of date {as_of}")
    tape = cf.tape(book.pf, as_of, book.events)
    rows = cv.project_floating(tape, proj, {})
    out = []
    dep, mtg = book.policy["deposit_behaviour"]["position"], book.policy["mortgage_behaviour"]["position"]
    for r in rows:
        pid = r["position_id"]
        if behavioural and pid in (dep, mtg):
            continue
        kind = "PRIN" if r["leg"] == "PRIN" else "INT"
        status = "BEHAVIOURAL" if False else r["status"]
        out.append(_row(pid, kind, r["pay_date"], r["amount_float"], status, r["leg"]))
    if behavioural:
        bal_d = float(cf.balance_at(book.pf, dep, as_of, book.events))
        out += deposit_flows(book, proj, base, bal_d, beta)
        bal_m = cf.balance_at(book.pf, mtg, as_of, book.events)
        out += mortgage_flows(book, proj, bal_m)[0]
    out += loan_flows(book, proj, as_of) + note_flows(book)
    if include is not None:
        out = [r for r in out if r["position_id"] in include]
    return sorted(out, key=lambda r: (r["position_id"], r["pay_date"], r["kind"]))


# ------------------------------------------------------------------ valuation and decomposition

def pv(rows, disc: cv.Curve, as_of=None) -> float:
    as_of = as_of or disc.curve_date
    return sum(r["amount"] * disc.df_on(r["pay_date"]) for r in rows if r["pay_date"] > as_of)


def pv_by_position(rows, disc) -> dict:
    out = {}
    for r in rows:
        out[r["position_id"]] = out.get(r["position_id"], 0.0) + r["amount"] * disc.df_on(r["pay_date"])
    return out


def sensitivity(book: Book, scenario_id: str, behavioural=False, include=None, beta=None, base_id="SCN-BASE") -> dict:
    """Value under the base scenario, the discount-only bump, the cash-flow change (both orders) and the full reprice."""
    cb, cs = book.curve(base_id), book.curve(scenario_id)
    fb = flows(book, cb, cb, behavioural, include, beta)
    fs = flows(book, cs, cb, behavioural, include, beta)
    v0, v_disc, v_cf, v_full = pv(fb, cb), pv(fb, cs), pv(fs, cb), pv(fs, cs)
    pb0, pdisc, pcf, pfull = pv_by_position(fb, cb), pv_by_position(fb, cs), pv_by_position(fs, cb), pv_by_position(fs, cs)
    ids = sorted(set(pb0) | set(pfull))
    rows = [{"position_id": i, "base": pb0.get(i, 0.0), "discount_only": pdisc.get(i, 0.0) - pb0.get(i, 0.0),
             "cash_flow_first": pcf.get(i, 0.0) - pb0.get(i, 0.0), "full": pfull.get(i, 0.0) - pb0.get(i, 0.0)} for i in ids]
    return {"scenario": scenario_id, "behavioural": behavioural, "base": v0, "ev_sens": v_full - v0,
            "discount_only": v_disc - v0, "cash_flow_after_discount": v_full - v_disc,
            "cash_flow_first": v_cf - v0, "discount_after_cash_flow": v_full - v_cf,
            "interaction": (v_full - v_disc) - (v_cf - v0), "rows": rows, "flows_base": fb, "flows_shock": fs}


def horizon_split(book: Book, rows, disc) -> dict:
    inside = sum(r["amount"] * disc.df_on(r["pay_date"]) for r in rows if book.as_of < r["pay_date"] <= book.horizon_end)
    after = sum(r["amount"] * disc.df_on(r["pay_date"]) for r in rows if r["pay_date"] > book.horizon_end)
    return {"inside": inside, "after": after, "total": inside + after}


def note_earnings(book: Book, curve_base, curve_shock) -> dict:
    """Twelve-month income accrual of the capitalising notes: fixed rate, so identical on any curve."""
    out = {}
    for n in book.notes:
        acc = float(n["principal"]) * float(n["rate"]) * (book.horizon_end - book.as_of).days / 365.0
        out[n["position_id"]] = {"base": acc, "shock": acc, "delta": 0.0,
                                 "cash_inside_horizon": sum(r["amount"] for r in note_flows(book) if r["position_id"] == n["position_id"] and r["pay_date"] <= book.horizon_end)}
    return out


def curve_report(book: Book) -> str:
    c = book.curve()
    return f"{c.curve_id} dated {c.curve_date}, as-of {book.as_of}, earnings horizon end {book.horizon_end}"


# ------------------------------------------------------------------ CLI

def _f(x, w=14):
    return f"{x:>{w},.2f}"


def _sg(x, w=13):
    return f"{x:>+{w},.2f}"


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk value", description="Chapter 10: economic value sensitivity")
    ap.add_argument("folder")
    ap.add_argument("--schedule", action="store_true", help="PV schedule by position on the base curve")
    ap.add_argument("--rows", help="position id: row-level schedule with status, time, discount factor and present value")
    ap.add_argument("--limit", default="12", help="rows shown by --rows")
    ap.add_argument("--bridge", action="store_true", help="bridge from the Chapter 7 closing-tape value to this book's value")
    ap.add_argument("--scenario", help="scenario id: full reprice with per-position table")
    ap.add_argument("--decompose", help="scenario id: discount-only, cash-flow change and interaction")
    ap.add_argument("--behavioural", action="store_true", help="use behaviour-dependent cash flows for DP-0002 and LN-0002")
    ap.add_argument("--horizon", action="store_true", help="split of base value inside and after the earnings horizon")
    ap.add_argument("--separation", help="scenario id: earnings and value sensitivity of the Chapter 9 book and the note")
    ap.add_argument("--beta", type=float, help="override the deposit beta (behavioural runs)")
    ap.add_argument("--as-of", help="as-of date (default: policy)")
    ap.add_argument("--curve", help="curve id (default: policy)")
    ap.add_argument("--grid", help="comma list of parallel shifts in bp")
    ap.add_argument("--key-rate", action="store_true", help="shift one pillar at a time by 100 bp")
    ap.add_argument("--deposit", action="store_true", help="DP-0002 static versus behavioural value on the base curve")
    ap.add_argument("--mortgage", action="store_true", help="LN-0002 contractual versus candidate-prepayment value")
    ap.add_argument("--flat", help="flat annual rate for a flat-rate PV of the base flows")
    ap.add_argument("--only", help="comma list of position ids to include in --scenario, --decompose and --grid")
    ap.add_argument("--truncate", action="store_true", help="value of flows inside the horizon only, against the full value")
    a = ap.parse_args(argv)
    try:
        book = Book(a.folder)
        if a.as_of:
            book.as_of = _d(a.as_of)
            book.horizon_end = cf.add_months(book.as_of, 12, False)
        if a.curve:
            book.policy["curve"] = a.curve
        only = set(a.only.split(",")) if a.only else None
        cb = book.curve()
        if cb.curve_date > book.as_of:
            raise ValueError_(f"infeasible state: curve {cb.curve_id} dated {cb.curve_date} is after the as-of date {book.as_of}")
        print(f"Value book {book.policy['book_id']} | {curve_report(book)} | behavioural={a.behavioural}")
        rows = flows(book, cb, cb, a.behavioural, beta=a.beta)
        if a.schedule:
            pv_ = pv_by_position(rows, cb)
            print(f"{'position':<9} {'flows':>5} {'last pay':<11} {'undiscounted':>14} {'PV':>14}")
            for pid in sorted(pv_):
                rs = [r for r in rows if r["position_id"] == pid]
                print(f"{pid:<9} {len(rs):>5} {max(r['pay_date'] for r in rs)!s:<11} {_f(sum(r['amount'] for r in rs))} {_f(pv_[pid])}")
            print(f"{'BOOK':<9} {len(rows):>5} {'':<11} {_f(sum(r['amount'] for r in rows))} {_f(sum(pv_.values()))}")
        if a.rows:
            rs = [r for r in rows if r["position_id"] == a.rows]
            if not rs:
                raise ValueError_(f"no flows for position {a.rows}")
            print(f"{'pay date':<11} {'kind':<5} {'status':<12} {'amount':>13} {'t (yrs)':>8} {'df':>10} {'PV':>13}")
            for r in rs[:int(a.limit)]:
                t = (r["pay_date"] - book.as_of).days / 365.0
                d_ = cb.df_on(r["pay_date"])
                print(f"{r['pay_date']!s:<11} {r['kind']:<5} {r['status']:<12} {r['amount']:>13,.2f} {t:>8.4f} {d_:>10.6f} {r['amount'] * d_:>13,.2f}")
            print(f"{a.rows}: {len(rs)} flows, present value {sum(r['amount'] * cb.df_on(r['pay_date']) for r in rs):,.2f}")
        if a.bridge:
            ch6 = flows(book, cb, cb, False, include={"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001"})
            v6 = pv(ch6, cb)
            v5 = pv(flows(book, cb, cb, False, include={"LN-0005"}), cb)
            vn = pv(flows(book, cb, cb, False, include={"NT-0006"}), cb)
            print(f"Chapter 6 tape valued on the base curve (Chapter 7 closing-tape value) {_f(v6)}")
            print(f"+ LN-0005 floating loan (Chapter 9 commercial book)                  {_f(v5)}")
            print(f"+ NT-0006 capitalising note                                          {_f(vn)}")
            tot = pv(rows, cb)
            print(f"= book value                                                         {_f(tot)}  (difference to the sum above {tot - v6 - v5 - vn:+.6f})")
        if a.flat:
            r = float(a.flat)
            v = sum(x["amount"] * (1 + r) ** (-(x["pay_date"] - book.as_of).days / 365.0) for x in rows if x["pay_date"] > book.as_of)
            print(f"flat {r:.4%} value {_f(v)}; curve value {_f(pv(rows, cb))}; difference {_sg(v - pv(rows, cb))}")
        if a.horizon:
            hs = horizon_split(book, rows, cb)
            print(f"earnings horizon ends {book.horizon_end}: value of flows paid inside {_f(hs['inside'])}; after {_f(hs['after'])}; total {_f(hs['total'])}")
            for pid in sorted({r['position_id'] for r in rows}):
                h = horizon_split(book, [r for r in rows if r["position_id"] == pid], cb)
                print(f"  {pid:<8} inside {_f(h['inside'])} after {_f(h['after'])}  share after {h['after'] / h['total'] * 100 if h['total'] else 0:8.1f}%")
        if a.truncate:
            hs = horizon_split(book, rows, cb)
            print(f"truncated value (inside horizon only) {_f(hs['inside'])}; full value {_f(hs['total'])}; what truncation omits {_f(hs['after'])}")
            ok = [s for s in book.policy["scenarios"]]
            for sid in ok:
                cs = book.curve(sid)
                fs = flows(book, cs, cb, a.behavioural)
                t = horizon_split(book, fs, cs)["inside"] - horizon_split(book, rows, cb)["inside"]
                full = pv(fs, cs) - pv(rows, cb)
                print(f"  {sid:<17} truncated change {_sg(t)}   full EV_SENS {_sg(full)}")
        if a.scenario:
            r = sensitivity(book, a.scenario, a.behavioural, only, a.beta)
            print(f"{'position':<9} {'base value':>14} {'EV_SENS':>13}")
            for x in r["rows"]:
                print(f"{x['position_id']:<9} {_f(x['base'])} {_sg(x['full'])}")
            print(f"EV_SENS {a.scenario}{' (behavioural)' if a.behavioural else ''}: base value {_f(r['base'])}; shock value {_f(r['base'] + r['ev_sens'])}; change {_sg(r['ev_sens'])}")
        if a.decompose:
            r = sensitivity(book, a.decompose, a.behavioural, only, a.beta)
            print(f"{a.decompose}{' (behavioural)' if a.behavioural else ''}")
            print(f"  discount-only bump (base cash flows, shocked discount factors) {_sg(r['discount_only'])}")
            print(f"  then cash-flow change (re-projected and behavioural flows)      {_sg(r['cash_flow_after_discount'])}")
            print(f"  = full reprice EV_SENS                                          {_sg(r['ev_sens'])}")
            print(f"  other order: cash-flow change first {_sg(r['cash_flow_first'])}, then discounting {_sg(r['discount_after_cash_flow'])}")
            print(f"  interaction (the order dependence) {_sg(r['interaction'])}")
        if a.grid:
            print(f"{'shift bp':>8} {'EV_SENS':>13}")
            for g in a.grid.split(","):
                bp = float(g)
                book.scen[f"SCN-GRID-{g}"] = {"scenario_id": f"SCN-GRID-{g}", "kind": "parallel", "parallel_bp": bp}
                r = sensitivity(book, f"SCN-GRID-{g}", a.behavioural, only, a.beta)
                print(f"{bp:>+8.0f} {_sg(r['ev_sens'])}")
        if a.key_rate:
            tot = 0.0
            print(f"{'pillar':<6} {'EV_SENS for +100 bp at that pillar':>38}")
            for t in ("ON", "1M", "3M", "6M", "12M", "2Y", "3Y", "5Y", "7Y", "10Y"):
                sc = pillar_scenario({t: 100})
                book.scen[sc["scenario_id"]] = sc
                r = sensitivity(book, sc["scenario_id"], a.behavioural, beta=a.beta)
                tot += r["ev_sens"]
                print(f"{t:<6} {_sg(r['ev_sens'], 38)}")
            book.scen["SCN-PAR-UP-100"] = {"scenario_id": "SCN-PAR-UP-100", "kind": "parallel", "parallel_bp": 100}
            r = sensitivity(book, "SCN-PAR-UP-100", a.behavioural, beta=a.beta)
            print(f"sum of the ten pillar results {_sg(tot, 24)}; parallel +100 bp {_sg(r['ev_sens'], 24)}; difference {_sg(r['ev_sens'] - tot, 12)}")
        if a.deposit:
            dep = book.policy["deposit_behaviour"]["position"]
            bal = float(cf.balance_at(book.pf, dep, book.as_of, book.events))
            st = [x for x in flows(book, cb, cb, False) if x["position_id"] == dep]
            be = deposit_flows(book, cb, cb, bal, a.beta)
            print(f"{dep} balance {bal:,.2f}; contractual on-demand value {_f(pv(st, cb))}; behavioural value {_f(pv(be, cb))}; "
                  f"franchise (behavioural less contractual) {_sg(pv(be, cb) - pv(st, cb))}")
            ints = sum(x["amount"] for x in be if x["kind"] == "INT")
            print(f"  behavioural undiscounted interest over {len(be) // 2} months {_f(ints)}; monthly runoff {book.policy['deposit_behaviour']['monthly_runoff']}")
        if a.mortgage:
            mtg = book.policy["mortgage_behaviour"]["position"]
            bal = cf.balance_at(book.pf, mtg, book.as_of, book.events)
            st = [x for x in flows(book, cb, cb, False) if x["position_id"] == mtg]
            be, info = mortgage_flows(book, cb, bal)
            print(f"{mtg} balance {bal:,.2f}; contractual value {_f(pv(st, cb))}; candidate-prepayment value {_f(pv(be, cb))} at cpr {info['cpr']:.4%} "
                  f"(base {info['base_cpr']:.2%} + slope {info['slope']} x (contract {info['contract']:.4%} - refinancing {info['refi']:.4%}))")
        if a.separation:
            from . import earnings as er
            pair = "PAIR-" + a.separation.replace("SCN-", "")
            eb = er.Book(Path(a.folder) / ".." / "ch09")
            res = er.run_pair(eb, pair)
            ev = sensitivity(book, a.separation, False, include={"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001", "LN-0005"})
            by = {}
            for x in res["rows"]:
                if not x["transfer_id"]:
                    by[x["position_id"]] = by.get(x["position_id"], 0.0) + x["delta"]
            print(f"{'position':<9} {'EARN_SENS_12M':>14} {'EV_SENS':>14}")
            for x in ev["rows"]:
                print(f"{x['position_id']:<9} {_sg(by.get(x['position_id'], 0.0), 14)} {_sg(x['full'], 14)}")
            ne = note_earnings(book, None, None)
            nv = sensitivity(book, a.separation, False, include={"NT-0006"})
            for pid, v in ne.items():
                print(f"{pid:<9} {_sg(v['delta'], 14)} {_sg(nv['ev_sens'], 14)}   (accrual inside the horizon {v['base']:,.2f} on both paths; cash received inside the horizon {v['cash_inside_horizon']:,.2f})")
            print(f"book (ex {', '.join(ne)}): EARN_SENS_12M {_sg(res['consolidation']['delta'], 12)}; EV_SENS {_sg(ev['ev_sens'], 12)}; signs {'differ' if res['consolidation']['delta'] * ev['ev_sens'] < 0 else 'agree'}")
        return 0
    except (ValueError_, bh.BehaviourError, cv.CurveError, KeyError, ValueError) as e:
        print(f"REJECTED: {e}")
        return 2
