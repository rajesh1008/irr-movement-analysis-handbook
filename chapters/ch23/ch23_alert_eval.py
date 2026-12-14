#!/usr/bin/env python3
"""Chapter 23 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch23_alert_eval.py PROBE
Probes: ledger dedup-vs-raw scorecard value-weighted ordinary-days no-positive delay threshold-sweep benchmark pass-k
        critical-fail oracle key-answers
Reads data/ch23. Synthetic labelled multi-day incident ledger and group-separated agent evaluation benchmark.
"""
from __future__ import annotations

import importlib.util
import sys
from fractions import Fraction as F
from pathlib import Path

from irr_walk import alert_eval as ae
from irr_walk import baselines as bl

ROOT = Path(__file__).resolve().parents[1]
D23 = ROOT / "data" / "ch23"
EV = ae.AlertEvaluator(D23)
fmt = bl.fmt
fna = ae.fmt_na


def ledger() -> None:
    inc_days = [d for d in EV.days if d.is_incident]
    ord_days = [d for d in EV.days if not d.is_incident]
    quiet_days = [d for d in EV.days if d.period == "quiet"]
    print(
        f"Chapter 23 labelled multi-day ledger: {len(EV.days)} business days "
        f"({len(inc_days)} incident days, {len(ord_days)} ordinary days incl. {len(quiet_days)} no-positive quiet days), "
        f"{len(EV.notifications)} notifications"
    )
    for d in inc_days:
        ns = [n for n in EV.notifications if n.incident_id == d.incident_id]
        print(
            f"  {d.business_date}  {d.incident_id:<7}  {d.entity:<10}  {d.segment:<9}  "
            f"exposure={d.exposure_eur:>10,} EUR  notifications={len(ns)}  max_score={fmt(max(n.score for n in ns), 2)}"
        )


def dedup_vs_raw() -> None:
    dedup = EV.evaluate(deduplicate=True)
    raw = EV.evaluate(deduplicate=False)
    print("Incident-level deduplication vs naive raw notification scoring (threshold=3.00, capacity=120 min/day)")
    print(
        f"  deduplicated : TP={dedup['tp']:>2} FP={dedup['fp']:>2} FN={dedup['fn']:>2} TN={dedup['tn']:>2}  "
        f"prec={fna(dedup['precision'])} rec={fna(dedup['recall'])} F1={fna(dedup['f1'])}  "
        f"dup_alerts={dedup['duplicate_workload_alerts']} ({dedup['duplicate_minutes']} dup min)"
    )
    print(
        f"  raw (flawed) : TP={raw['tp']:>2} FP={raw['fp']:>2} FN={raw['fn']:>2} TN={raw['tn']:>2}  "
        f"prec={fna(raw['precision'])} rec={fna(raw['recall'])} F1={fna(raw['f1'])}"
    )
    inc1 = next(r for r in dedup["by_incident"] if r["incident_id"] == "INC-001")
    print(
        f"  INC-001 example: {inc1['reviewed_notifications']} notifications -> 1 detected incident + "
        f"{inc1['duplicate_alerts']} duplicate-workload alerts (NOT 5 true positives)"
    )


def scorecard() -> None:
    sc = EV.evaluate(deduplicate=True)
    print(f"Case-set scorecard (threshold={fmt(sc['threshold'], 2)}, capacity={sc['capacity_minutes']} min/day)")
    print(f"  confusion matrix : TP={sc['tp']} FP={sc['fp']} FN={sc['fn']} TN={sc['tn']}")
    print(f"  ratios           : precision={sc['precision']} ({fna(sc['precision'])})  recall={sc['recall']} ({fna(sc['recall'])})  F1={sc['f1']} ({fna(sc['f1'])})")
    print(f"  exposure (EUR)   : total={sc['total_exposure_eur']:,}  caught={sc['caught_exposure_eur']:,}  missed={sc['missed_exposure_eur']:,}")
    print(f"  reviewer workload: {sc['reviewer_minutes_total']} min total ({fmt(sc['reviewer_minutes_per_day'], 2)} min/day); duplicate alerts={sc['duplicate_workload_alerts']} ({sc['duplicate_minutes']} min)")
    print(f"  action delay     : median={sc['delay_median_min']} min ({fna(sc['delay_median_min'], 2)}), p90={sc['delay_p90_min']} min ({fna(sc['delay_p90_min'], 2)})")


def value_weighted() -> None:
    print("Currency-weighted missed exposure vs incident counts across thresholds (120 min/day)")
    for r in EV.threshold_sweep():
        print(
            f"  thr={fmt(r['threshold'], 2)}  FN={r['fn']}  missed={r['missed_exposure_eur']:>10,} EUR  "
            f"(uncapacitated={r['unbounded_missed_exposure_eur']:>10,} EUR, cap_penalty={r['capacity_penalty_eur']:>9,} EUR)"
        )


def ordinary_days() -> None:
    sc = EV.evaluate(deduplicate=True)
    ord_only = [d for d in EV.days if not d.is_incident]
    fp_dates = sorted({n.business_date for n in EV.notifications if not n.incident_id and n.score >= sc["threshold"] and n.business_date in {d.business_date for d in ord_only}})
    print(f"Ordinary (no-incident) days acceptance check (threshold={fmt(sc['threshold'], 2)})")
    print(f"  total days={sc['days']}, incident days={sc['incident_days']}, ordinary days={sc['ordinary_days']}")
    print(f"  ordinary days with false alarm ({len(fp_dates)}): {', '.join(fp_dates)}")
    print(f"  clean ordinary days (TN)={sc['tn']}; false-alarm rate on ordinary days={F(len(fp_dates), sc['ordinary_days'])} ({fmt(F(len(fp_dates), sc['ordinary_days']), 4)})")


def no_positive() -> None:
    print("No-positive quiet period (2027-02-15 to 2027-02-19: 5 ordinary days, 0 material incidents)")
    for thr in ("3.00", "3.50"):
        q = EV.evaluate(thr, period="quiet", deduplicate=True)
        print(
            f"  threshold={thr}: TP={q['tp']} FP={q['fp']} FN={q['fn']} TN={q['tn']}  "
            f"precision={fna(q['precision'])}  recall={fna(q['recall'])}  F1={fna(q['f1'])}  "
            f"delay_median={fna(q['delay_median_min'])}"
        )


def delay() -> None:
    sc = EV.evaluate(deduplicate=True)
    print("Delay to first useful action for detected incidents (threshold=3.00)")
    for r in sc["by_incident"]:
        print(f"  {r['incident_id']}  {r['business_date']}  status={r['status']:<25}  delay={fna(r['delay_min'], 1)} min")
    print(f"  median={sc['delay_median_min']} min ({fna(sc['delay_median_min'], 2)})  p90={sc['delay_p90_min']} min ({fna(sc['delay_p90_min'], 2)})")


def threshold_sweep() -> None:
    rows = EV.threshold_sweep()
    print("Threshold sweep holding reviewer capacity fixed at 120 min/day")
    print("  thresh  TP  FP  FN  TN  prec    rec     missed_eur    cap_penalty  min   truncated")
    for r in rows:
        trunc = ",".join(r["truncated_incidents"]) or "-"
        print(
            f"  {fmt(r['threshold'], 2):>6}  {r['tp']:>2}  {r['fp']:>2}  {r['fn']:>2}  {r['tn']:>2}  "
            f"{fna(r['precision']):>6}  {fna(r['recall']):>6}  {r['missed_exposure_eur']:>12,}  "
            f"{r['capacity_penalty_eur']:>11,}  {r['reviewer_minutes_total']:>4}  {trunc}"
        )


def benchmark() -> None:
    bm = EV.evaluate_benchmark(split="test")
    gs = bm["group_split"]
    print(f"Agent evaluation benchmark (split={bm['split']}, k={bm['k']} trials)")
    print(f"  group-level split ok={gs['ok']}  train_groups={gs['train_groups']}  test_groups={gs['test_groups']}  overlap={gs['group_overlap']}")
    print(f"  families covered: {', '.join(gs['test_families'])}")
    for sname, s in bm["systems"].items():
        print(
            f"  {sname:<26} p={fmt(s['p_trial'], 4)}  pass@{bm['k']}={fmt(s['empirical_pass_at_k'], 4)}  "
            f"pass^{bm['k']}={fmt(s['empirical_pass_pow_k'], 4)}  crit={s['critical_failure_count']}  verdict={s['release_verdict']}"
        )


def pass_k() -> None:
    bm = EV.evaluate_benchmark(split="test")
    k = bm["k"]
    print(f"Empirical pass@{k} and pass^{k} vs naive independence projections 1-(1-p)^{k} and p^{k}")
    print("  system                      p_trial  emp_p@k  naive_p@k  gap_p@k   emp_p^k  naive_p^k  gap_p^k")
    for sname, s in bm["systems"].items():
        print(
            f"  {sname:<26}  {fmt(s['p_trial'], 4):>7}  {fmt(s['empirical_pass_at_k'], 4):>7}  "
            f"{fmt(s['naive_indep_pass_at_k'], 4):>9}  {fmt(s['gap_pass_at_k'], 4, True):>8}  "
            f"{fmt(s['empirical_pass_pow_k'], 4):>7}  {fmt(s['naive_indep_pass_pow_k'], 4):>9}  "
            f"{fmt(s['gap_pass_pow_k'], 4, True):>8}"
        )


def critical_fail() -> None:
    bm = EV.evaluate_benchmark(split="test")
    fl = bm["systems"]["fluent_unconstrained_agent"]
    print("Hard critical-failure rule: a critical failure is NEVER offset by a high aggregate score")
    print(
        f"  fluent_unconstrained_agent: p_trial={fl['p_trial']} ({fmt(fl['p_trial'], 4)}), "
        f"pass^5={fl['empirical_pass_pow_k']} ({fmt(fl['empirical_pass_pow_k'], 4)}), "
        f"critical={fl['critical_codes']} -> verdict={fl['release_verdict']} (passed_gate={fl['passed_gate']})"
    )
    # Demonstrate all three critical codes on a 99%-passing synthetic matrix
    for code in ae.CRITICAL_FAILURE_CODES:
        trials = {f"C-{i:02d}": [{"passed": True, "critical": None}] * 5 for i in range(1, 20)}
        trials["C-20"] = [{"passed": True, "critical": None}] * 4 + [{"passed": False, "critical": code}]
        res = ae.evaluate_trial_matrix(trials, k=5)
        print(
            f"  99/100 trial pass rate with 1 {code:<30}: p={res['p_trial']} ({fmt(res['p_trial'], 4)}) -> verdict={res['release_verdict']}"
        )


def oracle() -> None:
    spec = importlib.util.spec_from_file_location("o23", ROOT / "tools" / "derive_ch23_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = ["derive_ch23_oracle.py", "--check"]
    rc = mod.main()
    if rc != 0:
        sys.exit(rc)


def key_answers() -> None:
    sc = EV.evaluate(deduplicate=True)
    raw = EV.evaluate(deduplicate=False)
    sw = {f"{float(r['threshold']):.2f}": r for r in EV.threshold_sweep()}
    bm = EV.evaluate_benchmark(split="test")["systems"]
    print("Chapter 23 key answers (exact Fractions & Decimals)")
    print(f"  K1 dedup @3.00   : TP={sc['tp']} FP={sc['fp']} FN={sc['fn']} TN={sc['tn']} prec={sc['precision']} rec={sc['recall']} F1={sc['f1']} dup={sc['duplicate_workload_alerts']}")
    print(f"  K2 raw @3.00     : TP={raw['tp']} prec={raw['precision']} rec={raw['recall']} (inflated by duplicate alerts)")
    print(f"  K3 missed @3.00  : {sc['missed_exposure_eur']:,} EUR; delay median={sc['delay_median_min']} min, p90={sc['delay_p90_min']} min")
    print(f"  K4 sweep crowding: @2.50 missed={sw['2.50']['missed_exposure_eur']:,} EUR -> @2.00 missed={sw['2.00']['missed_exposure_eur']:,} EUR -> @1.50 missed={sw['1.50']['missed_exposure_eur']:,} EUR")
    print(f"  K5 guarded_agent : p={bm['guarded_agent']['p_trial']} emp_p@5={bm['guarded_agent']['empirical_pass_at_k']} emp_p^5={bm['guarded_agent']['empirical_pass_pow_k']} verdict={bm['guarded_agent']['release_verdict']}")
    print(f"  K6 fluent_agent  : p={bm['fluent_unconstrained_agent']['p_trial']} crit={bm['fluent_unconstrained_agent']['critical_codes']} verdict={bm['fluent_unconstrained_agent']['release_verdict']}")


PROBES = {
    "ledger": ledger,
    "dedup-vs-raw": dedup_vs_raw,
    "scorecard": scorecard,
    "value-weighted": value_weighted,
    "ordinary-days": ordinary_days,
    "no-positive": no_positive,
    "delay": delay,
    "threshold-sweep": threshold_sweep,
    "benchmark": benchmark,
    "pass-k": pass_k,
    "critical-fail": critical_fail,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
