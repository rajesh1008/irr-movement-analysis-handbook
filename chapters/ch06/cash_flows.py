"""Chapter 6: positions and cash flows (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Contract terms plus dated events become a cash-flow tape: one row per future flow, keyed by
position_id | leg | flow_type | unadjusted date, so that a key survives a weekend roll, a recast after a
prepayment and a step down in a hedge notional. Balances are rolled forward between two business dates as
opening + draws + new business - scheduled principal - prepayments - removals (+/- balance changes on
non-maturity deposits), and every position that leaves the perimeter must leave by exactly one exit:
redemption (runoff, a cash flow) or removal (perimeter change, no cash flow from the counterparty).

Conventions (synthetic, stated so they can be challenged):
- Money is exact Decimal in currency units, rounded half-up to cents per flow. Rates are decimals.
- Day counts: 30/360 here means one twelfth of a year per whole monthly period; ACT/365F counts actual days.
- Business-day conventions on the Chapter 5 calendar CAL-XTS: following, modified_following, preceding.
- accrual "unadjusted": interest runs between unadjusted dates (amount unchanged by a weekend roll);
  accrual "adjusted": interest runs to the adjusted payment date.
- Tape signs are from the bank's perspective: receipts positive, payments negative.
- A flow whose adjusted date equals the reporting date has settled and is not on that date's tape (Z-06).
- Floating legs use the fixing set at period start; unfixed periods are projected at the last known fixing and
  flagged PROJECTED (a placeholder that Chapter 7 replaces with implied forwards).
"""
from __future__ import annotations

import calendar as _calm
import csv
import datetime as dt
import json
import math
from decimal import ROUND_HALF_UP, Decimal as D
from pathlib import Path

from .close_calendar import Calendar

CENT = D("0.01")
BDCS = ("following", "modified_following", "preceding", "none")
EVENT_TYPES = ("DRAW", "PREPAYMENT", "REMOVAL", "BALANCE_CHANGE")


class TapeError(ValueError):
    """The positions, events or question cannot be turned into a consistent tape."""


def r2(x) -> D:
    return D(x).quantize(CENT, rounding=ROUND_HALF_UP)


def _date(s) -> dt.date:
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(s)


def add_months(d: dt.date, n: int, eom: bool) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    last = _calm.monthrange(y, m)[1]
    return dt.date(y, m, last if eom else min(d.day, last))


def adjust(cal: Calendar, d: dt.date, bdc: str) -> dt.date:
    """Move an unadjusted date to a business date on the stated convention."""
    if bdc not in BDCS:
        raise TapeError(f"unknown business-day convention {bdc}")
    if bdc == "none" or cal.is_business_day(d):
        return d
    step = -1 if bdc == "preceding" else 1
    x = d
    while not cal.is_business_day(x):
        x += dt.timedelta(days=step)
    if bdc == "modified_following" and x.month != d.month:
        x = d
        while not cal.is_business_day(x):
            x -= dt.timedelta(days=1)
    return x


def year_frac(a: dt.date, b: dt.date, basis: str, months: int | None = None) -> D:
    if basis == "30/360":
        if months is None:
            raise TapeError("30/360 here is defined for whole monthly periods only")
        return D(months) / D(12)
    if basis == "ACT/365F":
        return D((b - a).days) / D(365)
    raise TapeError(f"unsupported day count {basis}")


def annuity(balance: D, rate_per_period: D, n: int) -> D:
    """Level instalment rounded half-up to cents: balance * r / (1 - (1 + r)^-n)."""
    if n <= 0:
        raise TapeError("no instalments left")
    if rate_per_period == 0:
        return r2(balance / n)
    v = (D(1) + rate_per_period) ** -n
    return r2(balance * rate_per_period / (D(1) - v))


# ------------------------------------------------------------------ loading

def load_portfolio(folder) -> dict:
    folder = Path(folder)
    pf = json.loads((folder / "portfolio.json").read_text(encoding="utf-8"))
    pf["calendar"] = Calendar.load((folder / pf["calendar_folder"]).resolve())
    ids = [p["position_id"] for p in pf["positions"]]
    if len(ids) != len(set(ids)):
        raise TapeError("duplicate position_id in portfolio")
    for p in pf["positions"]:
        for k in ("start", "maturity", "first_payment"):
            if k in p:
                p[k] = _date(p[k])
        for k in ("principal", "rate", "limit", "fixed_rate"):
            if k in p:
                p[k] = D(p[k])
        if p.get("bdc", "following") not in BDCS:
            raise TapeError(f"{p['position_id']}: unknown business-day convention {p['bdc']}")
    pf["opening_date"], pf["closing_date"] = _date(pf["opening_date"]), _date(pf["closing_date"])
    return pf


def load_events(path, pf=None) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    known = {p["position_id"] for p in pf["positions"]} if pf else None
    seen, out = set(), []
    for r in rows:
        if r["event_id"] in seen:
            raise TapeError(f"duplicate event_id {r['event_id']}")
        seen.add(r["event_id"])
        if r["event_type"] not in EVENT_TYPES:
            raise TapeError(f"{r['event_id']}: unknown event type {r['event_type']}")
        if known is not None and r["position_id"] not in known:
            raise TapeError(f"{r['event_id']}: unknown position {r['position_id']}")
        amt = D(r["amount"])
        if r["event_type"] != "BALANCE_CHANGE" and amt <= 0:
            raise TapeError(f"{r['event_id']}: {r['event_type']} amount must be positive")
        out.append({**r, "effective_date": _date(r["effective_date"]), "amount": amt})
    return sorted(out, key=lambda e: (e["effective_date"], e["event_id"]))


def pos(pf, pid) -> dict:
    p = next((x for x in pf["positions"] if x["position_id"] == pid), None)
    if p is None:
        raise TapeError(f"no position {pid}")
    return p


# ------------------------------------------------------------------ schedules

def _flow(p, leg, ftype, unadj, adj, amount, acc_start=None, acc_end=None, balance=None, rate=None, status="CONTRACTUAL", note=""):
    return {"key": f"{p['position_id']}|{leg}|{ftype}|{unadj.isoformat()}", "position_id": p["position_id"], "leg": leg,
            "flow_type": ftype, "unadjusted": unadj, "pay_date": adj, "amount": r2(amount), "accrual_start": acc_start,
            "accrual_end": acc_end, "balance": balance, "rate": rate, "status": status, "note": note}


def schedule(pf, pid, events=(), bdc=None, accrual=None, asof=None) -> list[dict]:
    """Full-life flows of one position with events applied. bdc/accrual override the contract (for probes).
    asof limits swap fixings to those set on or before that date, so a tape never uses a fixing from its future."""
    p, cal = pos(pf, pid), pf["calendar"]
    evs = [e for e in events if e["position_id"] == pid]
    bdc = bdc or p.get("bdc", "following")
    accrual = accrual or p.get("accrual", "unadjusted")
    sign = D(1) if p["side"] == "asset" else D(-1)
    kind = p["product"]
    flows = []
    rm = next((e for e in evs if e["event_type"] == "REMOVAL"), None)
    for e in evs:
        if rm and e is not rm and e["effective_date"] > rm["effective_date"]:
            raise TapeError(f"{e['event_id']}: {e['event_type']} on {e['effective_date']} but {pid} left the perimeter on "
                            f"{rm['effective_date']} ({rm['event_id']}); a removed position has no further events on this tape")
        if e["event_type"] == "PREPAYMENT" and kind != "amortising_loan":
            raise TapeError(f"{e['event_id']}: prepayments on {kind} positions are not modelled in this engine; record the event against a supported product or extend the engine")
    if kind == "amortising_loan":
        n, r = p["instalments"], p["rate"] * D(p["pay_months"]) / D(12)
        bal, inst = p["principal"], annuity(p["principal"], r, n)
        removal = next((e for e in evs if e["event_type"] == "REMOVAL"), None)
        for i in range(1, n + 1):
            unadj = add_months(p["first_payment"], (i - 1) * p["pay_months"], p.get("eom", False))
            pay = adjust(cal, unadj, bdc)
            if removal and pay > removal["effective_date"]:
                break
            interest = r2(bal * r)
            principal = bal if i == n else inst - interest
            flows.append(_flow(p, "PRIN", "SCHEDULED", unadj, pay, sign * principal, balance=bal, note=f"instalment {i} of {n}"))
            flows.append(_flow(p, "INT", "INTEREST", unadj, pay, sign * interest, balance=bal, rate=p["rate"], note=f"instalment {i} of {n}"))
            bal -= principal
            for e in evs:
                if e["event_type"] == "PREPAYMENT" and e["effective_date"] == pay:
                    if e["amount"] > bal:
                        raise TapeError(f"{e['event_id']}: prepayment {e['amount']} exceeds balance {bal}")
                    flows.append(_flow(p, "PRIN", "PREPAYMENT", e["effective_date"], e["effective_date"], sign * e["amount"],
                                       balance=bal, status="EVENT", note=e["event_id"]))
                    bal -= e["amount"]
                    if p.get("prepayment_rule") == "recast" and i < n and bal > 0:
                        inst = annuity(bal, r, n - i)
                elif e["event_type"] == "PREPAYMENT" and _date(e["effective_date"]) != pay and \
                        flows[-1]["pay_date"] < e["effective_date"] < adjust(cal, add_months(p["first_payment"], i * p["pay_months"], p.get("eom", False)), bdc):
                    raise TapeError(f"{e['event_id']}: this contract accepts prepayments only on an instalment date")
    elif kind in ("bullet_loan", "revolver"):
        removal = next((e for e in evs if e["event_type"] == "REMOVAL"), None)
        draws = sorted((e for e in evs if e["event_type"] == "DRAW"), key=lambda e: e["effective_date"])
        if p["product"] == "revolver":
            drawn = p["principal"] + sum((e["amount"] for e in draws), D(0))
            if drawn > p["limit"]:
                raise TapeError(f"{pid}: drawn balance {drawn} exceeds the limit {p['limit']}")
        for e in draws:
            flows.append(_flow(p, "PRIN", "DRAW", e["effective_date"], e["effective_date"], -sign * e["amount"], status="EVENT", note=e["event_id"]))
        prev, i = p["start"], 0
        while True:
            unadj = add_months(p["first_payment"], i * p["pay_months"], p.get("eom", False))
            if unadj > p["maturity"]:
                break
            pay = adjust(cal, unadj, bdc)
            if removal and pay > removal["effective_date"]:
                break
            end = pay if accrual == "adjusted" else unadj
            interest, cur, bal = D(0), prev, p["principal"]
            pts = [e for e in draws if prev < e["effective_date"] < end]
            bal += sum((e["amount"] for e in draws if e["effective_date"] <= prev), D(0))
            for e in pts:
                interest += bal * p["rate"] * year_frac(cur, e["effective_date"], p["day_count"])
                cur, bal = e["effective_date"], bal + e["amount"]
            interest += bal * p["rate"] * year_frac(cur, end, p["day_count"])
            flows.append(_flow(p, "INT", "INTEREST", unadj, pay, sign * interest, prev, end, bal, p["rate"]))
            if unadj == p["maturity"]:
                flows.append(_flow(p, "PRIN", "MATURITY", unadj, pay, sign * bal, balance=bal))
                break
            prev, i = end, i + 1
    elif kind == "term_deposit":
        unadj = p["maturity"]
        pay = adjust(cal, unadj, bdc)
        end = pay if accrual == "adjusted" else unadj
        interest = p["principal"] * p["rate"] * year_frac(p["start"], end, p["day_count"])
        flows.append(_flow(p, "PRIN", "MATURITY", unadj, pay, sign * p["principal"], balance=p["principal"]))
        flows.append(_flow(p, "INT", "INTEREST", unadj, pay, sign * interest, p["start"], end, p["principal"], p["rate"]))
    elif kind == "demand_deposit":
        bal = p["principal"]
        for e in evs:
            if e["event_type"] == "BALANCE_CHANGE":
                flows.append(_flow(p, "PRIN", "BALANCE_CHANGE", e["effective_date"], e["effective_date"], e["amount"], status="EVENT", note=e["event_id"]))
    elif kind == "swap":
        notional = [(_date(a), D(b)) for a, b in p["notional_schedule"]]
        fixings = {_date(k): D(v) for k, v in p["fixings"].items() if asof is None or _date(k) <= _date(asof)}
        pay_sign = D(-1) if p["direction"] == "pay_fixed" else D(1)
        prev_unadj, prev_adj, i = p["start"], p["start"], 1
        while True:
            unadj = add_months(p["start"], i * p["pay_months"], p.get("eom", False))
            if unadj > p["maturity"]:
                break
            pay = adjust(cal, unadj, bdc)
            a, b = (prev_adj, pay) if accrual == "adjusted" else (prev_unadj, unadj)
            nt = [v for d, v in notional if d <= prev_unadj][-1]
            yf = year_frac(a, b, p["day_count"])
            known = [d for d in fixings if d <= prev_unadj]
            fx = fixings[max(known)]
            status = "CONTRACTUAL" if prev_unadj in fixings else "PROJECTED"
            flows.append(_flow(p, "FIX", "INTEREST", unadj, pay, pay_sign * nt * p["fixed_rate"] * yf, a, b, nt, p["fixed_rate"]))
            flows.append(_flow(p, "FLT", "INTEREST", unadj, pay, -pay_sign * nt * fx * yf, a, b, nt, fx, status,
                               "" if status == "CONTRACTUAL" else f"projected at last fixing {fx}"))
            prev_unadj, prev_adj, i = unadj, pay, i + 1
    else:
        raise TapeError(f"{pid}: unknown product {kind}")
    return flows


def notional_at(p, d: dt.date) -> D:
    vals = [D(v) for a, v in p["notional_schedule"] if _date(a) <= d]
    return vals[-1] if vals and d < p["maturity"] else D(0)


def removal_event(events, pid):
    return next((e for e in events if e["position_id"] == pid and e["event_type"] == "REMOVAL"), None)


def balance_at(pf, pid, d, events=(), bdc=None) -> D:
    """Principal outstanding at the end of business date d (after every flow and event dated on or before d)."""
    p, d = pos(pf, pid), _date(d)
    if p["product"] == "swap":
        rm = removal_event(events, pid)
        return D(0) if rm and rm["effective_date"] <= d else notional_at(p, d)
    if d < p["start"]:
        return D(0)
    bal = p["principal"]
    if p["product"] == "demand_deposit":
        return bal + sum((e["amount"] for e in events if e["position_id"] == pid and e["event_type"] == "BALANCE_CHANGE" and e["effective_date"] <= d), D(0))
    sign = D(1) if p["side"] == "asset" else D(-1)
    for f in schedule(pf, pid, events, bdc=bdc):
        if f["pay_date"] <= d and f["leg"] == "PRIN":
            bal -= f["amount"] * sign
    rm = removal_event(events, pid)
    if rm and rm["effective_date"] <= d:
        if rm["amount"] != bal:
            raise TapeError(f"{rm['event_id']}: removal of {rm['amount']} but {pid} had {bal} outstanding on {rm['effective_date']}")
        bal -= rm["amount"]
    return bal


def in_perimeter(pf, pid, d, events=(), bdc=None) -> bool:
    p, d = pos(pf, pid), _date(d)
    if p["start"] > d:
        return False
    rm = removal_event(events, pid)
    if rm and rm["effective_date"] <= d:
        return False
    if p["product"] == "swap":
        return d < adjust(pf["calendar"], p["maturity"], p["bdc"])
    return balance_at(pf, pid, d, events, bdc) != 0


def tape(pf, asof, events=(), bdc=None) -> list[dict]:
    """Every future flow (adjusted date after asof) of every position in the perimeter at asof.
    Only events dated on or before asof are applied: a tape never knows its own future."""
    asof, out = _date(asof), []
    events = [e for e in events if e["effective_date"] <= asof]
    for p in pf["positions"]:
        pid = p["position_id"]
        if not in_perimeter(pf, pid, asof, events, bdc):
            continue
        if p["product"] == "demand_deposit":
            nxt = asof + dt.timedelta(days=1)
            while not pf["calendar"].is_business_day(nxt):
                nxt += dt.timedelta(days=1)
            f = _flow(p, "PRIN", "ON_DEMAND", nxt, nxt, -balance_at(pf, pid, asof, events), balance=balance_at(pf, pid, asof, events),
                      status="CONTRACTUAL", note="repayable on demand; behavioural life is Chapter 8")
            f["key"] = f"{pid}|PRIN|ON_DEMAND|NEXT_BD"
            out.append(f)
            continue
        fut = [f for f in schedule(pf, pid, events, bdc=bdc, asof=asof) if f["pay_date"] > asof and f["flow_type"] not in ("DRAW", "PREPAYMENT", "BALANCE_CHANGE")]
        out.extend(fut)
    keys = [f["key"] for f in out]
    if len(keys) != len(set(keys)):
        raise TapeError("tape keys are not unique")
    return sorted(out, key=lambda f: (f["pay_date"], f["key"]))


# ------------------------------------------------------------------ roll-forward and exits

def rollforward(pf, events, open_d=None, close_d=None, bdc=None) -> list[dict]:
    """Per position: opening + draws + new - scheduled - prepayments - removals + balance changes = closing."""
    o = _date(open_d or pf["opening_date"])
    c = _date(close_d or pf["closing_date"])
    rows = []
    for p in pf["positions"]:
        pid = p["position_id"]
        if p["product"] == "swap":
            continue
        ob, cb = balance_at(pf, pid, o, events, bdc), balance_at(pf, pid, c, events, bdc)
        win = lambda d: o < d <= c
        new = p["principal"] if win(p["start"]) else D(0)
        sched = [f for f in schedule(pf, pid, events, bdc=bdc) if win(f["pay_date"])]
        sign = D(1) if p["side"] == "asset" else D(-1)
        draws = sum((-f["amount"] * sign for f in sched if f["flow_type"] == "DRAW"), D(0))
        red = sum((f["amount"] * sign for f in sched if f["flow_type"] in ("SCHEDULED", "MATURITY")), D(0))
        pre = sum((f["amount"] * sign for f in sched if f["flow_type"] == "PREPAYMENT"), D(0))
        chg = sum((e["amount"] for e in events if e["position_id"] == pid and e["event_type"] == "BALANCE_CHANGE" and win(e["effective_date"])), D(0))
        rem = sum((e["amount"] for e in events if e["position_id"] == pid and e["event_type"] == "REMOVAL" and win(e["effective_date"])), D(0))
        derived = ob + new + draws - red - pre - rem + chg
        rows.append({"position_id": pid, "side": p["side"], "opening": ob, "new": new, "draws": draws, "scheduled": red,
                     "prepayments": pre, "removals": rem, "balance_changes": chg, "closing": cb, "derived": derived,
                     "closes": derived == cb})
    return rows


def exits(pf, events, open_d=None, close_d=None, bdc=None) -> list[dict]:
    """Every position in the perimeter at the opening and not at the close must leave by exactly one exit."""
    o = _date(open_d or pf["opening_date"])
    c = _date(close_d or pf["closing_date"])
    out = []
    for p in pf["positions"]:
        pid = p["position_id"]
        if not in_perimeter(pf, pid, o, events) or (p["product"] == "swap"):
            continue
        rms = [e for e in events if e["position_id"] == pid and e["event_type"] == "REMOVAL" and o < e["effective_date"] <= c]
        if len(rms) > 1:
            raise TapeError(f"{pid}: {len(rms)} removals recorded; a position can be removed once")
        red_date = None
        sign = D(1) if p["side"] == "asset" else D(-1)
        bal = balance_at(pf, pid, o, [])
        if p["product"] != "demand_deposit":
            prin = sorted((f for f in schedule(pf, pid, [e for e in events if e["event_type"] != "REMOVAL"], bdc=bdc) if f["leg"] == "PRIN"), key=lambda f: f["pay_date"])
            run = p["principal"]
            for f in prin:
                run -= f["amount"] * sign
                if run == 0 and o < f["pay_date"] <= c:
                    red_date = f["pay_date"]
                    break
        if red_date and rms:
            raise TapeError(f"{pid}: redeemed in full on {red_date} (balance 0.00) and also removed on {rms[0]['effective_date']} "
                            f"({rms[0]['amount']}, {rms[0]['reason']}); a position cannot run off twice; the removal is not an exit")
        if red_date:
            out.append({"position_id": pid, "exit": "REDEMPTION", "date": red_date, "class": "runoff", "amount": bal})
        elif rms:
            out.append({"position_id": pid, "exit": "REMOVAL", "date": rms[0]["effective_date"], "class": "perimeter change (not runoff)",
                        "amount": rms[0]["amount"], "reason": rms[0]["reason"]})
        elif not in_perimeter(pf, pid, c, events, bdc):
            raise TapeError(f"{pid}: absent at the close with no redemption and no removal; hold as an unexplained exit")
    return out


def naive_runoff(pf, events, open_d=None, close_d=None) -> D:
    """The failing method: runoff = principal cash flows in the window PLUS opening balance of every key missing at the close."""
    o = _date(open_d or pf["opening_date"])
    c = _date(close_d or pf["closing_date"])
    rf = rollforward(pf, events, o, c)
    flows = sum((r["scheduled"] + r["prepayments"] for r in rf), D(0))
    missing = sum((r["opening"] for r in rf if r["opening"] != 0 and r["closing"] == 0), D(0))
    return flows + missing


def load_balances(path) -> dict:
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["position_id"]: D(r["balance"]) for r in csv.DictReader(fh)}


def check_feed(pf, events, feed: dict, d, bdc=None) -> list[tuple]:
    d = _date(d)
    out = []
    ids = {p["position_id"] for p in pf["positions"] if in_perimeter(pf, p["position_id"], d, events, bdc)} | set(feed)
    for pid in sorted(ids):
        mine = balance_at(pf, pid, d, events, bdc) if in_perimeter(pf, pid, d, events, bdc) else None
        out.append((pid, mine, feed.get(pid), mine == feed.get(pid)))
    return out


# ------------------------------------------------------------------ diff and PV

def tape_diff(open_tape, close_tape, open_d, close_d) -> list[dict]:
    o, c = _date(open_d), _date(close_d)
    a = {f["key"]: f for f in open_tape}
    b = {f["key"]: f for f in close_tape}
    out = []
    for k in sorted(set(a) | set(b)):
        fa, fb = a.get(k), b.get(k)
        if fa and fb:
            st = "UNCHANGED" if fa["amount"] == fb["amount"] and fa["pay_date"] == fb["pay_date"] else "CHANGED"
        elif fa:
            st = "SETTLED" if o < fa["pay_date"] <= c else "DROPPED"
        else:
            st = "NEW"
        out.append({"key": k, "status": st, "open": fa["amount"] if fa else None, "close": fb["amount"] if fb else None})
    return out


def df_flat(rate: D, asof: dt.date, d: dt.date) -> float:
    t = (d - asof).days / 365.0
    return (1.0 + float(rate)) ** (-t)


def pv_schedule(tp, asof, rate) -> list[dict]:
    asof = _date(asof)
    out = []
    for f in tp:
        t = (f["pay_date"] - asof).days / 365.0
        df = df_flat(D(rate), asof, f["pay_date"])
        out.append({**f, "t": t, "df": df, "pv": float(f["amount"]) * df})
    return out


# ------------------------------------------------------------------ CLI

def _fmt(x) -> str:
    return f"{x:>14,.2f}" if x is not None else f"{'-':>14}"


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk cash-flows", description="Chapter 6: cash-flow tape, roll-forward, exits, PV schedule")
    ap.add_argument("folder", help="folder with portfolio.json and events.csv")
    ap.add_argument("--events", help="events file (default FOLDER/events.csv)")
    ap.add_argument("--schedule", metavar="ID", help="full-life schedule of one position")
    ap.add_argument("--tape", metavar="DATE", help="cash-flow tape as of a reporting date")
    ap.add_argument("--rollforward", action="store_true", help="principal roll-forward between opening and closing dates")
    ap.add_argument("--exits", action="store_true", help="classify every position that leaves the perimeter")
    ap.add_argument("--diff", action="store_true", help="key-by-key diff of the opening and closing tapes")
    ap.add_argument("--pv", metavar="DATE", help="PV schedule of the tape at the flat rate in portfolio.json")
    ap.add_argument("--feed", metavar="CSV@DATE", help="reconcile derived balances to a source balance feed")
    ap.add_argument("--bdc", choices=BDCS, help="override every position's business-day convention (probe)")
    a = ap.parse_args(argv)
    f = Path(a.folder)
    try:
        pf = load_portfolio(f)
        ev = load_events(Path(a.events) if a.events else f / "events.csv", pf)
        o, c = pf["opening_date"], pf["closing_date"]
        if a.schedule:
            for x in schedule(pf, a.schedule, ev, bdc=a.bdc):
                print(f"{x['key']:<42} pays {x['pay_date']:%a %d %b %Y} {_fmt(x['amount'])}  {x['status']:<11} {x['note']}")
            return 0
        if a.tape:
            tp = tape(pf, a.tape, ev, bdc=a.bdc)
            for x in tp:
                print(f"{x['key']:<42} {x['pay_date']}  {_fmt(x['amount'])}  {x['status']}")
            tot = sum((x["amount"] for x in tp), D(0))
            print(f"tape as of {a.tape}: {len(tp)} flows; positions {len({x['position_id'] for x in tp})}; net undiscounted {tot:,.2f} XTS")
            return 0
        if a.rollforward:
            rows = rollforward(pf, ev, bdc=a.bdc)
            print(f"{'position':<9} {'opening':>14} {'new':>14} {'draws':>14} {'scheduled':>14} {'prepaid':>14} {'removed':>14} {'bal chg':>14} {'closing':>14}  check")
            ok = True
            for r in rows:
                ok &= r["closes"]
                print(f"{r['position_id']:<9}{_fmt(r['opening'])}{_fmt(r['new'])}{_fmt(r['draws'])}{_fmt(r['scheduled'])}{_fmt(r['prepayments'])}"
                      f"{_fmt(r['removals'])}{_fmt(r['balance_changes'])}{_fmt(r['closing'])}  {'OK' if r['closes'] else 'BREAK'}")
            for p in pf["positions"]:
                if p["product"] == "swap":
                    a0, a1 = notional_at(p, o), notional_at(p, c)
                    print(f"{p['position_id']:<9} notional {a0:,.2f} -> {a1:,.2f}; scheduled notional step {a0 - a1:,.2f} (no principal is exchanged; not a cash flow)")
            for side in ("asset", "liability"):
                s = [r for r in rows if r["side"] == side]
                run = sum((r["scheduled"] + r["prepayments"] for r in s), D(0))
                print(f"{side} side: opening {sum((r['opening'] for r in s), D(0)):,.2f}; runoff (scheduled + prepaid) {run:,.2f}; "
                      f"removed {sum((r['removals'] for r in s), D(0)):,.2f}; closing {sum((r['closing'] for r in s), D(0)):,.2f}")
            print("ROLL-FORWARD " + ("CLOSES" if ok else "BREAKS"))
            return 0 if ok else 2
        if a.exits:
            for x in exits(pf, ev, bdc=a.bdc):
                print(f"{x['position_id']}: {x['exit']} on {x['date']:%a %d %b %Y}, {x['amount']:,.2f}, counts as {x['class']}" + (f" ({x['reason']})" if x.get("reason") else ""))
            return 0
        if a.diff:
            ta, tb = tape(pf, o, ev), tape(pf, c, ev)
            d = tape_diff(ta, tb, o, c)
            for x in d:
                if x["status"] != "UNCHANGED":
                    print(f"{x['key']:<42} {x['status']:<9} {_fmt(x['open'])} {_fmt(x['close'])}")
            counts = {s: sum(1 for x in d if x["status"] == s) for s in ("UNCHANGED", "CHANGED", "SETTLED", "DROPPED", "NEW")}
            print("keys: " + ", ".join(f"{k.lower()} {v}" for k, v in counts.items()))
            return 0
        if a.pv:
            rows = pv_schedule(tape(pf, a.pv, ev, bdc=a.bdc), a.pv, pf["flat_rate_for_pv"])
            by = {}
            for x in rows:
                by[x["position_id"]] = by.get(x["position_id"], 0.0) + x["pv"]
            for k, v in by.items():
                print(f"{k:<9} PV {v:>16,.2f}")
            print(f"PV of tape as of {a.pv} at flat {pf['flat_rate_for_pv']} (annual compounding, ACT/365F): {sum(by.values()):,.2f} XTS over {len(rows)} flows")
            return 0
        if a.feed:
            path, d = a.feed.split("@")
            res = check_feed(pf, ev, load_balances(path), d, a.bdc)
            bad = 0
            for pid, mine, theirs, ok in res:
                bad += not ok
                print(f"{pid:<9} derived {_fmt(mine)} feed {_fmt(theirs)}  {'OK' if ok else 'BREAK'}")
            print(f"FEED RECONCILIATION {'PASS' if not bad else 'FAIL'}: {bad} break(s)")
            return 0 if not bad else 2
        ap.print_help()
        return 0
    except TapeError as e:
        print(f"REJECTED: {e}")
        return 2
