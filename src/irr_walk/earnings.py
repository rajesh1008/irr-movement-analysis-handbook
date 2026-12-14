"""Chapter 9: the earnings exposure engine (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

m(x) = NII_shock(x) - NII_base(x), reported under the neutral name EARN_SENS_12M: twelve months of net interest
income recalculated under a shock scenario and under the base scenario on identical positions, the same curve and the
same behavioural parameters. The engine computes both legs through one code path, line by line, so that a pair whose
two paths are identical returns exactly zero on every line, and so that a non-zero line can be traced to the dates on
which its rate is allowed to change.

Lines (one per position and kind):
- CLIENT: contractual interest inside the horizon. Fixed rates are contractual; floating periods whose fixing is known
  at the as-of date use the fixing, later periods the scenario forward; the demand deposit uses the Chapter 8
  administered-rate rule. Client rate on a floating loan = reference (fixing or forward) + contractual spread.
- HEDGE: the swap's legs (treasury unit).
- REPLACEMENT: principal paid inside the horizon, relent or re-raised like for like to the horizon end at the scenario
  forward plus the position's replacement spread (constant balance sheet).
- FTP_BU / FTP_TRS: both sides of each internal funds-transfer: the business unit pays transfer price on assets and
  receives it on liabilities; the treasury unit takes the other side. At a perimeter that contains both sides, and when
  both sides use the same amount, dates, day count and scenario, they cancel exactly.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from . import cash_flows as cf
from . import curves as cv
from . import behaviour as bh
from .close_calendar import Calendar

ROOT = Path(__file__).resolve().parents[2]


class EarningsError(ValueError):
    """The pair, state or perimeter is not well defined on the stated conventions."""


def _d(s):
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(s)


class Book:
    def __init__(self, folder, ftp_file="ftp.json"):
        self.folder = Path(folder)
        self.policy = json.loads((self.folder / "book_policy.json").read_text(encoding="utf-8"))
        self.ftp = json.loads((self.folder / ftp_file).read_text(encoding="utf-8"))
        self.ftp_file = ftp_file
        self.commercial = json.loads((self.folder / "commercial_book.json").read_text(encoding="utf-8"))["positions"]
        for p in self.commercial:
            for k in ("start", "maturity"):
                p[k] = _d(p[k])
        self.pairs = {p["pair_id"]: p for p in json.loads((self.folder / "scenario_pairs.json").read_text(encoding="utf-8"))["pairs"]}
        d6, d7, d8 = self.folder / ".." / "ch06", self.folder / ".." / "ch07", self.folder / ".." / "ch08"
        self.pf = cf.load_portfolio(d6)
        self.events = cf.load_events(d6 / "events.csv", self.pf)
        self.cal = self.pf["calendar"]
        self.quotes = cv.load_quotes(d7 / "curve_quotes.csv")
        self.scen = {**cv.load_scenarios(d7 / "scenarios.json"), **cv.load_scenarios(self.folder / "scenarios.json")}
        self.register = bh.load_register(d8 / "parameters.csv")
        self.units = self.policy["units"]
        self.spread = {k: float(v) for k, v in self.policy["replacement_spread"].items()}

    def curve(self, curve_id, scenario_id):
        if scenario_id not in self.scen:
            raise EarningsError(f"no scenario {scenario_id}")
        return cv.build(self.quotes, curve_id, self.cal).shifted(self.scen[scenario_id])

    def params(self, params_date, beta=None):
        p = bh.deposit_params(self.register, _d(params_date))
        if beta is not None:
            p = {**p, "beta": float(beta), "versions": p["versions"] + f" (beta overridden to {beta})"}
        return p


# ------------------------------------------------------------------ one leg of a pair

def _seg(line, s, e, amount, rate, notional, basis_days):
    line["segments"].append({"start": s, "end": e, "amount": amount, "rate": rate, "notional": notional, "days": (e - s).days, "basis": basis_days})


def _ftp_rate(rule, ref_rate, curve_fwd):
    if rule["type"] == "fixed":
        return float(rule["rate"])
    return (ref_rate if ref_rate is not None else curve_fwd) + float(rule["premium"])


def income(book: Book, as_of, curve, base_curve, params, ftp_curve=None) -> dict:
    """Every income line for one scenario leg. `curve` is the leg's (possibly shocked) curve; `base_curve` anchors the
    administered deposit rate; `ftp_curve` (default: `curve`) is the curve the treasury side reads for floating
    transfers (a blind treasury reads the base curve)."""
    as_of = _d(as_of)
    if curve.curve_date > as_of:
        raise EarningsError(f"infeasible state: curve {curve.curve_id.split('+')[0]} dated {curve.curve_date} is after the positions' as-of date {as_of}")
    H = cf.add_months(as_of, 12, False)
    ftp_curve = ftp_curve or curve
    trs_basis = 360.0 if book.ftp["treasury_basis"] == "ACT/360" else 365.0
    lines = {}

    def line(lid, unit, pid, kind, transfer=None):
        if lid not in lines:
            lines[lid] = {"line_id": lid, "unit": unit, "position_id": pid, "kind": kind, "transfer_id": transfer, "segments": []}
        return lines[lid]

    def ftp_pair(pid, side_sign, s, e, notional, frac, ftp_r_bu, ftp_r_trs, tag, basis_days=365.0):
        """frac: year fraction of the client segment on its own basis (used by the business-unit side)."""
        tid = f"FTP:{pid}:{tag}"
        bu = line(tid + ":BU", book.units[pid], pid, "FTP_BU", tid)
        tr = line(tid + ":TRS", book.ftp["treasury_unit"], pid, "FTP_TRS", tid)
        a_bu = -side_sign * notional * ftp_r_bu * frac
        trs_frac = frac if book.ftp["treasury_basis"] == "same" else (e - s).days / trs_basis
        a_tr = side_sign * notional * ftp_r_trs * trs_frac
        _seg(bu, s, e, a_bu, ftp_r_bu, notional, basis_days)
        _seg(tr, s, e, a_tr, ftp_r_trs, notional, trs_basis)

    tape = cf.tape(book.pf, as_of, book.events)
    for f in tape:
        pid = f["position_id"]
        unit = book.units[pid]
        sign = 1.0 if f["amount"] > 0 else -1.0
        if f["flow_type"] == "ON_DEMAND":
            bal = float(f["balance"])
            r0 = float(cf.pos(book.pf, pid)["rate"])
            path = bh.deposit_rates(r0, params["beta"], params["lag"], params["floor"], base_curve, curve, as_of)
            ftp_path = bh.deposit_rates(r0, params["beta"], params["lag"], params["floor"], base_curve, ftp_curve, as_of)
            ln = line(f"{pid}:CLIENT", unit, pid, "CLIENT")
            rule = book.ftp["rules"][pid]
            for p, q in zip(path, ftp_path):
                frac = (p["end"] - p["start"]).days / 365.0
                _seg(ln, p["start"], p["end"], -bal * p["rate"] * frac, p["rate"], bal, 365.0)
                ftp_pair(pid, -1.0, p["start"], p["end"], bal, frac, _ftp_rate(rule, None, p["driver"]), _ftp_rate(rule, None, q["driver"]), f"{p['start']}")
            continue
        if f["leg"] == "PRIN":
            if f["flow_type"] in ("SCHEDULED", "MATURITY") and as_of < f["pay_date"] < H:
                amt = abs(float(f["amount"]))
                fwd = curve.forward(f["pay_date"], H)
                frac = (H - f["pay_date"]).days / 365.0
                r = fwd + book.spread[pid]
                ln = line(f"{pid}:REPLACEMENT", unit, pid, "REPLACEMENT")
                _seg(ln, f["pay_date"], H, sign * amt * r * frac, r, amt, 365.0)
                if pid in book.ftp["rules"]:
                    trs_fwd = ftp_curve.forward(f["pay_date"], H)
                    prem = float(book.ftp["replacement"]["premium"])
                    ftp_pair(pid, sign, f["pay_date"], H, amt, frac, fwd + prem, trs_fwd + prem, f"R{f['pay_date']}")
            continue
        # interest rows
        s = f["accrual_start"] or cf.add_months(f["unadjusted"], -1, False)
        e = f["accrual_end"] or f["unadjusted"]
        os_, oe = max(s, as_of), min(e, H)
        if oe <= os_:
            continue
        share = (oe - os_).days / (e - s).days
        full = (1.0 / 12.0) if f["accrual_start"] is None else (e - s).days / 365.0
        bal = float(f["balance"])
        if f["leg"] == "FLT" and f["status"] == "PROJECTED":
            if s <= as_of:
                raise EarningsError(f"{f['key']}: projected period started on or before the as-of date")
            r = curve.forward(s, e)
            r_trs = None
        else:
            r = float(f["rate"])
        kind = "HEDGE" if pid.startswith("HG") else "CLIENT"
        ln = line(f"{pid}:{kind}:{f['leg']}" if kind == "HEDGE" else f"{pid}:CLIENT", unit, pid, kind)
        _seg(ln, os_, oe, sign * bal * r * full * share, r, bal, 365.0)
        if kind == "CLIENT" and pid in book.ftp["rules"]:
            rule = book.ftp["rules"][pid]
            if rule["type"] != "fixed":
                raise EarningsError(f"{pid}: floating transfer price on a fixed-rate tape row is not defined")
            ftp_pair(pid, sign, os_, oe, bal, full * share, float(rule["rate"]), float(rule["rate"]), f"{f['unadjusted']}")
    # commercial floating loans
    for p in book.commercial:
        pid, unit = p["position_id"], book.units[p["position_id"]]
        k, prev = 0, p["start"]
        rule = book.ftp["rules"][pid]
        while True:
            k += 1
            unadj = cf.add_months(p["start"], 3 * k, False)
            end = cf.adjust(book.cal, min(unadj, p["maturity"]), p["bdc"])
            s, e = prev, end
            prev = end
            if s >= H:
                break
            if e > as_of:
                fixing = p["fixings"].get(s.isoformat()) if s <= as_of else None
                if s <= as_of and fixing is None:
                    raise EarningsError(f"{pid}: no fixing recorded for the period starting {s}")
                ref = float(fixing) if fixing is not None else curve.forward(s, e)
                ref_trs = float(fixing) if fixing is not None else ftp_curve.forward(s, e)
                os_, oe = max(s, as_of), min(e, H)
                frac = (oe - os_).days / 365.0
                bal = float(p["principal"])
                cl = line(f"{pid}:CLIENT", unit, pid, "CLIENT")
                _seg(cl, os_, oe, bal * (ref + float(p["spread"])) * frac, ref + float(p["spread"]), bal, 365.0)
                cl["segments"][-1]["reference"] = ref
                ftp_pair(pid, 1.0, os_, oe, bal, frac, ref + float(rule["premium"]), ref_trs + float(rule["premium"]), f"{s}")
            if end >= p["maturity"] or end >= H and e > H:
                break
    for ln in lines.values():
        ln["total"] = sum(sg["amount"] for sg in ln["segments"])
    return {"as_of": as_of, "horizon_end": H, "lines": lines}


# ------------------------------------------------------------------ pairs

def run_pair(book: Book, pair_id: str, beta=None, as_of=None, curve_id=None, params_date=None, perimeter=None) -> dict:
    if pair_id not in book.pairs:
        raise EarningsError(f"no scenario pair {pair_id}")
    p = book.pairs[pair_id]
    for k in ("as_of", "curve", "params_date", "positions"):
        if f"shock_{k}" in p and p[f"shock_{k}"] != p.get(k):
            raise EarningsError(f"{pair_id}: the shock leg's {k} ({p[f'shock_{k}']}) differs from the pair's ({p.get(k)}); "
                                "a scenario pair may differ only in its scenario")
    as_of, curve_id, params_date = _d(as_of or p["as_of"]), curve_id or p["curve"], params_date or p["params_date"]
    params = book.params(params_date, beta)
    cb, cs = book.curve(curve_id, p["base"]), book.curve(curve_id, p["shock"])
    blind = book.ftp["treasury_scenario"] == "base"
    lb = income(book, as_of, cb, cb, params, cb)
    ls = income(book, as_of, cs, cb, params, cb if blind else cs)
    if set(lb["lines"]) != set(ls["lines"]):
        raise EarningsError("base and shock legs produced different line sets")  # pragma: no cover
    rows = []
    for lid in sorted(lb["lines"]):
        a, b = lb["lines"][lid], ls["lines"][lid]
        first = next((sa["start"] for sa, sb in zip(a["segments"], b["segments"]) if sa["amount"] != sb["amount"]), None)
        rows.append({**{k: a[k] for k in ("line_id", "unit", "position_id", "kind", "transfer_id")}, "base": a["total"], "shock": b["total"],
                     "delta": b["total"] - a["total"], "first_change": first, "seg_base": a["segments"], "seg_shock": b["segments"]})
    units = sorted({r["unit"] for r in rows})
    per = perimeter or units
    unknown = set(per) - set(units)
    if unknown:
        raise EarningsError(f"unknown unit(s) in perimeter: {sorted(unknown)}")
    return {"pair": p, "as_of": as_of, "horizon_end": lb["horizon_end"], "curve": curve_id, "params": params, "rows": rows,
            "perimeter": list(per), "consolidation": consolidate(rows, per)}


def consolidate(rows, perimeter) -> dict:
    """Totals inside a perimeter, and the state of every internal transfer: cancelled (both sides inside and equal and
    opposite on both legs), outside (one side outside the perimeter: stays in the perimeter's income by design) or
    NON-CANCELLING (both sides inside but they do not net: an error)."""
    inside = [r for r in rows if r["unit"] in perimeter]
    tids = sorted({r["transfer_id"] for r in rows if r["transfer_id"]})
    state, broken = {}, []
    for t in tids:
        legs = [r for r in rows if r["transfer_id"] == t]
        ins = [r for r in legs if r["unit"] in perimeter]
        if len(ins) < 2:
            state[t] = "outside" if ins else "absent"
            continue
        nb, ns = sum(r["base"] for r in ins), sum(r["shock"] for r in ins)
        if abs(nb) > 1e-9 or abs(ns) > 1e-9:
            state[t] = "NON-CANCELLING"
            broken.append({"transfer_id": t, "net_base": nb, "net_shock": ns, "net_delta": ns - nb})
        else:
            state[t] = "cancelled"
    tot = lambda k: sum(r[k] for r in inside)
    return {"base": tot("base"), "shock": tot("shock"), "delta": tot("delta"), "states": state, "broken": broken,
            "external_delta": sum(r["delta"] for r in inside if not r["transfer_id"]),
            "internal_delta": sum(r["delta"] for r in inside if r["transfer_id"])}


def monthly_profile(res) -> list[tuple]:
    """Allocate every line's base and shock segments to monthly buckets from the as-of date, pro rata by days."""
    per = bh.monthly_periods(res["as_of"], 12)
    out = []
    for s, e in per:
        b = sh = 0.0
        for r in res["rows"]:
            if r["unit"] not in res["perimeter"]:
                continue
            for key, acc in (("seg_base", "b"), ("seg_shock", "s")):
                for sg in r[key]:
                    ov = (min(e, sg["end"]) - max(s, sg["start"])).days
                    if ov > 0 and sg["days"] > 0:
                        v = sg["amount"] * ov / sg["days"]
                        if acc == "b":
                            b += v
                        else:
                            sh += v
        out.append((s, e, b, sh, sh - b))
    return out


def gap_table(book: Book, res, shock_bp: float) -> list[dict]:
    """Rival method: repricing gap. Each rate-sensitive amount reprices once, at a date, by beta x shock, and earns the
    change for the rest of the horizon: delta ~ sign x amount x beta x shock x (H - t) / 365."""
    H, out, sh = res["horizon_end"], [], shock_bp / 10000.0
    lag = res["params"]["lag"]
    for r in res["rows"]:
        if r["kind"] in ("FTP_BU", "FTP_TRS"):
            continue
        if r["kind"] == "CLIENT" and r["position_id"] == "DP-0002":
            sb = r["seg_base"][0]
            t = cf.add_months(res["as_of"], lag, False)
            out.append({"line_id": r["line_id"], "amount": sb["notional"], "sign": -1.0, "beta": res["params"]["beta"], "reprice": t,
                        "approx": -sb["notional"] * res["params"]["beta"] * sh * (H - t).days / 365.0, "engine": r["delta"]})
            continue
        for sb, ss in zip(r["seg_base"], r["seg_shock"]):
            if sb["amount"] == ss["amount"]:
                continue
            sign = 1.0 if sb["amount"] > 0 or (r["kind"] == "HEDGE" and "FLT" in r["line_id"]) else -1.0
            if r["kind"] == "REPLACEMENT" and r["position_id"].startswith("DP"):
                sign = -1.0
            out.append({"line_id": r["line_id"], "amount": sb["notional"], "sign": sign, "beta": 1.0, "reprice": sb["start"],
                        "approx": sign * sb["notional"] * sh * (sb["end"] - sb["start"]).days / 365.0, "engine": ss["amount"] - sb["amount"]})
    return out


# ------------------------------------------------------------------ the formal model: factor switching

def m_of(book: Book, state: dict, pair_id: str) -> float:
    res = run_pair(book, pair_id, as_of=state["as_of"], curve_id=state["curve"], params_date=state["params_date"])
    return res["consolidation"]["delta"]


def chain(book: Book, order: str, x0=None, x1=None, pair_id=None) -> dict:
    ch = book.policy["chain"]
    x0, x1, pair_id = x0 or ch["x0"], x1 or ch["x1"], pair_id or ch["pair"]
    key = {"P": ("as_of",), "C": ("curve",), "M": ("params_date",)}
    if sorted(order) != sorted(key) and not set(order) <= set(key):
        raise EarningsError(f"unknown factor in order {order}")
    state, steps = dict(x0), []
    m_prev = m_of(book, state, pair_id)
    start = m_prev
    for fct in order:
        for k in key[fct]:
            state[k] = x1[k]
        m_new = m_of(book, state, pair_id)
        steps.append({"factor": fct, "state": dict(state), "m": m_new, "contribution": m_new - m_prev})
        m_prev = m_new
    return {"order": order, "m0": start, "steps": steps, "m_end": m_prev, "state_end": state}


# ------------------------------------------------------------------ CLI

def _fmt(x):
    return f"{x:+,.2f}"


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk earnings", description="Chapter 9: earnings exposure engine (EARN_SENS_12M)")
    ap.add_argument("folder", help="folder with book_policy.json, scenario_pairs.json, ftp.json, commercial_book.json")
    ap.add_argument("--pair", default="PAIR-PAR-UP-200", help="scenario pair id")
    ap.add_argument("--lines", action="store_true", help="every line, base, shock, delta and first date of change")
    ap.add_argument("--units", action="store_true", help="income by unit and the group, with internal transfers")
    ap.add_argument("--perimeter", metavar="U1,U2", help="units in the perimeter (default: all)")
    ap.add_argument("--ftp", default="ftp.json", help="FTP rules file inside FOLDER")
    ap.add_argument("--profile", action="store_true", help="monthly profile of base, shock and delta")
    ap.add_argument("--gap", action="store_true", help="repricing-gap approximation beside the engine (parallel pairs)")
    ap.add_argument("--beta", type=float, help="override the deposit beta (lag and floor as resolved)")
    ap.add_argument("--chain", metavar="ORDER", help="factor-switching chain, e.g. PCM (P positions, C curve, M parameters)")
    ap.add_argument("--as-of", dest="as_of", help="override the pair's as-of date")
    ap.add_argument("--curve", help="override the pair's curve id")
    a = ap.parse_args(argv)
    try:
        book = Book(a.folder, a.ftp)
        if a.chain:
            c = chain(book, a.chain)
            print(f"m(x) = NII_shock(x) - NII_base(x) on {book.policy['chain']['pair']}; x0 {book.policy['chain']['x0']}; order {a.chain}")
            print(f"  m(x0) {c['m0']:,.2f}")
            for s in c["steps"]:
                print(f"  switch {s['factor']} -> m {s['m']:,.2f}  contribution {_fmt(s['contribution'])}")
            tot = sum(s["contribution"] for s in c["steps"])
            print(f"  sum of contributions {_fmt(tot)} = m(end) - m(x0) = {_fmt(c['m_end'] - c['m0'])}; end state {c['state_end']}")
            return 0
        per = a.perimeter.split(",") if a.perimeter else None
        res = run_pair(book, a.pair, beta=a.beta, as_of=a.as_of, curve_id=a.curve, perimeter=per)
        p, con = res["pair"], res["consolidation"]
        print(f"{p['pair_id']}: base {p['base']} vs shock {p['shock']}; as of {res['as_of']}, horizon to {res['horizon_end']}, curve {res['curve']}; "
              f"parameters {res['params']['versions']} (beta {res['params']['beta']}, lag {res['params']['lag']}); FTP {book.ftp_file}")
        if a.lines:
            agg = {}
            for r in res["rows"]:
                if r["unit"] not in res["perimeter"]:
                    continue
                if r["transfer_id"]:
                    k = f"FTP {r['position_id']} {r['kind'][4:]} ({r['unit']} side)"
                    g = agg.setdefault(k, {"line_id": k, "unit": r["unit"], "base": 0.0, "shock": 0.0, "delta": 0.0, "first_change": None, "n": 0})
                    g["base"] += r["base"]; g["shock"] += r["shock"]; g["delta"] += r["delta"]; g["n"] += 1
                    if r["first_change"] and (g["first_change"] is None or r["first_change"] < g["first_change"]):
                        g["first_change"] = r["first_change"]
                    continue
                agg[r["line_id"]] = r
            for r in agg.values():
                if True:
                    print(f"  {r['line_id']:<34} {r['unit']:<10} base {r['base']:>13,.2f} shock {r['shock']:>13,.2f} delta {_fmt(r['delta']):>12}  first change {r['first_change'] or '-'}")
        if a.units:
            for u in sorted({r['unit'] for r in res['rows']}):
                rs_ = [r for r in res["rows"] if r["unit"] == u]
                ext = sum(r["delta"] for r in rs_ if not r["transfer_id"])
                inn = sum(r["delta"] for r in rs_ if r["transfer_id"])
                print(f"  unit {u:<10} base {sum(r['base'] for r in rs_):>12,.2f} shock {sum(r['shock'] for r in rs_):>12,.2f} "
                      f"delta {_fmt(sum(r['delta'] for r in rs_)):>11} (external {_fmt(ext)}, internal transfers {_fmt(inn)})")
            n = {}
            for t, s in con["states"].items():
                n[s] = n.get(s, 0) + 1
            print(f"  internal transfers in perimeter {','.join(res['perimeter'])}: " + ", ".join(f"{v} {k}" for k, v in sorted(n.items())))
        if a.profile:
            for s, e, b, sh, d in monthly_profile(res):
                print(f"  {s} .. {e}  base {b:>11,.2f}  shock {sh:>11,.2f}  delta {_fmt(d):>10}")
        if a.gap:
            g = gap_table(book, res, float(book.scen[p["shock"]].get("parallel_bp", 0)))
            for x in g:
                print(f"  {x['line_id']:<26} reprices {x['reprice']}  amount {x['amount']:>12,.2f} x beta {x['beta']:.2f}  gap approx {_fmt(x['approx']):>10}  engine {_fmt(x['engine']):>10}")
            print(f"  gap approximation total {_fmt(sum(x['approx'] for x in g))}; engine total {_fmt(con['delta'])}")
        exact = all(r["delta"] == 0.0 for r in res["rows"])
        print(f"perimeter {','.join(res['perimeter'])}: NII base {con['base']:,.2f}; shock {con['shock']:,.2f}; EARN_SENS_12M {_fmt(con['delta'])}"
              + ("; every line exactly zero" if exact else ""))
        if con["broken"]:
            for b in con["broken"][:6]:
                print(f"  NON-CANCELLING {b['transfer_id']}: net base {b['net_base']:+.6f}, net shock {b['net_shock']:+.6f}")
            print(f"FAIL: {len(con['broken'])} internal transfers do not cancel inside the perimeter; net effect on EARN_SENS_12M {_fmt(sum(b['net_delta'] for b in con['broken']))}, "
                  f"on base NII {_fmt(sum(b['net_base'] for b in con['broken']))}")
            return 2
        return 0
    except (EarningsError, bh.BehaviourError, cv.CurveError) as e:
        print(f"REJECTED: {e}")
        return 2
