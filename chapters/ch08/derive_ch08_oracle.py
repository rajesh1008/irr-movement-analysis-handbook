#!/usr/bin/env python3
"""Derive the Chapter 8 oracle independently of src/irr_walk/behaviour.py.

Different route, same inputs: the history and register are parsed here with the csv module; betas, the mix split,
the lag-versus-partial costs and the emerging-market breakeven are exact Fractions written out as formulas; the
DP-0002 runs use the Chapter 7 oracle's own curve construction (tools/derive_ch07_oracle.py, which never imports
the engine), its own month arithmetic and its own register resolution; the LN-0002 projection is a separate Decimal
loop. Usage: python3 tools/derive_ch08_oracle.py [--check]  (--check compares with data/ch08/oracle.json and the engine)
"""
import csv
import datetime as dt
import importlib.util
import json
import sys
from decimal import Decimal as Dec, ROUND_HALF_UP
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D8 = ROOT / "data" / "ch08"
spec = importlib.util.spec_from_file_location("o7", ROOT / "tools" / "derive_ch07_oracle.py")
O7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O7)

with open(D8 / "rate_history.csv", newline="") as fh:
    H = {r["obs_date"]: r for r in csv.DictReader(fh)}
POL = json.loads((D8 / "behaviour_policy.json").read_text())
EME = json.loads((D8 / "eme_bank.json").read_text())


def beta(prod, a, b):
    return (F(H[b][prod + "_rate"]) - F(H[a][prod + "_rate"])) / (F(H[b]["ref_rate"]) - F(H[a]["ref_rate"]))


def mix(a, b):
    def wr(d):
        ia, nt = F(H[d]["ia_balance"]), F(H[d]["nt_balance"])
        return ia / (ia + nt), nt / (ia + nt), F(H[d]["ia_rate"]), F(H[d]["nt_rate"])
    wa1, wa2, ra1, ra2 = wr(a)
    wb1, wb2, rb1, rb2 = wr(b)
    total = (wb1 * rb1 + wb2 * rb2) - (wa1 * ra1 + wa2 * ra2)
    rate_first = wa1 * (rb1 - ra1) + wa2 * (rb2 - ra2)
    return {"total": str(total), "rate_first": str(rate_first), "mix_second": str(total - rate_first),
            "interaction": str((wb1 - wa1) * (rb1 - ra1) + (wb2 - wa2) * (rb2 - ra2))}


def months_add(d, k):
    y, m = divmod(d.month - 1 + k, 12)
    y += d.year
    m += 1
    last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m, min(d.day, last))


def register(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def pick(reg, pid, run):
    c = [r for r in reg if r["param_id"] == pid and r["status"] == "APPROVED" and r["effective_from"] <= run.isoformat()
         and r["known_at"] <= run.isoformat() + "T18:00:00"]
    return max(c, key=lambda r: (r["effective_from"], int(r["version"])))


def dp_run(reg, run, shock_id):
    cd, pl = O7.pillars(POL["run_curve"])
    sp = O7.shift(pl, shock_id)
    b, lag, fl = (float(pick(reg, f"PRM-{n}-IA", run)["value"]) for n in ("BETA", "LAG", "FLOOR"))
    lag = int(lag)
    per = [(months_add(run, k), months_add(run, k + 1)) for k in range(12)]
    fw = lambda p, s, e: O7.fwd(p, cd, s.isoformat(), e.isoformat(), "log_df")
    anchor = fw(pl, *per[0])
    def interest(p):
        tot = 0.0
        for k, (s, e) in enumerate(per):
            drv = fw(p, *per[k - lag]) if k >= lag else anchor
            tot += 1430000.0 * max(fl, 0.005 + b * (drv - anchor)) * (e - s).days / 365
        return tot
    ib, ish = interest(pl), interest(sp)
    return {"beta": b, "interest_base": round(ib, 2), "interest_shock": round(ish, 2), "sensitivity": round(ib - ish, 2)}


def ln0002_runoff(cpr):
    """Twelve months of LN-0002 from 29 Jan 2027: level annuity recast monthly, SMM on the balance after scheduled."""
    bal, r, out = Dec("1759943.56"), Dec("0.048") / 12, []
    smm = Dec(str(1 - (1 - cpr) ** (1 / 12)))
    q = lambda x: x.quantize(Dec("0.01"), rounding=ROUND_HALF_UP)
    for k in range(12):
        n = 29 - k
        inst = q(bal * r / (1 - (1 + r) ** -n))
        intr = q(bal * r)
        sched = inst - intr
        pre = q((bal - sched) * smm)
        out.append((str(sched), str(pre)))
        bal -= sched + pre
    return out


def derive():
    o = {"betas": {"ia_v1_window": str(beta("ia", "2025-06-30", "2026-06-30")), "ia_v2_window": str(beta("ia", "2025-12-31", "2026-06-30")),
                   "ia_early": str(beta("ia", "2025-06-30", "2025-12-31")), "nt_v1_window": str(beta("nt", "2025-06-30", "2026-06-30"))},
         "mix_dec_mar": mix("2025-12-31", "2026-03-31"), "mix_jun_jan": mix("2026-06-30", "2027-01-29")}
    # lag vs partial on a +100 bp step, 1,430,000 for n months of 1/12 year each
    cost = lambda b, lag, n: str(F(b) * F(1, 100) * max(0, n - lag) * 1430000 / 12)
    o["lag_vs_partial"] = {f"{n}m": [cost(F(1, 2), 0, n), cost(1, 6, n)] for n in (3, 6, 12, 24)}
    a = sum(F(x["amount"]) * F(x["beta"]) for x in EME["assets"] if x["reprices_in_horizon"])
    L, bf, bs = F(EME["liabilities_total"]), F(EME["fast_segment"]["beta"]), F(EME["slow_segment"]["beta"])
    o["eme_breakeven_up"] = str((a / L - bs) / (bf - bs))
    # down: a*0.01 = L*(s*bf*0.01 + (1-s)*min(bs*0.01, slow rate))
    sl = min(bs * F(1, 100), F(EME["slow_segment"]["rate"]))
    o["eme_breakeven_down"] = str((a * F(1, 100) / L - sl) / (bf * F(1, 100) - sl))
    runs = [dt.date.fromisoformat(x) for x in POL["run_dates"]]
    ra, rb = register(D8 / "parameters.csv"), register(D8 / "parameters_as_loaded.csv")
    o["runs"] = {r.isoformat(): {"intended": dp_run(ra, r, POL["shock_scenario"]), "as_run": dp_run(rb, r, POL["shock_scenario"])} for r in runs}
    o["first_affected_run"] = next(k for k, v in o["runs"].items() if v["intended"] != v["as_run"])
    o["ln0002_cpr0"] = ln0002_runoff(0.0)[:3]
    o["ln0002_cpr6_prepay_12m"] = str(sum(Dec(p) for _, p in ln0002_runoff(0.06)))
    return o


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import behaviour as bh
    from irr_walk import curves as cv
    from irr_walk.close_calendar import Calendar
    hist = bh.load_history(D8 / "rate_history.csv")
    ok = str(bh.beta_window(hist, "ia", "2025-06-30", "2026-06-30")["beta"]) == o["betas"]["ia_v1_window"]
    ok &= str(bh.beta_window(hist, "ia", "2025-12-31", "2026-06-30")["beta"]) == o["betas"]["ia_v2_window"]
    m = bh.mix_decomposition(hist, "2025-12-31", "2026-03-31")
    ok &= str(m["total"]) == o["mix_dec_mar"]["total"] and str(m["interaction"]) == o["mix_dec_mar"]["interaction"]
    ok &= str(bh.step_cost(F(1, 2), 0, 12, 1430000)) == o["lag_vs_partial"]["12m"][0] == o["lag_vs_partial"]["12m"][1]
    ok &= str(bh.eme_breakeven(EME)["breakeven_fast_share"]) == o["eme_breakeven_up"]
    cal = Calendar.load(ROOT / "data" / "ch05")
    base = cv.build(cv.load_quotes(ROOT / "data" / "ch07" / "curve_quotes.csv"), POL["run_curve"], cal)
    sh = base.shifted(cv.load_scenarios(ROOT / "data" / "ch07" / "scenarios.json")[POL["shock_scenario"]])
    for tag, f in (("intended", "parameters.csv"), ("as_run", "parameters_as_loaded.csv")):
        reg = bh.load_register(D8 / f)
        for r, v in o["runs"].items():
            e = bh.run_outputs(reg, dt.date.fromisoformat(r), base, sh, 1430000.0, 0.005)
            ok &= abs(e["sensitivity"] - v[tag]["sensitivity"]) <= 0.011 and abs(e["interest_base"] - v[tag]["interest_base"]) <= 0.011
    rows = bh.mortgage_projection(1759943.56, 0.048, 29, dt.date(2027, 2, 1), 12, 0.06)
    ok &= str(sum(r["prepay"] for r in rows)) == o["ln0002_cpr6_prepay_12m"]
    rows0 = bh.mortgage_projection(1759943.56, 0.048, 29, dt.date(2027, 2, 1), 3, 0.0)
    ok &= [[str(r["scheduled"]), str(r["prepay"])] for r in rows0] == [list(x) for x in o["ln0002_cpr0"]]
    return bool(ok)


def main():
    o = derive()
    path = D8 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        same = stored == json.loads(json.dumps(o))
        eng = engine_agrees(o)
        print(f"betas {o['betas']}; mix Dec-Mar total {float(F(o['mix_dec_mar']['total'])) * 100:+.4f} bp, interaction {float(F(o['mix_dec_mar']['interaction'])) * 100:+.4f} bp")
        print(f"lag vs partial 12m {o['lag_vs_partial']['12m']}; EME breakeven up {o['eme_breakeven_up']}, down {o['eme_breakeven_down']}")
        for r, v in o["runs"].items():
            print(f"run {r}: intended beta {v['intended']['beta']} sens {v['intended']['sensitivity']:+,.2f}; as run beta {v['as_run']['beta']} sens {v['as_run']['sensitivity']:+,.2f}")
        print(f"first affected run {o['first_affected_run']}; LN-0002 CPR 6% prepayments over 12 months {o['ln0002_cpr6_prepay_12m']}")
        ok = same and eng
        print("CH08 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation; engine agrees exactly on fractions, within 0.01 on money)" if ok else f"FAIL (stored={same}, engine={eng})")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=1) + "\n")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
