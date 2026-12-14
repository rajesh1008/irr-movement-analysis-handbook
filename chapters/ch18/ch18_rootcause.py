#!/usr/bin/env python3
"""Chapter 18 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch18_rootcause.py PROBE
Probes: inbound ladder manifest compare eliminate swap invalid h1 h2 h3 orders verdicts residual acceptance workpaper lab
        conference causality oracle smaller practicum key-answers
Reads data/ch18 and data/ch17. Synthetic; the production figures of the runs are fixture values.
"""
import copy
import csv
import hashlib
import importlib.util
import itertools
import json
import shutil
import sys
import tempfile
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl
from irr_walk import rootcause as rc
from irr_walk import triage as tr

ROOT = Path(__file__).resolve().parents[1]
D18 = ROOT / "data" / "ch18"
C = rc.Case(D18)
fmt = bl.fmt
SL = rc.SLOTS
B, T, TS = C.state("S-0129"), C.state("S-0201"), C.state("S-0201-STALE")


def sg(x, p=2):
    return fmt(x, p, True)


def inbound():
    t = tr.Triage(ROOT / "data" / "ch17")
    ent = [e for e in t.log_entries(rc.bl.d("2027-02-01")) if e.get("segment") == "DEP-TERM"][0]
    print("inbound log entry from the Chapter 17 triage log, business date 2027-02-01")
    for k in ("hash", "prev", "kind", "segment", "movement", "z", "class", "band", "matrix_priority", "priority", "route", "owner", "status"):
        print(f"  {k:<16} {ent[k]}")
    print("  reasons          " + " | ".join(ent["reasons"]))
    print("production runs in the fixture")
    for rid, r in sorted(C.runs.items()):
        if rid.startswith("RUN-0") and rid[4:8] in ("0129", "0201"):
            print(f"  {rid:<10} {r['state']:<13} produced {r['produced_at']}  recorded {fmt(F(r['recorded']), 2):>14}  {r['purpose']}")
    for rid in ("RUN-0201S", "RUN-0201R"):
        print(f"  movement {rid} against RUN-0129: {sg(F(C.runs[rid]['recorded']) - F(C.runs['RUN-0129']['recorded']))}")


def ladder():
    res = rc.run_report(C, "RUN-0201R")["residual"]
    rows = [("the stale curve file carried the 29 January timestamp", "observed in a named source", "feed log of 1 February"),
            (f"the refreshed curve moved the one-year deposit point from {fmt(C.td1y('CRV-DEP-0129'), 2)} to {fmt(C.td1y('CRV-DEP-0201'), 2)}", "observed in a named source", "curves.csv"),
            ("the manifest of the closing state differs in three slots", "derived under stated assumptions", "manifest comparison"),
            ("the curve alone moves the book by the frozen-rerun amount", "measured in the teaching environment", "swap rerun"),
            ("migration took balances from term cohorts to the notice cohort", "observed in a named source", "positions.csv"),
            ("the customers moved because the notice rate was raised", "proposed design", "needs the pricing decision record"),
            ("the release changed the remaining-life rule", "owner confirmation needed", "release note of R2.5"),
            (f"a residual of {fmt(res, 2)} remains", "derived under stated assumptions", "recorded run against replay")]
    print("evidence ladder for the case (labels of the research scope, rule E-02)")
    for i, (stmt, lab, src) in enumerate(rows, 1):
        print(f"  {i}. {lab:<36} | {stmt} [{src}]")


def manifest():
    for sid in ("S-0129", "S-0201"):
        m = C.manifest(C.state(sid))
        print(f"manifest of state {sid}")
        for k in SL:
            print(f"  {k:<10} {m[k]['id']:<15} {m[k]['sha256']}")
    print("each hash is sha256 of the canonical rows: sorted, fields joined by the vertical bar, numbers as exact fractions")


def compare():
    for a, b in (("S-0129", "S-0201"), ("S-0129", "S-0201-STALE"), ("S-0201-STALE", "S-0201")):
        m0, m1 = C.manifest(C.state(a)), C.manifest(C.state(b))
        print(f"{a} against {b}: " + ", ".join(f"{k} {'DIFFERS' if m0[k]['sha256'] != m1[k]['sha256'] else 'same'}" for k in SL))


def eliminate():
    for a, b in (("S-0129", "S-0201"), ("S-0129", "S-0201-STALE"), ("C-0831", "C-0930")):
        ev = C.evaluate(C.state(a), C.state(b))
        print(f"{a} -> {b}: movement {sg(ev['movement'])}; manifest differs in {', '.join(ev['differs'])}")
        for h in ev["hypotheses"]:
            print(f"  {h['id']} {h['label']:<22} {h['verdict']:<10} {h['reason'] if h['verdict'] == 'ELIMINATED' else ''}")


def swap():
    print(f"frozen reruns from the opening state S-0129 towards S-0201; opening figure {fmt(C.value(B), 2)}")
    for s in SL:
        d = C.verify_single(B, T, s)
        r = C.swap(B, T, s)
        print(f"  swap only {s:<10} manifest slots changed: {(', '.join(d) or 'none'):<10} rerun figure {fmt(C.value(r), 2):>14} effect {sg(C.value(r) - C.value(B)):>14}")
    full = C.value(T)
    print(f"  all four swapped together: figure {fmt(full, 2)}, movement {sg(full - C.value(B))}")


def invalid():
    ok, d = C.claim(B, TS, "POSITIONS")
    print(f"claim 'RUN-0201S differs from RUN-0129 only in positions': {'ACCEPTED' if ok else 'REJECTED'}; slots that differ: {', '.join(d)}")
    ok, d = C.claim(TS, T, "CURVES")
    print(f"claim 'RUN-0201R differs from RUN-0201S only in the curve': {'ACCEPTED' if ok else 'REJECTED'}; slots that differ: {', '.join(d)}")
    try:
        C.verify_single(B, T, "FX")
    except rc.RootCauseError as e:
        print(f"unknown slot: {e}")
    hyb = dict(T)
    hyb["BETA"] = "PRM-BETA-IA-v1"
    ok, d = C.claim(B, hyb, "CURVES")
    print(f"a rerun that also used the old register, claimed as a curve-only swap: {'ACCEPTED' if ok else 'REJECTED'}; slots that differ: {', '.join(d)}")
    try:
        C.state("S-9999")
    except rc.RootCauseError as e:
        print(f"unknown state: {e}")


def _cohorts(slot):
    print(f"cohort effects of swapping only {slot} from S-0129 to S-0201")
    for co, p, d in C.cohort_diff(B, T, slot):
        print(f"  {co:<7} {p:<7} {sg(d):>14}")
    print(f"  total   {'':<7} {sg(sum((d for _, _, d in C.cohort_diff(B, T, slot)), F(0))):>14}")


def h1():
    rows = C.cohort_rows(B)
    after = C.cohort_rows(C.swap(B, T, "CURVES"))
    print(f"opening ceiling 3.31 - 0.05 = 3.26 for term cohorts; refreshed ceiling 3.39 - 0.05 = 3.34")
    print("  cohort  rate  room before  room after  binding before  binding after")
    for r, a in zip(rows, after):
        if r["product"] == "TERM":
            print(f"  {r['cohort']:<7} {fmt(r['rate'], 2):>4} {fmt(r['room'], 2):>12} {fmt(a['room'], 2):>11}  {r['binding']:<14} {a['binding']}")
    _cohorts("CURVES")
    print(f"  prediction check: products that move = {C.evaluate(B, T)['hypotheses'][0]['signature_seen']}")


def h2():
    print("positions opening against closing, by product (balance units)")
    m0, m1 = C.mix(B), C.mix(T)
    for p in sorted(m0):
        print(f"  {p:<7} {fmt(m0[p], 0):>16} {fmt(m1[p], 0):>16} {fmt(m1[p] - m0[p], 0, True):>16}")
    print(f"  total   {fmt(sum(m0.values()), 0):>16} {fmt(sum(m1.values()), 0):>16}  conserved: {sum(m0.values()) == sum(m1.values())}")
    _cohorts("POSITIONS")


def h3():
    print(f"null rerun: release R2.5 on the frozen opening inputs changes the opening figure by {sg(C.null_rerun(B, T))}")
    for c_ in C.cohort_rows(B):
        if c_["product"] == "TERM":
            d = int([r for r in C.pos["POS-0129"] if r["cohort"] == c_["cohort"]][0]["days"])
            print(f"  {c_['cohort']:<4} days {d:>3}  share under R2.4 {fmt(C.share('R2.4', d), 4)}  under R2.5 {fmt(C.share('R2.5', d), 4)}")
    _cohorts("CODE")


def orders():
    at = C.attribution(B, T)
    print(f"attribution over all 24 orders, total movement {sg(C.value(T) - C.value(B))}")
    for s in SL:
        x = at[s]
        print(f"  {s:<10} first {sg(x['first']):>13} last {sg(x['last']):>13} average {sg(x['average']):>13} min {sg(x['min']):>13} max {sg(x['max']):>13}")
    allo = C.all_orders(B, T)
    lo = min(allo, key=lambda o: (allo[o]["CURVES"], o))
    hi = max(allo, key=lambda o: (allo[o]["CURVES"], o))
    for name, o in (("smallest curve effect", lo), ("largest curve effect", hi)):
        print(f"  order with the {name}: {' > '.join(o)}  -> " + "; ".join(f"{s} {sg(allo[o][s])}" for s in o))
    print(f"  the effects of one order always sum to the movement: {all(sum(v.values(), F(0)) == C.value(T) - C.value(B) for v in allo.values())}")


def verdicts():
    pol = C.pol["verdict"]
    print(f"verdict rules: SUPPORTED if the smallest share over all orders is at least {pol['support_min']}; OPPOSED if the largest share is negative;")
    print(f"  NEGLIGIBLE if the largest share is below {pol['refute_max']}; REFUTED if the signature is not observed; ELIMINATED if the manifest slot is identical")
    for sm in ("0.25", "0.45", "0.60"):
        c2 = copy.deepcopy(C)
        c2.pol["verdict"]["support_min"] = sm
        ev = c2.evaluate(B, T)
        print(f"  support_min {sm}: " + "; ".join(f"{h['id']} {h['verdict']}" for h in ev["hypotheses"]))
    ev = C.evaluate(B, T)
    for h in ev["hypotheses"]:
        print(f"  {h['id']} share range {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%  signature seen: {h.get('signature_seen')}")


def residual():
    print("recorded production figure against replay of each run")
    for rid in sorted(C.runs):
        r = rc.run_report(C, rid)
        print(f"  {rid:<10} replay {fmt(r['replay'], 2):>15} recorded {fmt(r['recorded'], 2):>15} residual {sg(r['residual']):>9}")
    ev = C.evaluate(B, T)
    tot = sum((ev["attribution"][s]["average"] for s in SL), F(0))
    print(f"explained by the four slots {sg(tot)} of the replayed movement {sg(ev['movement'])}")
    print(f"recorded movement {sg(F(C.runs['RUN-0201R']['recorded']) - F(C.runs['RUN-0129']['recorded']))} (recorded figures are rounded to the cent)")
    print(f"share of the recorded movement left unexplained {fmt(abs(rc.run_report(C, 'RUN-0201R')['residual'] / (F(C.runs['RUN-0201R']['recorded']) - F(C.runs['RUN-0129']['recorded']))) * 100, 3)}%")


def acceptance():
    print("acceptance challenge: state an observation that would falsify the preferred explanation")
    h = [x for x in C.hyp["hypotheses"] if x["id"] == C.hyp["preferred"]][0]
    print(f"  preferred {h['id']}: {h['label']}; slot {h['slot']}")
    print(f"  falsifying observation: {h['falsifier']}")
    for a, b, note in (("S-0129", "S-0201", "the case as recorded"), ("S-0129", "S-0201-STALE", "the same dates with the stale curve"),
                       ("S-0201-STALE", "S-0201", "stale run to refreshed rerun")):
        f = C.falsifier(C.state(a), C.state(b), "H1")
        print(f"  {note:<38} share {fmt(f['share'] * 100, 1):>6}% against threshold {fmt(f['threshold'] * 100, 1)}%: falsified {f['seen']}")
    pre = dict(T)
    pre["CURVES"] = B["CURVES"]
    f = C.falsifier(B, pre, "H1")
    print(f"  a closing state that kept the old curve: share {fmt(f['share'] * 100, 1)}%: falsified {f['seen']}")
    ev = C.evaluate(B, T)
    print("  the competitor's falsifiers on the same case: " + "; ".join(f"{x} share {fmt(C.falsifier(B, T, x)['share'] * 100, 1)}% falsified {C.falsifier(B, T, x)['seen']}" for x in ("H2", "H3", "H4")))
    print(f"  both explanations survive: {[h['id'] for h in ev['hypotheses'] if h['verdict'] == 'SUPPORTED']}")


def workpaper():
    wp = C.workpaper("S-0129", "S-0201")
    print(wp["text"])
    print("workpaper hash " + hashlib.sha256(wp["text"].encode()).hexdigest()[:16])


def lab():
    print("worked lab: the frozen discriminating rerun, step by step")
    print(f"step 1 observation: {sg(C.value(T) - C.value(B))} between RUN-0129 and RUN-0201R")
    m0, m1 = C.manifest(B), C.manifest(T)
    print("step 2 manifests differ in: " + ", ".join(C.differing(m0, m1)) + "; the register is identical, so H4 is eliminated")
    print("step 3 natural experiment: RUN-0201S used the closing positions and release with the stale curve")
    stale_move = C.value(TS) - C.value(B)
    print(f"        RUN-0201S minus RUN-0129 = {sg(stale_move)}; the curve was absent from this movement")
    curve_last = C.value(T) - C.value(TS)
    print(f"step 4 discriminating rerun: RUN-0201R minus RUN-0201S = {sg(curve_last)} is the curve effect with positions and release at their closing values")
    print(f"step 5 prediction of each hypothesis against the two reruns:")
    print(f"        H1 predicts the curve-only rerun moves term cohorts only: {C.evaluate(B, T)['hypotheses'][0]['signature_seen']}")
    print(f"        H2 predicts the stale run still moves by about the positions effect: stale {sg(stale_move)} against positions alone {sg(C.bridge(B, T, ['POSITIONS'])[0][1])}")
    wp = C.workpaper("S-0129", "S-0201")
    print("step 6 disposition lines of the workpaper")
    for ln in wp["text"].splitlines()[3:]:
        print("        " + ln)


def conference():
    b, t = C.state("C-0831"), C.state("C-0930")
    x = C.two_factor(b, t)
    print(f"conference case: month-end 31 August against 30 September; total {sg(x['total'])}")
    m = C.manifest(b), C.manifest(t)
    print("  manifests differ in: " + ", ".join(C.differing(*m)))
    print("  freeze balances, change only the register: " + sg(x['a_first'][0][1]))
    print("  freeze the register, change only the cohorts: " + sg(x['b_first'][0][1]))
    print(f"  register first then cohorts: {sg(x['a_first'][0][1])} then {sg(x['a_first'][1][1])}")
    print(f"  cohorts first then register: {sg(x['b_first'][0][1])} then {sg(x['b_first'][1][1])}")
    print(f"  interaction {sg(x['interaction'])}; the two orders disagree by {sg(x['a_first'][0][1] - x['b_first'][1][1])} on the register")
    avg_b = (x['a_first'][0][1] + x['b_first'][1][1]) / 2
    avg_m = (x['b_first'][0][1] + x['a_first'][1][1]) / 2
    print(f"  average over the two orders: register {sg(avg_b)}, cohorts {sg(avg_m)}")
    print("  cohort detail, register swap then positions:")
    for co, p, d in C.cohort_diff(b, t, "BETA"):
        if d:
            print(f"    {co:<7} {p:<7} {sg(d):>13}")


def causality():
    x = C.causality()
    print(f"was the migration caused by rates? {x['weeks']} weekly observations, total migrated {fmt(x['total_migrated'], 0)}")
    for k, lab_ in (("tau_spread_same", "notice-sight spread, same week"), ("tau_spread_lag1", "notice-sight spread, one week earlier"),
                    ("tau_market_change_lag1", "change in the market one-year rate, one week earlier"),
                    ("tau_market_level_lag1", "level of the market one-year rate, one week earlier")):
        t, c_, d = x[k]
        print(f"  {lab_:<56} tau {sg(t, 3):>7}  concordant {c_:>3} discordant {d:>3}")
    for w, bf, af in x["before_after"]:
        print(f"  notice rate raised in the week of {w}: mean weekly migration three weeks before {fmt(bf, 0)}, three weeks after {fmt(af, 0)}")
    rows = C.mig
    print(f"  market one-year rate from {rows[0]['market_1y']} to {rows[-1]['market_1y']}; notice rate from {rows[0]['notice_rate']} to {rows[-1]['notice_rate']}")
    print("  observed: balances moved, the dates of the pricing steps, the market series; derived: the rank correlations; not observed: the customers' reasons")


def oracle():
    import subprocess
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch18_oracle.py"), "--check"], capture_output=True, text=True)
    print(p.stdout.rstrip())
    print(f"exit code {p.returncode}")


def smaller():
    print("a variant closing state with the migration removed, as a smaller institution without a notice product would show it")
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(D18, folder / "d")
    d = folder / "d"
    rows = list(csv.DictReader(open(d / "positions.csv")))
    for r in rows:
        if r["pos_id"] == "POS-0201" and r["cohort"] == "NOTICE":
            r["balance"] = "520000000"
        if r["pos_id"] == "POS-0201" and r["cohort"] == "T03":
            r["balance"] = "150000000"
        if r["pos_id"] == "POS-0201" and r["cohort"] == "T06":
            r["balance"] = "220000000"
        if r["pos_id"] == "POS-0201" and r["cohort"] == "T09":
            r["balance"] = "190000000"
    with open(d / "positions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    c2 = rc.Case(d)
    ev = c2.evaluate(c2.state("S-0129"), c2.state("S-0201"))
    print(f"  no migration in the closing positions: movement {sg(ev['movement'])}; manifest differs in {', '.join(ev['differs'])}")
    for h in ev["hypotheses"]:
        print(f"  {h['id']} {h['label']:<22} {h['verdict']}")
    shutil.rmtree(folder)


def _oracle_module():
    spec = importlib.util.spec_from_file_location("o18", ROOT / "tools" / "derive_ch18_oracle.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _variant(mod):
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(D18, folder / "d")
    d = folder / "d"
    pol = json.loads((d / "policy.json").read_text())
    mod(d, pol)
    (d / "policy.json").write_text(json.dumps(pol, indent=1, sort_keys=True) + "\n")
    return folder, d


def practicum():
    print("research practicum: how much do the settings matter? each variant is a changed copy of the fixture, checked against the oracle")
    O = _oracle_module()
    print("  A. ceiling margin of the term cohorts (committed 0.05)")
    for m in ("0.05", "0.10", "0.20", "0.35", "0.60"):
        folder, d = _variant(lambda d, pol: pol["cap_margin"].update(TERM=m))
        c2 = rc.Case(d)
        ev = c2.evaluate(c2.state("S-0129"), c2.state("S-0201"))
        O.load(d)
        o_sh = O.shapley(O.STATES["S-0129"], O.STATES["S-0201"], "CURVES")
        h1_ = ev["hypotheses"][0]
        print(f"    margin {m:<5} movement {sg(ev['movement']):>14} H1 {h1_['verdict']:<10} share {fmt(h1_['share_min'] * 100, 1):>6}% to {fmt(h1_['share_max'] * 100, 1):>6}%  "
              f"oracle curve effect {sg(o_sh)} agrees {o_sh == ev['attribution']['CURVES']['average']}")
        shutil.rmtree(folder)
    print("  B. size of the migration out of term cohorts (committed 60,000,000)")
    for mig in (0, 30, 60, 120, 240):
        folder = Path(tempfile.mkdtemp())
        shutil.copytree(D18, folder / "d")
        d = folder / "d"
        rows = list(csv.DictReader(open(d / "positions.csv")))
        base = {r["cohort"]: F(r["balance"]) for r in rows if r["pos_id"] == "POS-0129"}
        cut = {"T03": F(1, 2), "T06": F(1, 3), "T09": F(1, 6)}
        for r in rows:
            if r["pos_id"] == "POS-0201":
                if r["cohort"] in cut:
                    r["balance"] = str(int(base[r["cohort"]] - cut[r["cohort"]] * mig * 10 ** 6))
                if r["cohort"] == "NOTICE":
                    r["balance"] = str(int(base["NOTICE"] + mig * 10 ** 6))
        with open(d / "positions.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        c2 = rc.Case(d)
        ev = c2.evaluate(c2.state("S-0129"), c2.state("S-0201"))
        O.load(d)
        o_sh = O.shapley(O.STATES["S-0129"], O.STATES["S-0201"], "POSITIONS")
        h2_ = ev["hypotheses"][1]
        print(f"    migration {mig:>3}m movement {sg(ev['movement']):>14} H2 {h2_['verdict']:<10} share {fmt(h2_['share_min'] * 100, 1):>6}% to {fmt(h2_['share_max'] * 100, 1):>6}%  "
              f"agrees {o_sh == ev['attribution']['POSITIONS']['average']}")
        shutil.rmtree(folder)
    O.load(D18)
    print("  C. all 24 orders at a varied closing state: curve 3.47, release R2.4 kept, register v1")
    st = dict(T)
    st["CODE"] = "R2.4"
    st["BETA"] = "PRM-BETA-IA-v1"
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(D18, folder / "d")
    d = folder / "d"
    with open(d / "curves.csv", "a", newline="") as fh:
        for ten, v in (("TD3M", "3.3200"), ("TD1Y", "3.4700"), ("TD2Y", "3.5200")):
            fh.write(f"CRV-DEP-VAR,2027-02-01T18:20:00,{ten},{v}\n")
    stj = json.loads((d / "states.json").read_text())
    st["CURVES"] = "CRV-DEP-VAR"
    stj["S-VAR"] = st
    (d / "states.json").write_text(json.dumps(stj, indent=1, sort_keys=True) + "\n")
    c2 = rc.Case(d)
    ev = c2.evaluate(c2.state("S-0129"), c2.state("S-VAR"))
    O.load(d)
    ok = True
    for s in SL:
        ok &= O.shapley(O.STATES["S-0129"], O.STATES["S-VAR"], s) == ev["attribution"][s]["average"]
    print(f"    movement {sg(ev['movement'])}; manifest differs in {', '.join(ev['differs'])}; engine order-average equals oracle subset-weight for all four slots: {ok}")
    for h in ev["hypotheses"]:
        print(f"    {h['id']} {h['label']:<22} {h['verdict']:<10} share {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%")
    shutil.rmtree(folder)
    print("  the verdicts survive margins up to the point where the curve stops binding; the order range widens as the migration grows")



def _with_states(extra):
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(D18, folder / "d")
    d = folder / "d"
    stj = json.loads((d / "states.json").read_text())
    stj.update(extra)
    (d / "states.json").write_text(json.dumps(stj, indent=1, sort_keys=True) + "\n")
    return folder, rc.Case(d)


def _margin_row(m):
    folder, d = _variant(lambda d, pol: pol["cap_margin"].update(TERM=m))
    c2 = rc.Case(d)
    ev = c2.evaluate(c2.state("S-0129"), c2.state("S-0201"))
    h = ev["hypotheses"][0]
    shutil.rmtree(folder)
    return f"    margin {m:<5} movement {sg(ev['movement']):>14} H1 {h['verdict']:<10} share {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%"


def _migration_row(mig):
    folder = Path(tempfile.mkdtemp())
    shutil.copytree(D18, folder / "d")
    d = folder / "d"
    rows = list(csv.DictReader(open(d / "positions.csv")))
    base = {r["cohort"]: F(r["balance"]) for r in rows if r["pos_id"] == "POS-0129"}
    cut = {"T03": F(1, 2), "T06": F(1, 3), "T09": F(1, 6)}
    for r in rows:
        if r["pos_id"] == "POS-0201":
            if r["cohort"] in cut:
                r["balance"] = str(int(base[r["cohort"]] - cut[r["cohort"]] * mig * 10 ** 6))
            if r["cohort"] == "NOTICE":
                r["balance"] = str(int(base["NOTICE"] + mig * 10 ** 6))
    with open(d / "positions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    c2 = rc.Case(d)
    ev = c2.evaluate(c2.state("S-0129"), c2.state("S-0201"))
    h = ev["hypotheses"][1]
    shutil.rmtree(folder)
    return f"    migration {mig:>3}m movement {sg(ev['movement']):>14} H2 {h['verdict']:<10} share {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%"


def key_answers():
    print("key-answers: the items of the exercises, with inputs that differ from the committed history")
    print("G1 claims on existing states")
    for a, b, sl in (("C-0831", "C-0930", "BETA"), ("C-0831", "C-0930", "POSITIONS"), ("S-0201-STALE", "S-0201", "CURVES")):
        ok, dif = C.claim(C.state(a), C.state(b), sl)
        print(f"  {b} differs from {a} in {sl} only: {'ACCEPTED' if ok else 'REJECTED'}; slots that differ: {', '.join(dif)}")
    print("G2 eliminations on two other pairs")
    for a, b in (("S-0201-STALE", "S-0201"), ("C-0930", "S-0129")):
        ev = C.evaluate(C.state(a), C.state(b))
        print(f"  {a} -> {b}: movement {sg(ev['movement'])}; differs {', '.join(ev['differs'])}; " + "; ".join(f"{h['id']} {h['verdict']}" for h in ev["hypotheses"]))
    print("G3 ceiling arithmetic for a one-year rate that moves from 3.45 to 3.52, term margin 0.05, pass-through 0.95 on a shock of 1.00")
    for co, rate in (("T03", "3.05"), ("T06", "3.15"), ("T09", "3.20"), ("T12", "3.30"), ("T24", "3.40")):
        r0, r1 = F("3.40") - F(rate), F("3.47") - F(rate)
        i0, i1 = max(F(0), min(F("0.95"), r0)), max(F(0), min(F("0.95"), r1))
        print(f"  {co} room {fmt(r0, 2, True)} -> {fmt(r1, 2, True)}; offered increase {fmt(i0, 2)} -> {fmt(i1, 2)}; change {fmt(i1 - i0, 2, True)}")
    print("G4 remaining-life share under the two release rules")
    for days in (45, 120, 200, 300, 400):
        print(f"  days {days:>3}: R2.4 {fmt(C.share('R2.4', days), 4)}  R2.5 {fmt(C.share('R2.5', days), 4)}  difference {fmt(C.share('R2.5', days) - C.share('R2.4', days), 4, True)}")
    print("G5 two slots: P alone -120, Q alone -80, both together -170")
    p1, q1, both = F(-120), F(-80), F(-170)
    p_after, q_after = both - q1, both - p1
    print(f"  P first -120 then Q {fmt(q_after, 0, True)}; Q first -80 then P {fmt(p_after, 0, True)}; average P {fmt((p1 + p_after) / 2, 1, True)}, Q {fmt((q1 + q_after) / 2, 1, True)}; interaction {fmt(both - p1 - q1, 0, True)}")
    print("A1 each slot swapped from the stale state to the rerun")
    for s_ in SL:
        print(f"  {s_:<10} {sg(C.bridge(TS, T, [s_])[0][1])}")
    print("A2 the case under two other support thresholds")
    for sm in ("0.35", "0.55"):
        c2 = copy.deepcopy(C)
        c2.pol["verdict"]["support_min"] = sm
        ev = c2.evaluate(B, T)
        print(f"  support_min {sm}: " + "; ".join(f"{h['id']} {h['verdict']}" for h in ev["hypotheses"]))
    rm = F(C.runs["RUN-0201R"]["recorded"]) - F(C.runs["RUN-0129"]["recorded"])
    res = rc.run_report(C, "RUN-0201R")["residual"]
    print(f"A3 one per cent of the recorded movement is {fmt(abs(rm) / 100, 2)}; that is {fmt(abs(rm) / 100 / res, 1)} times the residual of {sg(res)}")
    print("A4 the falsifier of H2 on three pairs")
    for a, b in (("S-0129", "S-0201"), ("S-0201-STALE", "S-0201"), ("S-0129", "S-0201-STALE")):
        f = C.falsifier(C.state(a), C.state(b), "H2")
        print(f"  {a} -> {b}: share {fmt(f['share'] * 100, 1)}% against {fmt(f['threshold'] * 100, 1)}%: falsified {f['seen']}")
    print("A5 the month-end pair when the closing state also carries release R2.5")
    st = dict(C.state("C-0930"))
    st["CODE"] = "R2.5"
    folder, c2 = _with_states({"C-0930-R25": st})
    ev = c2.evaluate(c2.state("C-0831"), c2.state("C-0930-R25"))
    print(f"  movement {sg(ev['movement'])}; differs {', '.join(ev['differs'])}")
    for s_ in SL:
        a = ev["attribution"][s_]
        print(f"  {s_:<10} first {sg(a['first'])} last {sg(a['last'])} average {sg(a['average'])}")
    print("  " + "; ".join(f"{h['id']} {h['verdict']}" for h in ev["hypotheses"]))
    shutil.rmtree(folder)
    xs = [F(v) for v in ("1.50", "1.50", "1.65", "1.65", "1.80", "1.80")]
    ys = [F(v) for v in (17, 19, 18, 21, 20, 22)]
    t, c_, d_ = C.kendall(xs, ys)
    print(f"A6 six weeks, spread 1.50 1.50 1.65 1.65 1.80 1.80 against migration 17 19 18 21 20 22: concordant {c_} discordant {d_} of 15 pairs, tau {fmt(t, 3, True)}")
    print("A7 two further margins and two further migrations, away from the committed grid")
    for m in ("0.25", "0.30"):
        print(_margin_row(m))
    for mig in (15, 90):
        print(_migration_row(mig))
    print("blind retest: a rerun that kept release R2.4 and the old register, judged under a support threshold of 0.40")
    st = dict(T)
    st["CODE"] = "R2.4"
    st["BETA"] = "PRM-BETA-IA-v1"
    folder, c2 = _with_states({"S-BLIND": st})
    c2.pol["verdict"]["support_min"] = "0.40"
    ev = c2.evaluate(c2.state("S-0129"), c2.state("S-BLIND"))
    print(f"  manifest differs in {', '.join(ev['differs'])}; movement {sg(ev['movement'])}")
    for h in ev["hypotheses"]:
        print(f"  {h['id']} {h['label']:<22} {h['verdict']:<10} share {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%")
    ok, dif = c2.claim(c2.state("S-0201"), c2.state("S-BLIND"), "BETA")
    print(f"  claim that S-BLIND differs from S-0201 in the register only: {'ACCEPTED' if ok else 'REJECTED'}; slots that differ: {', '.join(dif)}")
    shutil.rmtree(folder)


PROBES = {k: v for k, v in globals().items() if k in "inbound ladder manifest compare eliminate swap invalid h1 h2 h3 orders verdicts residual acceptance workpaper lab conference causality oracle smaller practicum".split()}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in list(PROBES) + ["key-answers"]:
        print(__doc__)
        sys.exit(2)
    if sys.argv[1] == "key-answers":
        key_answers()
    else:
        PROBES[sys.argv[1]]()
