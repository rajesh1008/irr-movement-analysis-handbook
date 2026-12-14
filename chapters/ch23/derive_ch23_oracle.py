#!/usr/bin/env python3
"""Derive the Chapter 23 oracle independently of src/irr_walk/alert_eval.py.

Reads data/ch23/labelled_days.csv, notifications.csv, benchmark_cases.json and policy.json directly. Independently
computes deduplicated vs raw confusion matrices, explicit N/A handling on the no-positive quiet period, exact median
and p90 delays, the 120 min/day capacity-binding threshold sweep, group-level family separation, empirical pass@k and
pass^k versus naive independence projections, and the non-compensatory critical-failure release gate.

Usage: python3 tools/derive_ch23_oracle.py [--check]
"""
import csv
import json
import sys
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch23"


def _ratio(a, b):
    return None if b == 0 else str(F(a, b))


def _f1(p, r):
    if p is None or r is None:
        return None
    pf, rf = F(p), F(r)
    if pf + rf == 0:
        return None
    return str((F(2) * pf * rf) / (pf + rf))


def _quantile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return str(s[0])
    pos = F(q) * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return str(s[lo] + (pos - lo) * (s[hi] - s[lo]))


def _score(days, notifs, thr, cap, dedup=True, period=None):
    sub_days = [d for d in days if period is None or d["period"] == period]
    day_set = {d["business_date"] for d in sub_days}
    incidents = {d["incident_id"]: Decimal(d["exposure_eur"]) for d in sub_days if d["day_type"] == "incident" and d["incident_id"]}
    ordinary = {d["business_date"] for d in sub_days if d["day_type"] != "incident"}

    trig = [n for n in notifs if n["business_date"] in day_set and F(n["score"]) >= thr]
    by_day = {}
    for n in trig:
        by_day.setdefault(n["business_date"], []).append(n)

    rev = []
    mins = 0
    for dd in sorted(by_day):
        used = 0
        for n in sorted(by_day[dd], key=lambda r: (r["alert_time"], r["notification_id"])):
            rm = int(n["review_minutes"])
            if cap is None or used + rm <= cap:
                used += rm
                rev.append(n)
        mins += used

    inc_map, fp_map = {}, {}
    for n in rev:
        if n["incident_id"] and n["incident_id"] in incidents:
            inc_map.setdefault(n["incident_id"], []).append(n)
        else:
            fp_map.setdefault(n["alert_group_id"], []).append(n)

    dup_alerts = sum(len(v) - 1 for v in inc_map.values() if len(v) > 1) + sum(len(v) - 1 for v in fp_map.values() if len(v) > 1)
    dup_mins = sum(int(x["review_minutes"]) for v in inc_map.values() for x in v[1:]) + sum(int(x["review_minutes"]) for v in fp_map.values() for x in v[1:])
    fp_ord_days = {x["business_date"] for v in fp_map.values() for x in v if x["business_date"] in ordinary}
    tn = len(ordinary - fp_ord_days)

    if dedup:
        tp, fp, fn = len(inc_map), len(fp_map), len(incidents) - len(inc_map)
    else:
        tp = sum(len(v) for v in inc_map.values())
        fp = sum(len(v) for v in fp_map.values())
        fn = len(incidents) - len(inc_map)

    prec = _ratio(tp, tp + fp)
    rec = _ratio(tp, tp + fn)
    f1 = _f1(prec, rec)

    tot_exp = sum(incidents.values(), Decimal(0))
    caught_exp = sum((incidents[k] for k in inc_map), Decimal(0))
    missed_exp = tot_exp - caught_exp

    delays = [F(v[0]["delay_to_first_action_min"]) for k, v in sorted(inc_map.items()) if v[0]["delay_to_first_action_min"]]
    trig_inc = {n["incident_id"] for n in trig if n["incident_id"] in incidents}
    trunc_inc = sorted(trig_inc - set(inc_map))

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "duplicate_workload_alerts": dup_alerts,
        "duplicate_minutes": dup_mins,
        "reviewer_minutes_total": mins,
        "reviewer_minutes_per_day": str(F(mins, len(sub_days))),
        "total_exposure_eur": str(tot_exp),
        "caught_exposure_eur": str(caught_exp),
        "missed_exposure_eur": str(missed_exp),
        "delay_median_min": _quantile(delays, F(1, 2)),
        "delay_p90_min": _quantile(delays, F(9, 10)),
        "truncated_incidents": trunc_inc,
    }


def derive() -> dict:
    pol = json.loads((D / "policy.json").read_text(encoding="utf-8"))
    days = list(csv.DictReader(open(D / "labelled_days.csv", newline="", encoding="utf-8")))
    notifs = list(csv.DictReader(open(D / "notifications.csv", newline="", encoding="utf-8")))
    bm = json.loads((D / "benchmark_cases.json").read_text(encoding="utf-8"))

    thr0 = F(pol["default_threshold"])
    cap = int(pol["capacity_minutes_per_day"])

    sweep = {}
    for t_str in pol["threshold_grid"]:
        t = F(t_str)
        b = _score(days, notifs, t, cap, dedup=True)
        u = _score(days, notifs, t, None, dedup=True)
        b["unbounded_missed_exposure_eur"] = u["missed_exposure_eur"]
        b["capacity_penalty_eur"] = str(Decimal(b["missed_exposure_eur"]) - Decimal(u["missed_exposure_eur"]))
        sweep[t_str] = b

    # Benchmark independent derivation on test split
    cases = bm["cases"]
    train_groups = {c["group_id"] for c in cases if c["split"] == "train"}
    test_groups = {c["group_id"] for c in cases if c["split"] == "test"}
    test_cases = [c for c in cases if c["split"] == "test"]
    k = int(bm["k_trials"])
    min_gate = F(pol["min_pass_all_trials_gate"])

    bm_out = {}
    for sname, sdata in bm["systems"].items():
        tot_t = passed_t = at_least_one = all_k = crit_cnt = 0
        crit_codes = set()
        for c in test_cases:
            ts = sdata["trials"][c["case_id"]]
            cp = 0
            for t in ts:
                tot_t += 1
                if t["critical"] is not None:
                    crit_cnt += 1
                    crit_codes.add(t["critical"])
                if t["passed"] and t["critical"] is None:
                    cp += 1
                    passed_t += 1
            at_least_one += int(cp >= 1)
            all_k += int(cp == k)
        p = F(passed_t, tot_t)
        emp_at = F(at_least_one, len(test_cases))
        emp_pow = F(all_k, len(test_cases))
        naive_at = F(1) - (F(1) - p) ** k
        naive_pow = p ** k
        verdict = "REJECTED_CRITICAL" if crit_cnt > 0 else ("PASS" if emp_pow >= min_gate else "FAIL_RELIABILITY")
        bm_out[sname] = {
            "p_trial": str(p),
            "empirical_pass_at_k": str(emp_at),
            "empirical_pass_pow_k": str(emp_pow),
            "naive_indep_pass_at_k": str(naive_at),
            "naive_indep_pass_pow_k": str(naive_pow),
            "critical_failure_count": crit_cnt,
            "critical_codes": sorted(crit_codes),
            "release_verdict": verdict,
        }

    return {
        "default_dedup": _score(days, notifs, thr0, cap, dedup=True),
        "default_raw": _score(days, notifs, thr0, cap, dedup=False),
        "quiet_at_3_00": _score(days, notifs, thr0, cap, dedup=True, period="quiet"),
        "quiet_at_3_50": _score(days, notifs, F("3.50"), cap, dedup=True, period="quiet"),
        "sweep_120min": sweep,
        "group_overlap": sorted(train_groups & test_groups),
        "benchmark_test": bm_out,
    }


def _eq_str(val):
    return None if val is None else str(val)


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch23/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh and fresh["group_overlap"] == []
    print(f"stored oracle equals fresh derivation: {stored == fresh}; group overlap empty: {fresh['group_overlap'] == []}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import alert_eval as ae

    ev = ae.AlertEvaluator(D)
    eng = True

    def _cmp_sc(got, want):
        return (
            got["tp"] == want["tp"]
            and got["fp"] == want["fp"]
            and got["fn"] == want["fn"]
            and got["tn"] == want["tn"]
            and _eq_str(got["precision"]) == want["precision"]
            and _eq_str(got["recall"]) == want["recall"]
            and _eq_str(got["f1"]) == want["f1"]
            and got["duplicate_workload_alerts"] == want["duplicate_workload_alerts"]
            and got["duplicate_minutes"] == want["duplicate_minutes"]
            and got["reviewer_minutes_total"] == want["reviewer_minutes_total"]
            and str(got["missed_exposure_eur"]) == want["missed_exposure_eur"]
            and _eq_str(got["delay_median_min"]) == want["delay_median_min"]
            and _eq_str(got["delay_p90_min"]) == want["delay_p90_min"]
            and got["truncated_incidents"] == want["truncated_incidents"]
        )

    c1 = _cmp_sc(ev.evaluate(deduplicate=True), fresh["default_dedup"])
    c2 = _cmp_sc(ev.evaluate(deduplicate=False), fresh["default_raw"])
    c3 = _cmp_sc(ev.evaluate(period="quiet", deduplicate=True), fresh["quiet_at_3_00"])
    c4 = _cmp_sc(ev.evaluate("3.50", period="quiet", deduplicate=True), fresh["quiet_at_3_50"])
    eng &= c1 and c2 and c3 and c4
    print(f"  scorecard dedup={c1}, raw={c2}, quiet@3.00={c3}, quiet@3.50={c4}")

    sw = ev.threshold_sweep()
    sw_ok = True
    for r in sw:
        key = f"{float(r['threshold']):.2f}"
        w = fresh["sweep_120min"][key]
        sw_ok &= (
            r["tp"] == w["tp"]
            and r["fp"] == w["fp"]
            and r["fn"] == w["fn"]
            and r["tn"] == w["tn"]
            and str(r["missed_exposure_eur"]) == w["missed_exposure_eur"]
            and str(r["unbounded_missed_exposure_eur"]) == w["unbounded_missed_exposure_eur"]
            and str(r["capacity_penalty_eur"]) == w["capacity_penalty_eur"]
            and r["truncated_incidents"] == w["truncated_incidents"]
        )
    # Confirm capacity-binding inversion: lowering threshold from 2.50 to 2.00 INCREASES missed exposure
    by_thr = {f"{float(r['threshold']):.2f}": r for r in sw}
    sw_ok &= by_thr["2.00"]["missed_exposure_eur"] > by_thr["2.50"]["missed_exposure_eur"]
    sw_ok &= by_thr["1.50"]["missed_exposure_eur"] > by_thr["2.00"]["missed_exposure_eur"]
    eng &= sw_ok
    print(f"  capacity-binding threshold sweep agrees and shows crowding inversion: {sw_ok}")

    bm = ev.evaluate_benchmark(split="test")
    bm_ok = bm["group_split"]["ok"]
    for sname, w in fresh["benchmark_test"].items():
        g = bm["systems"][sname]
        bm_ok &= (
            str(g["p_trial"]) == w["p_trial"]
            and str(g["empirical_pass_at_k"]) == w["empirical_pass_at_k"]
            and str(g["empirical_pass_pow_k"]) == w["empirical_pass_pow_k"]
            and str(g["naive_indep_pass_at_k"]) == w["naive_indep_pass_at_k"]
            and str(g["naive_indep_pass_pow_k"]) == w["naive_indep_pass_pow_k"]
            and g["critical_failure_count"] == w["critical_failure_count"]
            and g["critical_codes"] == w["critical_codes"]
            and g["release_verdict"] == w["release_verdict"]
        )
    eng &= bm_ok
    print(f"  benchmark pass@k / pass^k / critical-failure gate agrees: {bm_ok}")

    ok = ok and eng
    print(f"CH23 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
