"""Chapter 8: behavioural assumptions (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Behavioural parameters turn administered or optional contracts into projected rates and cash flows. This module
keeps three things apart that are easily blurred: the observation (a history of a reference rate and of product
rates and balances), the parameter (a versioned, owned, dated number such as a deposit beta, a lag or a prepayment
rate) and the output the parameter feeds (a projected deposit-rate path, an interest amount, an earnings sensitivity
and a walk line).

Conventions (synthetic, stated so they can be challenged):
- Deposit beta over a window [t0, t1] = (product rate(t1) - product rate(t0)) / (reference rate(t1) - reference rate(t0)),
  computed exactly from the quoted percentages. Refused when the reference rate moved by less than the policy's
  minimum (25 bp): a ratio of two small numbers is not a measurement.
- Administered deposit rate in month k of a run: max(floor, r0 + beta x (driver(k - lag) - anchor)), where driver(k) is
  the one-month simple ACT/365F forward for month k on the run's (base or shocked) curve, anchor is the base curve's
  first one-month forward and driver before the run date equals the anchor.
- Monthly periods start on the run date: [run + k months, run + k + 1 months), unadjusted; interest ACT/365F;
  balances constant over the horizon. Amounts are floats, reported to cents.
- Prepayment: single monthly mortality SMM = 1 - (1 - CPR)^(1/12); prepayment = SMM x (balance - scheduled principal);
  the instalment is recast over the remaining term each month (the Chapter 6 rule for LN-0002).
- A parameter applies to a run when effective_from <= run date and known_at is before the run's cutoff; the latest
  such approved version wins.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

from .cash_flows import add_months, adjust, annuity, r2


class BehaviourError(ValueError):
    """The behavioural question is not well defined on the stated conventions."""


PRODUCTS = {"ia": "instant-access savings (DP-0002)", "nt": "95-day notice account (SEG-SAV-NT)"}


# ------------------------------------------------------------------ observations

def load_history(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        out.append({"date": dt.date.fromisoformat(r["obs_date"]), "ref": F(r["ref_rate"]), "ia": F(r["ia_rate"]),
                    "nt": F(r["nt_rate"]), "ia_bal": F(r["ia_balance"]), "nt_bal": F(r["nt_balance"])})
    ds = [r["date"] for r in out]
    if ds != sorted(ds) or len(ds) != len(set(ds)):
        raise BehaviourError("history dates must be unique and increasing")
    return out


def _obs(hist, d):
    d = d if isinstance(d, dt.date) else dt.date.fromisoformat(d)
    for r in hist:
        if r["date"] == d:
            return r
    raise BehaviourError(f"no observation dated {d}")


def beta_window(hist, product: str, start, end, min_bp: int = 25) -> dict:
    """Deposit beta as a ratio of changes over a stated window, exact in percentage points."""
    if product not in PRODUCTS:
        raise BehaviourError(f"unknown product {product}; choose one of {sorted(PRODUCTS)}")
    a, b = _obs(hist, start), _obs(hist, end)
    if not a["date"] < b["date"]:
        raise BehaviourError("window must run forwards in time")
    d_ref, d_prod = b["ref"] - a["ref"], b[product] - a[product]
    if abs(d_ref) * 100 < min_bp:
        raise BehaviourError(f"reference rate moved {float(d_ref) * 100:+.0f} bp over {a['date']}..{b['date']}, "
                             f"below the {min_bp} bp minimum: the ratio is not a measurement")
    return {"product": product, "start": a["date"], "end": b["date"], "d_ref": d_ref, "d_prod": d_prod, "beta": d_prod / d_ref}


def beta_table(hist, product, lengths=(3, 6, 12), min_bp=25) -> list[dict]:
    """Every window of the stated lengths (in observations) that the history supports."""
    out = []
    for n in lengths:
        for i in range(len(hist) - n):
            a, b = hist[i], hist[i + n]
            try:
                out.append({**beta_window(hist, product, a["date"], b["date"], min_bp), "months": n})
            except BehaviourError:
                out.append({"product": product, "start": a["date"], "end": b["date"], "months": n, "beta": None,
                            "d_ref": b["ref"] - a["ref"], "d_prod": b[product] - a[product]})
    return out


def mix_decomposition(hist, start, end) -> dict:
    """Split the change in a segment's balance-weighted rate into rate, mix and interaction, in two orders."""
    a, b = _obs(hist, start), _obs(hist, end)
    def w(r):
        tot = r["ia_bal"] + r["nt_bal"]
        return {"ia": r["ia_bal"] / tot, "nt": r["nt_bal"] / tot}
    wa, wb = w(a), w(b)
    avg = lambda ws, r: sum(ws[p] * r[p] for p in PRODUCTS)
    total = avg(wb, b) - avg(wa, a)
    rate_first = sum(wa[p] * (b[p] - a[p]) for p in PRODUCTS)      # rates switched at opening mix
    mix_second = sum((wb[p] - wa[p]) * b[p] for p in PRODUCTS)      # then mix switched at closing rates
    mix_first = sum((wb[p] - wa[p]) * a[p] for p in PRODUCTS)       # mix switched at opening rates
    rate_second = sum(wb[p] * (b[p] - a[p]) for p in PRODUCTS)      # then rates switched at closing mix
    inter = sum((wb[p] - wa[p]) * (b[p] - a[p]) for p in PRODUCTS)
    d_ref = b["ref"] - a["ref"]
    return {"start": a["date"], "end": b["date"], "weights_open": wa, "weights_close": wb, "avg_open": avg(wa, a), "avg_close": avg(wb, b),
            "total": total, "rate_then_mix": (rate_first, mix_second), "mix_then_rate": (mix_first, rate_second), "interaction": inter,
            "d_ref": d_ref, "apparent_beta": (total / d_ref) if d_ref else None,
            "fixed_mix_beta": (rate_first / d_ref) if d_ref else None}


# ------------------------------------------------------------------ lag versus partial pass-through

def step_response(beta, lag: int, months: int, shock=F(1, 100)) -> list[F]:
    """Change in the deposit rate in each month after a step in the reference rate at month 0 (exact)."""
    beta = F(beta)
    return [beta * shock if k >= lag else F(0) for k in range(months)]


def step_cost(beta, lag, months, balance, shock=F(1, 100)) -> F:
    """Extra interest over `months` whole months (each 1/12 year) on a constant balance."""
    return sum(step_response(beta, lag, months, shock)) * F(balance) / 12


# ------------------------------------------------------------------ administered rate paths on a curve

def monthly_periods(run: dt.date, months: int = 12) -> list[tuple[dt.date, dt.date]]:
    return [(add_months(run, k, False), add_months(run, k + 1, False)) for k in range(months)]


def deposit_rates(r0: float, beta: float, lag: int, floor: float, base_curve, curve, run: dt.date, months: int = 12) -> list[dict]:
    """Projected administered rate in each monthly period on `curve` (base or shocked), anchored on the base curve."""
    per = monthly_periods(run, months)
    anchor = base_curve.forward(*per[0])
    drv = [curve.forward(s, e) for s, e in per]
    out = []
    for k, (s, e) in enumerate(per):
        d = drv[k - lag] if k - lag >= 0 else anchor
        raw = r0 + beta * (d - anchor)
        out.append({"k": k, "start": s, "end": e, "driver": drv[k], "used_driver": d, "anchor": anchor, "raw": raw,
                    "rate": max(floor, raw), "floored": raw < floor})
    return out


def deposit_interest(balance: float, path: list[dict]) -> float:
    """Interest paid on a constant balance over the path (positive number; the bank pays it)."""
    return sum(balance * p["rate"] * (p["end"] - p["start"]).days / 365.0 for p in path)


# ------------------------------------------------------------------ parameter register and lineage

def load_register(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["version"] = int(r["version"])
        r["effective_from"] = dt.date.fromisoformat(r["effective_from"])
        r["known_at"] = dt.datetime.fromisoformat(r["known_at"])
        if r["status"] not in ("APPROVED", "PROPOSED", "SUPERSEDED"):
            raise BehaviourError(f"{r['param_id']} v{r['version']}: unknown status {r['status']}")
    keys = [(r["param_id"], r["version"]) for r in rows]
    if len(keys) != len(set(keys)):
        raise BehaviourError("duplicate parameter version")
    return rows


def resolve(reg, param_id: str, run: dt.date, cutoff: dt.datetime | None = None, include_proposed=False) -> dict:
    cutoff = cutoff or dt.datetime.combine(run, dt.time(18, 0))
    ok = ("APPROVED", "PROPOSED") if include_proposed else ("APPROVED",)
    cands = [r for r in reg if r["param_id"] == param_id and r["status"] in ok and r["effective_from"] <= run and r["known_at"] <= cutoff]
    if not cands:
        raise BehaviourError(f"no {'' if include_proposed else 'approved '}version of {param_id} applies to a run on {run}")
    return max(cands, key=lambda r: (r["effective_from"], r["version"]))


def deposit_params(reg, run: dt.date, product="IA") -> dict:
    b, l, f = (resolve(reg, f"PRM-{n}-{product}", run) for n in ("BETA", "LAG", "FLOOR"))
    return {"beta": float(b["value"]), "lag": int(l["value"]), "floor": float(f["value"]),
            "versions": f"BETA v{b['version']}, LAG v{l['version']}, FLOOR v{f['version']}"}


LINEAGE = [
    ("parameter", "beta, lag and floor resolved for the run", []),
    ("rate_path_base", "DP-0002 administered rate path, base", ["parameter"]),
    ("rate_path_shock", "DP-0002 administered rate path, shock", ["parameter"]),
    ("interest_base", "DP-0002 interest over 12 months, base", ["rate_path_base"]),
    ("interest_shock", "DP-0002 interest over 12 months, shock", ["rate_path_shock"]),
    ("sensitivity", "DP-0002 earnings sensitivity over 12 months (published)", ["interest_base", "interest_shock"]),
    ("walk_line", "walk from the previous run: horizon roll and parameter change (published)", ["sensitivity"]),
]


def run_outputs(reg, run, base_curve, shock_curve, balance, r0, prev=None) -> dict:
    p = deposit_params(reg, run)
    pb = deposit_rates(r0, p["beta"], p["lag"], p["floor"], base_curve, base_curve, run)
    ps = deposit_rates(r0, p["beta"], p["lag"], p["floor"], base_curve, shock_curve, run)
    ib, ish = deposit_interest(balance, pb), deposit_interest(balance, ps)
    out = {"run": run, "parameter": (p["beta"], p["lag"], p["floor"]), "versions": p["versions"],
           "rate_path_base": [round(x["rate"], 12) for x in pb], "rate_path_shock": [round(x["rate"], 12) for x in ps],
           "interest_base": round(ib, 2), "interest_shock": round(ish, 2), "sensitivity": round(-(ish - ib), 2)}
    if prev is not None:
        # horizon roll at the previous run's parameters, then the parameter change at this run's horizon
        q = prev["parameter"]
        rb = deposit_rates(r0, q[0], q[1], q[2], base_curve, base_curve, run)
        rs = deposit_rates(r0, q[0], q[1], q[2], base_curve, shock_curve, run)
        roll_level = round(-(deposit_interest(balance, rs) - deposit_interest(balance, rb)), 2)
        out["walk_line"] = (round(roll_level - prev["sensitivity"], 2), round(out["sensitivity"] - roll_level, 2))
    else:
        out["walk_line"] = None
    return out


def lineage_diff(reg_a, reg_b, runs, base_curve, shock_curve, balance, r0) -> list[dict]:
    """Run both registers through every run and report each lineage node that differs, in run then node order."""
    diffs, pa, pb = [], None, None
    for run in runs:
        oa = run_outputs(reg_a, run, base_curve, shock_curve, balance, r0, pa)
        ob = run_outputs(reg_b, run, base_curve, shock_curve, balance, r0, pb)
        for node, desc, _ in LINEAGE:
            if oa[node] != ob[node]:
                first = None
                if node.startswith("rate_path"):
                    first = next(k for k, (x, y) in enumerate(zip(oa[node], ob[node])) if x != y)
                diffs.append({"run": run, "node": node, "desc": desc, "intended": oa[node], "as_run": ob[node], "first_period": first})
        pa, pb = oa, ob
    return diffs


# ------------------------------------------------------------------ prepayment

def smm(cpr) -> float:
    cpr = float(cpr)
    if not 0 <= cpr < 1:
        raise BehaviourError(f"CPR {cpr} outside [0, 1)")
    return 1.0 - (1.0 - cpr) ** (1.0 / 12.0)


def cpr_incentive(cpr0, slope, contract_rate, refi_rate, cap) -> float:
    return min(float(cap), max(0.0, float(cpr0) + float(slope) * (float(contract_rate) - float(refi_rate))))


def mortgage_projection(balance, rate, remaining: int, first_due: dt.date, months: int, cpr, cal=None) -> list[dict]:
    """Monthly 30/360 level-annuity mortgage with recast; prepayment SMM x (balance - scheduled principal).
    Money in Decimal cents, like the Chapter 6 tape."""
    bal, r, out = D(str(balance)), D(str(rate)) / 12, []
    m = smm(cpr)
    for k in range(months):
        n = remaining - k
        if n <= 0 or bal <= 0:
            break
        inst = annuity(bal, r, n)
        interest = r2(bal * r)
        sched = min(bal, inst - interest) if n > 1 else bal
        prepay = r2((bal - sched) * D(str(m)))
        due = add_months(first_due, k, False)
        pay = adjust(cal, due, "following") if cal is not None else due
        out.append({"due": due, "pay": pay, "open": bal, "interest": interest, "scheduled": sched, "prepay": prepay,
                    "close": bal - sched - prepay, "instalment": inst})
        bal = bal - sched - prepay
    return out


def mortgage_slice(balance, rate, remaining, first_due, run, curve, cpr, spread, cal=None) -> dict:
    """Twelve-month income of a mortgage slice on one curve: interest accrued on the projected balances inside the
    horizon (pro rata by actual days) plus every runoff (scheduled and prepaid) relent at the curve's forward to the
    horizon end plus the replacement spread."""
    H = add_months(run, 12, False)
    rows = mortgage_projection(balance, rate, remaining, first_due, 13, cpr, cal)
    interest, repl, runoff = 0.0, 0.0, D(0)
    for row in rows:
        s, e = add_months(row["due"], -1, False), row["due"]
        ov = (min(e, H) - max(s, run)).days
        if ov > 0:
            interest += float(row["interest"]) * ov / (e - s).days
        if run < row["pay"] < H:
            amt = row["scheduled"] + row["prepay"]
            runoff += amt
            repl += float(amt) * (curve.forward(row["pay"], H) + float(spread)) * (H - row["pay"]).days / 365.0
    return {"interest": interest, "replacement": repl, "total": interest + repl, "runoff": runoff, "rows": rows}


# ------------------------------------------------------------------ two settings: an emerging-market-style bank and a mutual

def eme_breakeven(bank: dict) -> dict:
    """Earnings change for a shock when assets reprice and liabilities split into fast and slow segments; the fast
    share at which the aggregate earnings sign changes (exact)."""
    a_rep = sum(F(x["amount"]) * F(x["beta"]) for x in bank["assets"] if x["reprices_in_horizon"])
    L = F(bank["liabilities_total"])
    bf, bs = F(bank["fast_segment"]["beta"]), F(bank["slow_segment"]["beta"])
    # a_rep = L (s bf + (1 - s) bs)  =>  s = (a_rep / L - bs) / (bf - bs)
    s_star = (a_rep / L - bs) / (bf - bs)
    def dnii(s, shock_bp, slow_rate=None):
        sh = F(shock_bp, 10000)
        slow_move = bs * sh
        if slow_rate is not None and F(slow_rate) + slow_move < 0:
            slow_move = -F(slow_rate)  # the slow segment's rate cannot fall below zero
        return a_rep * sh - L * (s * bf * sh + (1 - s) * slow_move)
    return {"repricing_assets": a_rep, "liabilities": L, "beta_fast": bf, "beta_slow": bs, "breakeven_fast_share": s_star, "dnii": dnii}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ CLI

def main(argv) -> int:
    import argparse
    from . import curves as cv
    from .close_calendar import Calendar
    ap = argparse.ArgumentParser(prog="irr_walk behaviour", description="Chapter 8: deposit beta, lag, mix, parameter lineage, prepayment")
    ap.add_argument("folder", help="folder with rate_history.csv, parameters.csv, behaviour_policy.json")
    ap.add_argument("--beta", metavar="PRODUCT:START,END", help="deposit beta over a window, e.g. ia:2025-06-30,2026-06-30")
    ap.add_argument("--windows", metavar="PRODUCT", help="betas over every 3, 6 and 12 month window")
    ap.add_argument("--mix", metavar="START,END", help="rate, mix and interaction in the savings segment's average rate")
    ap.add_argument("--register", metavar="DATE", help="parameters that apply to a run on DATE")
    ap.add_argument("--registry-file", default="parameters.csv", help="register file inside FOLDER (default parameters.csv)")
    ap.add_argument("--run", metavar="DATE", help="DP-0002 rate paths, interest and sensitivity for a run on DATE")
    ap.add_argument("--late", action="store_true", help="compare the intended register with the as-loaded register over the policy's runs")
    a = ap.parse_args(argv)
    f = Path(a.folder)
    try:
        pol = load_json(f / "behaviour_policy.json")
        if a.beta:
            prod, win = a.beta.split(":")
            s, e = win.split(",")
            b = beta_window(load_history(f / "rate_history.csv"), prod, s, e, pol["min_window_move_bp"])
            print(f"beta {PRODUCTS[prod]} over {b['start']} .. {b['end']}: product {float(b['d_prod']) * 100:+.0f} bp / "
                  f"reference {float(b['d_ref']) * 100:+.0f} bp = {b['beta']} = {float(b['beta']):.4f}")
            return 0
        if a.windows:
            t = beta_table(load_history(f / "rate_history.csv"), a.windows, min_bp=pol["min_window_move_bp"])
            for n in (3, 6, 12):
                xs = [r for r in t if r["months"] == n]
                ok = [r for r in xs if r["beta"] is not None]
                bs = [float(r["beta"]) for r in ok]
                print(f"{n:>2}-month windows: {len(xs)} in history, {len(ok)} measurable (reference moved >= {pol['min_window_move_bp']} bp); "
                      + (f"beta from {min(bs):.4f} to {max(bs):.4f}" if bs else "none measurable"))
                for r in ok:
                    print(f"     {r['start']} .. {r['end']}  ref {float(r['d_ref']) * 100:+5.0f} bp  product {float(r['d_prod']) * 100:+5.0f} bp  beta {float(r['beta']):.4f}")
            return 0
        if a.mix:
            s, e = a.mix.split(",")
            m = mix_decomposition(load_history(f / "rate_history.csv"), s, e)
            bp = lambda x: f"{float(x) * 100:+.4f} bp"
            print(f"savings segment {m['start']} .. {m['end']}: average rate {float(m['avg_open']):.4f}% -> {float(m['avg_close']):.4f}% ({bp(m['total'])})")
            print(f"  notice share {float(m['weights_open']['nt']) * 100:.2f}% -> {float(m['weights_close']['nt']) * 100:.2f}%")
            print(f"  rate first: rate {bp(m['rate_then_mix'][0])}, then mix {bp(m['rate_then_mix'][1])}")
            print(f"  mix first:  mix {bp(m['mix_then_rate'][0])}, then rate {bp(m['mix_then_rate'][1])}")
            print(f"  interaction (the order-dependent part) {bp(m['interaction'])}")
            if m["d_ref"] and abs(m["d_ref"]) * 100 >= pol["min_window_move_bp"]:
                print(f"  reference {float(m['d_ref']) * 100:+.0f} bp: apparent segment beta {float(m['apparent_beta']):.4f}; beta at the opening mix {float(m['fixed_mix_beta']):.4f}")
            else:
                print(f"  reference moved {float(m['d_ref']) * 100:+.0f} bp: no beta is measurable; the average-rate move is not repricing")
            return 0
        reg = load_register(f / a.registry_file)
        if a.register:
            run = dt.date.fromisoformat(a.register)
            print(f"parameters for a run on {run} (cutoff {run} 18:00) from {a.registry_file}")
            for pid in sorted({r["param_id"] for r in reg}):
                try:
                    r = resolve(reg, pid, run)
                    print(f"  {pid:<22} v{r['version']} {r['name']:<10} {r['value']:<6} effective {r['effective_from']} known {r['known_at']}  {r['status']}")
                except BehaviourError as e:
                    print(f"  {pid:<22} none approved ({e})")
            return 0
        cal = Calendar.load((f / ".." / "ch05").resolve())
        q = cv.load_quotes(f / ".." / "ch07" / "curve_quotes.csv")
        base = cv.build(q, pol["run_curve"], cal)
        shock = base.shifted(cv.load_scenarios(f / ".." / "ch07" / "scenarios.json")[pol["shock_scenario"]])
        bal, r0 = 1430000.00, 0.005
        if a.run:
            run = dt.date.fromisoformat(a.run)
            o = run_outputs(reg, run, base, shock, bal, r0)
            pb = deposit_rates(r0, *o["parameter"], base, base, run)
            ps = deposit_rates(r0, *o["parameter"], base, shock, run)
            print(f"run {run}: DP-0002 balance {bal:,.2f}, r0 {r0 * 100:.2f}%; {o['versions']} -> beta {o['parameter'][0]}, lag {o['parameter'][1]} months, floor {o['parameter'][2]:.2%}")
            print(f"  curve {base.curve_id}, shock {pol['shock_scenario']}; anchor (base 1M forward from {run}) {pb[0]['anchor'] * 100:.4f}%")
            for x, y in zip(pb, ps):
                print(f"  {x['start']} .. {x['end']}  driver base {x['driver'] * 100:.4f}% shock {y['driver'] * 100:.4f}%  rate base {x['rate'] * 100:.4f}% shock {y['rate'] * 100:.4f}%")
            print(f"  interest over 12 months: base {o['interest_base']:,.2f}, shock {o['interest_shock']:,.2f}; earnings sensitivity {o['sensitivity']:+,.2f}")
            return 0
        if a.late:
            ra, rb = load_register(f / "parameters.csv"), load_register(f / "parameters_as_loaded.csv")
            runs = [dt.date.fromisoformat(x) for x in pol["run_dates"]]
            prev_a = prev_b = None
            print(f"intended register parameters.csv vs as-loaded parameters_as_loaded.csv; market held at {base.curve_id}; shock {pol['shock_scenario']}")
            for run in runs:
                oa = run_outputs(ra, run, base, shock, bal, r0, prev_a)
                ob = run_outputs(rb, run, base, shock, bal, r0, prev_b)
                wl = lambda o: "-" if o["walk_line"] is None else f"roll {o['walk_line'][0]:+,.2f}, parameter {o['walk_line'][1]:+,.2f}"
                print(f"  run {run}: intended beta {oa['parameter'][0]} sens {oa['sensitivity']:+,.2f} [{wl(oa)}] | as run beta {ob['parameter'][0]} sens {ob['sensitivity']:+,.2f} [{wl(ob)}]")
                prev_a, prev_b = oa, ob
            d = lineage_diff(ra, rb, runs, base, shock, bal, r0)
            if not d:
                print("no output differs")
                return 0
            print(f"first affected run: {d[0]['run']}; nodes affected, in lineage order:")
            for x in d:
                extra = f" (first differing month k={x['first_period']})" if x["first_period"] is not None else ""
                show = lambda v: v if not isinstance(v, list) else f"[{len(v)} monthly rates]"
                print(f"  {x['run']}  {x['node']:<16} {x['desc']}: intended {show(x['intended'])} vs as run {show(x['as_run'])}{extra}")
            unaffected = sorted({str(r) for r in runs} - {str(x['run']) for x in d if x['node'] != 'walk_line'})
            print(f"runs whose levels are unaffected: {', '.join(unaffected)}")
            return 0
        ap.print_help()
        return 0
    except BehaviourError as e:
        print(f"REJECTED: {e}")
        return 2
