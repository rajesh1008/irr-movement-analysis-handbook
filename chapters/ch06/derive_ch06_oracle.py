#!/usr/bin/env python3
"""Derive the Chapter 6 oracle independently of src/irr_walk/cash_flows.py.

Different route, same contract terms: dates as proleptic ordinals with weekdays from (ordinal + 6) % 7, the holiday
list read from data/ch05/holidays.csv as text, money as exact Fractions rounded half-up to cents by integer arithmetic,
balances tracked by walking each contract forward rather than by summing a schedule, discount factors as
exp(-t * log(1 + r)) rather than a power. Derives the opening and closing tapes key by key, the roll-forward, the
exits, the naive double count and both PV totals.
Usage: python3 tools/derive_ch06_oracle.py [--check]   (--check compares with data/ch06/oracle.json and with the engine)
"""
import csv
import datetime as dt
import json
import math
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D6 = ROOT / "data" / "ch06"
PF = json.loads((D6 / "portfolio.json").read_text())
with open(ROOT / "data" / "ch05" / "holidays.csv", newline="") as fh:
    HOL = {r["date"] for r in csv.DictReader(fh)}
with open(D6 / "events.csv", newline="") as fh:
    EV = list(csv.DictReader(fh))


def od(s):
    return dt.date.fromisoformat(s).toordinal()


def iso(o):
    return dt.date.fromordinal(o).isoformat()


def bday(o):
    return (o + 6) % 7 < 5 and iso(o) not in HOL


def roll(s, rule):
    o = od(s)
    if rule == "none" or bday(o):
        return s
    step = -1 if rule == "preceding" else 1
    x = o
    while not bday(x):
        x += step
    if rule == "modified_following" and iso(x)[5:7] != s[5:7]:
        x = o
        while not bday(x):
            x -= 1
    return iso(x)


def months_on(s, k, eom):
    y, m, d = map(int, s.split("-"))
    t = (y * 12 + m - 1) + k
    y2, m2 = divmod(t, 12)
    m2 += 1
    nxt = dt.date(y2 + (m2 == 12), m2 % 12 + 1, 1)
    last = (nxt - dt.timedelta(days=1)).day
    return dt.date(y2, m2, last if eom else min(d, last)).isoformat()


def cents(x):
    s = 1 if x >= 0 else -1
    a = abs(x) * 100
    n = a.numerator // a.denominator
    if a - n >= F(1, 2):
        n += 1
    return s * F(n, 100)


def days(a, b):
    return od(b) - od(a)


def evs(pid, upto):
    return [e for e in EV if e["position_id"] == pid and e["effective_date"] <= upto]


def flows_of(p, upto):
    """Dict key -> (pay_date, amount) for every flow of p's life, using only events dated on or before upto."""
    pid, out = p["position_id"], {}
    sg = 1 if p["side"] == "asset" else -1
    e = evs(pid, upto)
    gone = next((x["effective_date"] for x in e if x["event_type"] == "REMOVAL"), None)
    if p["product"] == "amortising_loan":
        r = F(p["rate"]) / 12
        bal, n = F(p["principal"]), p["instalments"]
        pmt = cents(bal * r / (1 - (1 + r) ** -n))
        for i in range(1, n + 1):
            u = months_on(p["first_payment"], i - 1, p["eom"])
            pay = roll(u, p["bdc"])
            if gone and pay > gone:
                break
            it = cents(bal * r)
            pr = bal if i == n else pmt - it
            out[f"{pid}|PRIN|SCHEDULED|{u}"] = (pay, sg * pr)
            out[f"{pid}|INT|INTEREST|{u}"] = (pay, sg * it)
            bal -= pr
            for x in e:
                if x["event_type"] == "PREPAYMENT" and x["effective_date"] == pay:
                    out[f"{pid}|PRIN|PREPAYMENT|{pay}"] = (pay, sg * F(x["amount"]))
                    bal -= F(x["amount"])
                    pmt = cents(bal * r / (1 - (1 + r) ** -(n - i)))
    elif p["product"] in ("bullet_loan", "revolver"):
        draws = sorted((x["effective_date"], F(x["amount"])) for x in e if x["event_type"] == "DRAW")
        for d, a in draws:
            out[f"{pid}|PRIN|DRAW|{d}"] = (d, -sg * a)
        start, k = p["start"], 0
        while True:
            u = months_on(p["first_payment"], k * p["pay_months"], p["eom"])
            if u > p["maturity"]:
                break
            pay = roll(u, p["bdc"])
            if gone and pay > gone:
                break
            # daily balance, summed day by day
            tot = F(0)
            for o in range(od(start), od(u)):
                b = F(p["principal"]) + sum((a for d, a in draws if od(d) <= o), F(0))
                tot += b
            out[f"{pid}|INT|INTEREST|{u}"] = (pay, sg * cents(tot * F(p["rate"]) / 365))
            if u == p["maturity"]:
                out[f"{pid}|PRIN|MATURITY|{u}"] = (pay, sg * (F(p["principal"]) + sum((a for _, a in draws), F(0))))
                break
            start, k = u, k + 1
    elif p["product"] == "term_deposit":
        u = p["maturity"]
        pay = roll(u, p["bdc"])
        end = pay if p["accrual"] == "adjusted" else u
        out[f"{pid}|PRIN|MATURITY|{u}"] = (pay, sg * F(p["principal"]))
        out[f"{pid}|INT|INTEREST|{u}"] = (pay, sg * cents(F(p["principal"]) * F(p["rate"]) * days(p["start"], end) / 365))
    elif p["product"] == "swap":
        fx = {k: F(v) for k, v in p["fixings"].items() if k <= upto}
        prev_u, prev_a, i = p["start"], p["start"], 1
        while True:
            u = months_on(p["start"], i * 3, False)
            if u > p["maturity"]:
                break
            pay = roll(u, p["bdc"])
            nt = F([v for d, v in p["notional_schedule"] if d <= prev_u][-1])
            dd = days(prev_a, pay)
            rate = fx[max(k for k in fx if k <= prev_u)]
            out[f"{pid}|FIX|INTEREST|{u}"] = (pay, -cents(nt * F(p["fixed_rate"]) * dd / 365))
            out[f"{pid}|FLT|INTEREST|{u}"] = (pay, cents(nt * rate * dd / 365))
            prev_u, prev_a, i = u, pay, i + 1
    return out


def balance(p, d, upto=None):
    """Walk the contract forward to the end of business date d."""
    pid = p["position_id"]
    if p["start"] > d:
        return F(0)
    if p["product"] == "swap":
        return F([v for x, v in p["notional_schedule"] if x <= d][-1])
    e = evs(pid, upto or d)
    if p["product"] == "demand_deposit":
        return F(p["principal"]) + sum((F(x["amount"]) for x in e if x["event_type"] == "BALANCE_CHANGE"), F(0))
    sg = 1 if p["side"] == "asset" else -1
    b = F(p["principal"])
    for k, (pay, a) in flows_of(p, upto or d).items():
        if "|PRIN|" in k and pay <= d:
            b -= sg * a
    if any(x["event_type"] == "REMOVAL" for x in e):
        b = F(0)
    return b


def tape(asof):
    out = {}
    for p in PF["positions"]:
        if p["start"] > asof or balance(p, asof) == 0 and p["product"] != "swap":
            continue
        if p["product"] == "demand_deposit":
            o = od(asof) + 1
            while not bday(o):
                o += 1
            out[f"{p['position_id']}|PRIN|ON_DEMAND|NEXT_BD"] = (iso(o), -balance(p, asof))
            continue
        for k, (pay, a) in flows_of(p, asof).items():
            if pay > asof and not any(t in k for t in ("|DRAW|", "|PREPAYMENT|")):
                out[k] = (pay, a)
    return out


def pv(tp, asof, r):
    lr = math.log1p(r)
    return sum(float(a) * math.exp(-days(asof, pay) / 365.0 * lr) for pay, a in tp.values())


def q(x):
    return f"{float(x):.2f}"


def derive():
    o, c = PF["opening_date"], PF["closing_date"]
    to, tc = tape(o), tape(c)
    rf, ex = {}, {}
    for p in PF["positions"]:
        if p["product"] == "swap":
            continue
        pid = p["position_id"]
        rf[pid] = {"opening": q(balance(p, o)), "closing": q(balance(p, c))}
        e = [x for x in EV if x["position_id"] == pid and o < x["effective_date"] <= c]
        if balance(p, o) and not balance(p, c):
            ex[pid] = "REMOVAL" if any(x["event_type"] == "REMOVAL" for x in e) else "REDEMPTION"
    naive = F(0)
    for p in PF["positions"]:
        if p["product"] in ("swap", "demand_deposit"):
            continue
        sg = 1 if p["side"] == "asset" else -1
        for k, (pay, a) in flows_of(p, c).items():
            if o < pay <= c and ("|SCHEDULED|" in k or "|MATURITY|" in k or "|PREPAYMENT|" in k):
                naive += sg * a
        if balance(p, o) and not balance(p, c):
            naive += balance(p, o)
    correct = sum((F(rf[k]["opening"]) - F(rf[k]["closing"]) for k in ex if ex[k] == "REDEMPTION"), F(0))
    rate = float(PF["flat_rate_for_pv"])
    return {"opening_tape": {k: [v[0], q(v[1])] for k, v in sorted(to.items())},
            "closing_tape": {k: [v[0], q(v[1])] for k, v in sorted(tc.items())},
            "rollforward": rf, "exits": ex, "naive_runoff_with_missing_keys": q(naive),
            "pv_opening": round(pv(to, o, rate), 6), "pv_closing": round(pv(tc, c, rate), 6)}


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from decimal import Decimal as D
    from irr_walk import cash_flows as cf
    pf = cf.load_portfolio(D6)
    ev = cf.load_events(D6 / "events.csv", pf)
    ok = True
    for name, d in (("opening_tape", pf["opening_date"]), ("closing_tape", pf["closing_date"])):
        tp = {f["key"]: [f["pay_date"].isoformat(), f"{f['amount']:.2f}"] for f in cf.tape(pf, d, ev)}
        ok &= tp == o[name]
        p = sum(x["pv"] for x in cf.pv_schedule(cf.tape(pf, d, ev), d, pf["flat_rate_for_pv"]))
        ok &= abs(p - o["pv_" + name.split("_")[0]]) < 1e-6
    for r in cf.rollforward(pf, ev):
        ok &= f"{r['opening']:.2f}" == o["rollforward"][r["position_id"]]["opening"] and f"{r['closing']:.2f}" == o["rollforward"][r["position_id"]]["closing"] and r["closes"]
    ok &= {x["position_id"]: x["exit"] for x in cf.exits(pf, ev)} == o["exits"]
    ok &= f"{cf.naive_runoff(pf, ev):.2f}" == o["naive_runoff_with_missing_keys"]
    return bool(ok)


def main():
    o = derive()
    path = D6 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        same = stored == json.loads(json.dumps(o))
        eng = engine_agrees(o)
        print(f"opening tape {len(o['opening_tape'])} flows, closing tape {len(o['closing_tape'])} flows; PV opening {o['pv_opening']:,.2f}, closing {o['pv_closing']:,.2f}")
        print(f"exits {o['exits']}; naive runoff with missing keys {o['naive_runoff_with_missing_keys']}")
        ok = same and eng
        print("CH06 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation; engine agrees key by key)" if ok else f"FAIL (stored={same}, engine={eng})")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=1) + "\n")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
