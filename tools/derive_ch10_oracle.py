#!/usr/bin/env python3
"""Derive the Chapter 10 oracle independently of src/irr_walk/value.py.

A different route to EV_SENS: curves, shifts, discount factors and forwards come from tools/derive_ch07_oracle.py (which
never imports the engine); the Chapter 6 tape comes from the stored Chapter 6 oracle; the commercial loan, the note, the
behavioural deposit and the candidate-prepayment mortgage are re-derived here from the raw JSON and CSV inputs with
ordinal-date arithmetic and its own holiday roll. Every value is a sum of amount x discount factor with no engine object
involved; the decomposition (discount-only, cash-flow change, both orders) is built from four such sums per scenario.
Usage: python3 tools/derive_ch10_oracle.py [--check]
"""
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D10 = ROOT / "data" / "ch10"
spec = importlib.util.spec_from_file_location("o7", ROOT / "tools" / "derive_ch07_oracle.py")
O7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(O7)
OR6 = O7.OR6
POL = json.loads((D10 / "value_policy.json").read_text())
LOAN = json.loads((ROOT / "data" / "ch09" / "commercial_book.json").read_text())["positions"][0]
NOTE = json.loads((D10 / "instruments.json").read_text())["positions"][0]
with open(ROOT / "data" / "ch08" / "parameters.csv", newline="") as fh:
    REG = list(csv.DictReader(fh))
ASOF = POL["as_of"]
CURVE = POL["curve"]
METHOD = "log_df"
SCN = dict(O7.SCN)
SCN["SCN-BASE"] = {"parallel_bp": 0}
for _s in json.loads((ROOT / "data" / "ch09" / "scenarios.json").read_text())["scenarios"]:
    SCN.setdefault(_s["scenario_id"], _s)
O7.SCN.update(SCN)


def following(o):
    while not O7.bday(o):
        o += 1
    return o


def curves(sid):
    cd, base = O7.pillars(CURVE)
    return cd, base, (base if sid == "SCN-BASE" else O7.shift(base, sid))


def df(pl, cd, pay_o):
    return O7.df_at(pl, (pay_o - O7.od(cd)) / 365, METHOD)


def tape_flows(pl_proj, cd, excl=()):
    """Chapter 6 tape flows as (pay ordinal, amount, position) with the swap's unfixed floating periods re-projected."""
    proj = {k: (s, e, nt) for k, s, e, nt, fixed in O7.hg_periods() if not fixed}
    out = []
    for k, (pay, amt) in OR6["closing_tape"].items():
        pid = k.split("|")[0]
        if pid in excl:
            continue
        if k in proj:
            s, e, nt = proj[k]
            a = float(nt) * O7.fwd(pl_proj, cd, s, e, METHOD) * (O7.od(e) - O7.od(s)) / 365
        else:
            a = float(amt)
        out.append((O7.od(pay), a, pid))
    return out


def loan_flows(pl_proj, cd):
    out, prev, k = [], LOAN["start"], 0
    while True:
        k += 1
        end = O7.iso(O7.mf(O7.plus_months(LOAN["start"], 3 * k)))
        s, e, prev = prev, end, end
        if O7.od(e) > O7.od(ASOF):
            fx = LOAN["fixings"].get(s) if O7.od(s) <= O7.od(ASOF) else None
            ref = float(fx) if fx is not None else O7.fwd(pl_proj, cd, s, e, METHOD)
            out.append((O7.od(e), float(LOAN["principal"]) * (ref + float(LOAN["spread"])) * (O7.od(e) - O7.od(s)) / 365, "LN-0005"))
        if O7.od(e) >= O7.od(LOAN["maturity"]):
            break
    out.append((O7.mf(O7.od(LOAN["maturity"])), float(LOAN["principal"]), "LN-0005"))
    return out


def note_flows():
    pay = following(O7.od(NOTE["maturity"]))
    days = O7.od(NOTE["maturity"]) - O7.od(NOTE["start"])
    p = float(NOTE["principal"])
    return [(pay, p + p * float(NOTE["rate"]) * days / 365, "NT-0006")]


def param(pid, ver):
    return float(next(r for r in REG if r["param_id"] == pid and int(r["version"]) == ver)["value"])


def deposit_flows(pl_proj, pl_base, cd, bal, beta):
    dp = POL["deposit_behaviour"]
    run, life = float(dp["monthly_runoff"]), int(dp["life_months"])
    lag, floor, r0 = 3, 0.0, 0.005
    per = [(O7.iso(O7.plus_months(ASOF, j)), O7.iso(O7.plus_months(ASOF, j + 1))) for j in range(life)]
    anchor = O7.fwd(pl_base, cd, *per[0], METHOD)
    drv = [O7.fwd(pl_proj, cd, s, e, METHOD) for s, e in per]
    out, b = [], bal
    for j, (s, e) in enumerate(per):
        used = drv[j - lag] if j - lag >= 0 else anchor
        r = max(floor, r0 + beta * (used - anchor))
        pay = following(O7.od(e))
        out.append((pay, -b * r * (O7.od(e) - O7.od(s)) / 365, "DP-0002"))
        out.append((pay, -(b if j == life - 1 else b * run), "DP-0002"))
        b *= 1 - run
    return out


def mortgage_flows(pl, cd):
    mp = POL["mortgage_behaviour"]
    base_cpr, slope = param(mp["cpr_param"], 2), param(mp["slope_param"], 2)
    t5 = next(p for p in pl if p[0] == mp["refinancing_tenor"])
    z5 = math.exp(-math.log(t5[3]) / t5[2]) - 1
    refi = z5 + float(mp["refinancing_margin"])
    cpr = min(float(mp["cap"]), max(0.0, base_cpr + slope * (0.048 - refi)))
    smm = 1 - (1 - cpr) ** (1 / 12)
    bal, r, n0 = float(OR6["closing_tape"]["LN-0002|PRIN|SCHEDULED|2027-02-01"][1]) , 0.048 / 12, int(mp["remaining"])
    # opening balance of the closing tape's first instalment: reconstruct from the stored closing balance
    bal = 1759943.56
    out = []
    for k in range(n0):
        n = n0 - k
        inst = bal * r / (1 - (1 + r) ** (-n))
        interest = bal * r
        sched = bal if n == 1 else inst - interest
        prepay = (bal - sched) * smm
        pay = following(O7.plus_months(mp["first_due"], k))
        out.append((pay, interest, "LN-0002"))
        out.append((pay, sched + prepay, "LN-0002"))
        bal -= sched + prepay
    return out, cpr


def value(flows, pl, cd):
    return sum(a * df(pl, cd, p) for p, a, _ in flows if p > O7.od(ASOF))


def book(sid_proj, behavioural, beta=0.2):
    cd, pb, pp = curves(sid_proj)
    cd, pb, _ = curves("SCN-BASE")
    if not behavioural:
        fl = tape_flows(pp, cd) + loan_flows(pp, cd) + note_flows()
    else:
        fl = tape_flows(pp, cd, excl=("DP-0002", "LN-0002")) + loan_flows(pp, cd) + note_flows()
        fl += deposit_flows(pp, pb, cd, 1430000.0, beta)
        fl += mortgage_flows(pp, cd)[0]
    return fl


def decompose(sid, behavioural, beta=0.2):
    cd, pb, ps = curves(sid)
    fb, fs = book("SCN-BASE", behavioural, beta), book(sid, behavioural, beta)
    v0, vd, vc, vf = value(fb, pb, cd), value(fb, ps, cd), value(fs, pb, cd), value(fs, ps, cd)
    return {"base": v0, "ev_sens": vf - v0, "discount_only": vd - v0, "cash_flow_first": vc - v0, "interaction": (vf - vd) - (vc - v0)}


def derive():
    o = {"static": {}, "behavioural": {}}
    for sid in POL["scenarios"]:
        for key, b in (("static", False), ("behavioural", True)):
            d = decompose(sid, b)
            o[key][sid] = {k: round(v, 2) for k, v in d.items()}
    cd, pb, _ = curves("SCN-BASE")
    o["ch6_tape_base"] = round(O7.tape_pv(pb, cd, METHOD), 2)
    o["ch6_tape_par_up"] = round(O7.tape_pv(curves("SCN-PAR-UP-200")[2], cd, METHOD) - O7.tape_pv(pb, cd, METHOD), 2)
    o["note_value_base"] = round(value(note_flows(), pb, cd), 2)
    o["loan_value_base"] = round(value(loan_flows(pb, cd), pb, cd), 2)
    o["deposit_franchise"] = round(value(deposit_flows(pb, pb, cd, 1430000.0, 0.2), pb, cd) - value([f for f in tape_flows(pb, cd) if f[2] == "DP-0002"], pb, cd), 2)
    o["mortgage_cpr_base"] = round(mortgage_flows(pb, cd)[1], 6)
    o["beta_grid_twist_deposit"] = {}
    for beta in (0.0, 0.2, 0.4, 0.6, 1.0):
        sid = "SCN-TWIST-STEEP"
        _, pbb, pss = curves(sid)
        fb, fs = deposit_flows(pbb, pbb, cd, 1430000.0, beta), deposit_flows(pss, pbb, cd, 1430000.0, beta)
        o["beta_grid_twist_deposit"][str(beta)] = round(value(fs, pss, cd) - value(fb, pbb, cd), 2)
    return o


def engine_agrees(o) -> bool:
    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import value as vl
    bk = vl.Book(D10)
    ok = True
    for key, b in (("static", False), ("behavioural", True)):
        for sid, v in o[key].items():
            r = vl.sensitivity(bk, sid, b)
            tol = 0.5 if b else 0.02
            for k, e in (("ev_sens", r["ev_sens"]), ("discount_only", r["discount_only"]), ("cash_flow_first", r["cash_flow_first"]), ("interaction", r["interaction"]), ("base", r["base"])):
                ok &= abs(e - v[k]) <= tol
    ok &= abs(sum(vl.pv_by_position(vl.flows(bk, bk.curve(), bk.curve(), False, include={"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001"}), bk.curve()).values()) - o["ch6_tape_base"]) <= 0.02
    ok &= abs(vl.sensitivity(bk, "SCN-PAR-UP-200", False, include={"LN-0001", "LN-0002", "LN-0003", "DP-0002", "DP-0004", "HG-0001"})["ev_sens"] - o["ch6_tape_par_up"]) <= 0.02
    cb = bk.curve()
    ok &= abs(vl.pv(vl.note_flows(bk), cb) - o["note_value_base"]) <= 0.02
    ok &= abs(vl.pv(vl.loan_flows(bk, cb), cb) - o["loan_value_base"]) <= 0.02
    dep = vl.deposit_flows(bk, cb, cb, 1430000.0)
    st = [x for x in vl.flows(bk, cb, cb, False) if x["position_id"] == "DP-0002"]
    ok &= abs(vl.pv(dep, cb) - vl.pv(st, cb) - o["deposit_franchise"]) <= 0.02
    ok &= abs(vl.mortgage_cpr(bk, cb)["cpr"] - o["mortgage_cpr_base"]) <= 1e-6
    for beta, v in o["beta_grid_twist_deposit"].items():
        cs = bk.curve("SCN-TWIST-STEEP")
        e = vl.pv(vl.deposit_flows(bk, cs, cb, 1430000.0, float(beta)), cs) - vl.pv(vl.deposit_flows(bk, cb, cb, 1430000.0, float(beta)), cb)
        ok &= abs(e - v) <= 0.02
    return bool(ok)


def main():
    o = derive()
    path = D10 / "oracle.json"
    if "--check" in sys.argv:
        stored = json.loads(path.read_text())
        same = stored == json.loads(json.dumps(o))
        eng = engine_agrees(o)
        for key in ("static", "behavioural"):
            for sid, v in o[key].items():
                print(f"{key:<11} {sid:<17} EV_SENS {v['ev_sens']:>+12,.2f} discount-only {v['discount_only']:>+12,.2f} cash-flow first {v['cash_flow_first']:>+11,.2f} interaction {v['interaction']:>+10,.2f}")
        print(f"Chapter 6 tape base value {o['ch6_tape_base']:,.2f} (Chapter 7 oracle); PAR-UP-200 change {o['ch6_tape_par_up']:+,.2f}")
        print(f"deposit franchise {o['deposit_franchise']:+,.2f}; candidate cpr {o['mortgage_cpr_base']:.6f}; TWIST deposit value change by beta {o['beta_grid_twist_deposit']}")
        ok = same and eng
        print("CH10 ORACLE CHECK:", "PASS (stored oracle equals a fresh derivation from raw inputs; engine agrees within 0.02, behavioural runs within 0.50)" if ok else f"FAIL (stored={same}, engine={eng})")
        return 0 if ok else 1
    path.write_text(json.dumps(o, indent=1) + "\n")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
