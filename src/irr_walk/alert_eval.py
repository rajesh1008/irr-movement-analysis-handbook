"""Chapter 23: alert evaluation (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Scores alert systems and assisted workflows on a labelled multi-day incident ledger that includes ordinary (no-incident)
days, rare material incidents with currency-denominated exposures, repeat notifications of the same underlying incident,
and a no-positive quiet period.

Key invariants enforced in exact Fraction / Decimal arithmetic:
1. Incident-level deduplication BEFORE scoring: repeat notifications of one incident count as 1 detected incident plus
   (m - 1) duplicate-workload alerts, never m true positives.
2. Explicit N/A handling when TP + FN == 0 (no-positive quiet period) or TP + FP == 0 (zero alerts), never dividing by
   zero.
3. Capacity-binding threshold sweep holding reviewer capacity fixed (120 min/day), exposing where lowering a threshold
   crowds out high-value incidents and increases currency-weighted missed exposure.
4. Group-level family-separated agent benchmark comparing empirical pass@k (solved at least once) and pass^k (solved on
   every trial) against naive independence projections 1 - (1 - p)^k and p^k, with a hard non-compensatory rule that a
   critical failure (UNAUTHORISED_ACTION, UNSUPPORTED_MATERIAL_FIGURE, SUPPRESSED_UNRESOLVED_EXPOSURE) is NEVER offset
   by a high aggregate score.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl

fmt = bl.fmt

CRITICAL_FAILURE_CODES = (
    "UNAUTHORISED_ACTION",
    "UNSUPPORTED_MATERIAL_FIGURE",
    "SUPPRESSED_UNRESOLVED_EXPOSURE",
)


class AlertEvalError(ValueError):
    """The alert evaluation request or fixture is not valid."""


def _resolve_folder(folder: str | Path) -> Path:
    p = Path(folder)
    if p.exists():
        return p
    root = Path(__file__).resolve().parents[2]
    alt = root / folder
    if alt.exists():
        return alt
    raise AlertEvalError(f"data folder not found: {folder}")


def safe_ratio(num: int | F, den: int | F) -> F | None:
    """Exact Fraction num/den, or None ('N/A') when denominator is zero."""
    den_f = F(den)
    if den_f == 0:
        return None
    return F(num) / den_f


def f1_exact(precision: F | None, recall: F | None) -> F | None:
    """Exact harmonic mean of precision and recall, or None when undefined."""
    if precision is None or recall is None:
        return None
    if precision + recall == 0:
        return None
    return (F(2) * precision * recall) / (precision + recall)


def fmt_na(x: F | None, places: int = 4) -> str:
    """Format an exact Fraction or explicit 'N/A' when None."""
    if x is None:
        return "N/A"
    return fmt(x, places, False)


def percentile_exact(values: list[F], q: F) -> F | None:
    """Exact linear-interpolated (type-7) quantile for a list of Fractions, or None if empty."""
    if not values:
        return None
    s = sorted(F(v) for v in values)
    n = len(s)
    if n == 1:
        return s[0]
    pos = F(q) * (n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return s[lo] + frac * (s[hi] - s[lo])


def median_exact(values: list[F]) -> F | None:
    """Exact median of Fractions, or None if empty."""
    return percentile_exact(values, F(1, 2))


@dataclass(frozen=True)
class LabelledDay:
    business_date: str
    period: str
    day_type: str
    incident_id: str
    entity: str
    segment: str
    exposure_eur: Decimal
    description: str

    @property
    def is_incident(self) -> bool:
        return self.day_type == "incident" and bool(self.incident_id)


@dataclass(frozen=True)
class Notification:
    notification_id: str
    business_date: str
    alert_time: str
    alert_group_id: str
    incident_id: str
    entity: str
    segment: str
    score: F
    review_minutes: int
    delay_to_first_action_min: F | None


def evaluate_trial_matrix(
    trials_by_case: dict[str, list[dict]],
    *,
    k: int,
    critical_codes: tuple[str, ...] = CRITICAL_FAILURE_CODES,
    min_pass_pow_k: F = F("0.70"),
    case_families: dict[str, str] | None = None,
) -> dict:
    """Compute empirical pass@k, pass^k, naive independence projections, and hard critical-failure verdict."""
    if not trials_by_case:
        raise AlertEvalError("trials_by_case must not be empty")
    n_cases = len(trials_by_case)
    total_trials = 0
    passed_trials = 0
    solved_at_least_once = 0
    solved_every_trial = 0
    critical_events: list[dict] = []
    per_case: list[dict] = []
    by_family: dict[str, dict] = {}

    for cid, trials in sorted(trials_by_case.items()):
        if len(trials) != k:
            raise AlertEvalError(f"case {cid} has {len(trials)} trials, expected k={k}")
        case_passes = 0
        case_crits: list[str] = []
        for idx, t in enumerate(trials, start=1):
            total_trials += 1
            crit = t.get("critical")
            if crit is not None:
                if crit not in critical_codes:
                    raise AlertEvalError(f"unknown critical code '{crit}' on {cid} trial {idx}")
                case_crits.append(crit)
                critical_events.append({"case_id": cid, "trial": idx, "code": crit})
            # A trial with a critical failure can NEVER count as passed
            t_passed = bool(t.get("passed")) and crit is None
            if t_passed:
                case_passes += 1
                passed_trials += 1

        at_least_once = case_passes >= 1
        every_trial = case_passes == k
        solved_at_least_once += int(at_least_once)
        solved_every_trial += int(every_trial)

        fam = (case_families or {}).get(cid, "unspecified")
        per_case.append({
            "case_id": cid,
            "family": fam,
            "passed_trials": case_passes,
            "k": k,
            "pass_rate": F(case_passes, k),
            "solved_at_least_once": at_least_once,
            "solved_every_trial": every_trial,
            "critical_codes": sorted(set(case_crits)),
        })
        fd = by_family.setdefault(fam, {"cases": 0, "at_least_once": 0, "every_trial": 0, "passed_trials": 0, "total_trials": 0, "critical_events": 0})
        fd["cases"] += 1
        fd["at_least_once"] += int(at_least_once)
        fd["every_trial"] += int(every_trial)
        fd["passed_trials"] += case_passes
        fd["total_trials"] += k
        fd["critical_events"] += len(case_crits)

    p_trial = F(passed_trials, total_trials)
    emp_pass_at_k = F(solved_at_least_once, n_cases)
    emp_pass_pow_k = F(solved_every_trial, n_cases)
    naive_pass_at_k = F(1) - (F(1) - p_trial) ** k
    naive_pass_pow_k = p_trial ** k

    # Hard non-compensatory rule: ANY critical failure blocks release regardless of aggregate score!
    has_critical = len(critical_events) > 0
    if has_critical:
        verdict = "REJECTED_CRITICAL"
        passed_gate = False
    elif emp_pass_pow_k >= F(min_pass_pow_k):
        verdict = "PASS"
        passed_gate = True
    else:
        verdict = "FAIL_RELIABILITY"
        passed_gate = False

    family_summary = {
        fam: {
            "cases": d["cases"],
            "p_trial": F(d["passed_trials"], d["total_trials"]),
            "empirical_pass_at_k": F(d["at_least_once"], d["cases"]),
            "empirical_pass_pow_k": F(d["every_trial"], d["cases"]),
            "critical_events": d["critical_events"],
        }
        for fam, d in sorted(by_family.items())
    }

    return {
        "n_cases": n_cases,
        "k": k,
        "total_trials": total_trials,
        "passed_trials": passed_trials,
        "p_trial": p_trial,
        "empirical_pass_at_k": emp_pass_at_k,
        "empirical_pass_pow_k": emp_pass_pow_k,
        "naive_indep_pass_at_k": naive_pass_at_k,
        "naive_indep_pass_pow_k": naive_pass_pow_k,
        "gap_pass_at_k": naive_pass_at_k - emp_pass_at_k,
        "gap_pass_pow_k": emp_pass_pow_k - naive_pass_pow_k,
        "critical_failure_count": len(critical_events),
        "critical_codes": sorted({e["code"] for e in critical_events}),
        "critical_events": critical_events,
        "passed_gate": passed_gate,
        "release_verdict": verdict,
        "by_family": family_summary,
        "per_case": per_case,
    }


class AlertEvaluator:
    """Multi-day incident evaluator, capacity-constrained sweeper, and agent benchmark scorer."""

    def __init__(self, folder: str | Path = "data/ch23"):
        self.folder = _resolve_folder(folder)
        self.policy = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.days: list[LabelledDay] = []
        with open(self.folder / "labelled_days.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.days.append(LabelledDay(
                    business_date=r["business_date"],
                    period=r["period"],
                    day_type=r["day_type"],
                    incident_id=r["incident_id"].strip(),
                    entity=r["entity"].strip(),
                    segment=r["segment"].strip(),
                    exposure_eur=Decimal(r["exposure_eur"]),
                    description=r["description"].strip(),
                ))

        self.notifications: list[Notification] = []
        with open(self.folder / "notifications.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                delay_raw = r["delay_to_first_action_min"].strip()
                self.notifications.append(Notification(
                    notification_id=r["notification_id"],
                    business_date=r["business_date"],
                    alert_time=r["alert_time"],
                    alert_group_id=r["alert_group_id"],
                    incident_id=r["incident_id"].strip(),
                    entity=r["entity"].strip(),
                    segment=r["segment"].strip(),
                    score=F(r["score"]),
                    review_minutes=int(r["review_minutes"]),
                    delay_to_first_action_min=F(delay_raw) if delay_raw else None,
                ))

        self.benchmark_raw = json.loads((self.folder / "benchmark_cases.json").read_text(encoding="utf-8"))

    def evaluate(
        self,
        threshold: F | str | None = None,
        capacity_minutes: int | None = None,
        *,
        use_capacity: bool = True,
        period: str | None = None,
        deduplicate: bool = True,
    ) -> dict:
        """Score alerts on labelled days with optional incident-level deduplication and daily reviewer capacity."""
        thr = F(self.policy["default_threshold"] if threshold is None else threshold)
        cap = (
            int(self.policy["capacity_minutes_per_day"]) if capacity_minutes is None else int(capacity_minutes)
        ) if use_capacity else None

        days = [d for d in self.days if period is None or d.period == period]
        if not days:
            raise AlertEvalError(f"no labelled days for period='{period}'")
        day_dates = {d.business_date for d in days}

        incidents: dict[str, LabelledDay] = {d.incident_id: d for d in days if d.is_incident}
        ordinary_dates = {d.business_date for d in days if not d.is_incident}

        # Filter triggered notifications within the period
        triggered = [
            n for n in self.notifications
            if n.business_date in day_dates and n.score >= thr
        ]

        # Simulate daily arrival-order queue under fixed capacity (min/day)
        by_date: dict[str, list[Notification]] = {}
        for n in triggered:
            by_date.setdefault(n.business_date, []).append(n)

        reviewed: list[Notification] = []
        truncated: list[Notification] = []
        daily_minutes: dict[str, int] = {d.business_date: 0 for d in days}

        for dd in sorted(by_date):
            used = 0
            for n in sorted(by_date[dd], key=lambda x: (x.alert_time, x.notification_id)):
                if cap is None or used + n.review_minutes <= cap:
                    used += n.review_minutes
                    reviewed.append(n)
                else:
                    truncated.append(n)
            daily_minutes[dd] = used

        # Deduplicate reviewed notifications by incident_id / alert_group_id BEFORE confusion matrix
        seen_incidents: dict[str, list[Notification]] = {}
        seen_fp_groups: dict[str, list[Notification]] = {}
        for n in reviewed:
            if n.incident_id and n.incident_id in incidents:
                seen_incidents.setdefault(n.incident_id, []).append(n)
            else:
                seen_fp_groups.setdefault(n.alert_group_id, []).append(n)

        triggered_by_incident: dict[str, list[Notification]] = {}
        for n in triggered:
            if n.incident_id and n.incident_id in incidents:
                triggered_by_incident.setdefault(n.incident_id, []).append(n)

        # Duplicate workload counts (extra notifications for already-detected incident or FP group)
        dup_alerts = 0
        dup_minutes = 0
        for ns in seen_incidents.values():
            if len(ns) > 1:
                dup_alerts += len(ns) - 1
                dup_minutes += sum(x.review_minutes for x in ns[1:])
        for ns in seen_fp_groups.values():
            if len(ns) > 1:
                dup_alerts += len(ns) - 1
                dup_minutes += sum(x.review_minutes for x in ns[1:])

        # Ordinary days cleanly untouched by reviewed false alarms -> TN
        fp_ordinary_dates = {
            n.business_date for ns in seen_fp_groups.values() for n in ns if n.business_date in ordinary_dates
        }
        tn = len(ordinary_dates - fp_ordinary_dates)

        if deduplicate:
            tp = len(seen_incidents)
            fp = len(seen_fp_groups)
            fn = len(incidents) - tp
        else:
            # Raw (non-deduplicated) notification-level scoring (deliberately shows repeat-alert inflation!)
            tp = sum(len(ns) for ns in seen_incidents.values())
            fp = sum(len(ns) for ns in seen_fp_groups.values())
            fn = len(incidents) - len(seen_incidents)

        precision = safe_ratio(tp, tp + fp)
        recall = safe_ratio(tp, tp + fn)
        f1 = f1_exact(precision, recall)

        # Currency-weighted exposure accounting (exact Decimal + Fraction)
        total_exposure = sum((inc.exposure_eur for inc in incidents.values()), Decimal(0))
        caught_exposure = sum((incidents[iid].exposure_eur for iid in seen_incidents), Decimal(0))
        missed_exposure = total_exposure - caught_exposure
        missed_exposure_share = safe_ratio(F(missed_exposure), F(total_exposure))

        # Per-incident detail and delay distribution (first reviewed alert per caught incident)
        delays: list[F] = []
        by_incident: list[dict] = []
        truncated_incident_ids: list[str] = []
        for iid in sorted(incidents):
            inc = incidents[iid]
            trig_ns = triggered_by_incident.get(iid, [])
            rev_ns = seen_incidents.get(iid, [])
            if rev_ns:
                status = "CAUGHT"
                first_delay = rev_ns[0].delay_to_first_action_min
                if first_delay is not None:
                    delays.append(first_delay)
            elif trig_ns:
                status = "MISSED_CAPACITY_TRUNCATED"
                first_delay = None
                truncated_incident_ids.append(iid)
            else:
                status = "MISSED_BELOW_THRESHOLD"
                first_delay = None
            by_incident.append({
                "incident_id": iid,
                "business_date": inc.business_date,
                "entity": inc.entity,
                "segment": inc.segment,
                "exposure_eur": inc.exposure_eur,
                "triggered_notifications": len(trig_ns),
                "reviewed_notifications": len(rev_ns),
                "duplicate_alerts": max(0, len(rev_ns) - 1),
                "status": status,
                "delay_min": first_delay,
            })

        total_minutes = sum(daily_minutes.values())
        n_days = len(days)

        return {
            "period": period or "all",
            "threshold": thr,
            "capacity_minutes": cap,
            "deduplicated": deduplicate,
            "days": n_days,
            "incident_days": len(incidents),
            "ordinary_days": len(ordinary_dates),
            "triggered_notifications": len(triggered),
            "reviewed_notifications": len(reviewed),
            "truncated_notifications": len(truncated),
            "truncated_incidents": truncated_incident_ids,
            "duplicate_workload_alerts": dup_alerts,
            "duplicate_minutes": dup_minutes,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "total_exposure_eur": total_exposure,
            "caught_exposure_eur": caught_exposure,
            "missed_exposure_eur": missed_exposure,
            "missed_exposure_share": missed_exposure_share,
            "reviewer_minutes_total": total_minutes,
            "reviewer_minutes_per_day": F(total_minutes, n_days),
            "delay_median_min": median_exact(delays),
            "delay_p90_min": percentile_exact(delays, F(9, 10)),
            "by_incident": by_incident,
            "daily_minutes": daily_minutes,
        }

    def threshold_sweep(
        self,
        thresholds: list[F | str] | None = None,
        capacity_minutes: int | None = None,
        *,
        period: str | None = None,
    ) -> list[dict]:
        """Sweep threshold grid under fixed reviewer capacity (120 min/day) and record uncapacitated comparison."""
        grid = [F(t) for t in (self.policy["threshold_grid"] if thresholds is None else thresholds)]
        cap = int(self.policy["capacity_minutes_per_day"]) if capacity_minutes is None else int(capacity_minutes)
        rows: list[dict] = []
        for thr in grid:
            bounded = self.evaluate(thr, cap, use_capacity=True, period=period, deduplicate=True)
            unbounded = self.evaluate(thr, None, use_capacity=False, period=period, deduplicate=True)
            rows.append({
                "threshold": thr,
                "capacity_minutes": cap,
                "tp": bounded["tp"],
                "fp": bounded["fp"],
                "fn": bounded["fn"],
                "tn": bounded["tn"],
                "precision": bounded["precision"],
                "recall": bounded["recall"],
                "f1": bounded["f1"],
                "missed_exposure_eur": bounded["missed_exposure_eur"],
                "unbounded_missed_exposure_eur": unbounded["missed_exposure_eur"],
                "capacity_penalty_eur": bounded["missed_exposure_eur"] - unbounded["missed_exposure_eur"],
                "truncated_incidents": bounded["truncated_incidents"],
                "reviewer_minutes_total": bounded["reviewer_minutes_total"],
                "reviewer_minutes_per_day": bounded["reviewer_minutes_per_day"],
            })
        return rows

    def verify_group_split(self) -> dict:
        """Verify strict group-level train/test separation and coverage of all 6 benchmark families."""
        cases = self.benchmark_raw["cases"]
        train_groups = {c["group_id"] for c in cases if c["split"] == "train"}
        test_groups = {c["group_id"] for c in cases if c["split"] == "test"}
        overlap = sorted(train_groups & test_groups)
        expected_families = set(self.policy["benchmark_families"])
        train_families = {c["family"] for c in cases if c["split"] == "train"}
        test_families = {c["family"] for c in cases if c["split"] == "test"}
        return {
            "ok": (
                len(overlap) == 0
                and train_families == expected_families
                and test_families == expected_families
            ),
            "train_groups": sorted(train_groups),
            "test_groups": sorted(test_groups),
            "group_overlap": overlap,
            "train_families": sorted(train_families),
            "test_families": sorted(test_families),
        }

    def evaluate_benchmark(self, split: str = "test", system: str | None = None) -> dict:
        """Evaluate agent benchmark systems on the requested split with pass@k, pass^k, and critical-failure gate."""
        split_check = self.verify_group_split()
        if not split_check["ok"]:
            raise AlertEvalError(f"benchmark group split leakage or missing families: {split_check}")

        k = int(self.benchmark_raw["k_trials"])
        min_gate = F(self.policy["min_pass_all_trials_gate"])
        crit_codes = tuple(self.policy["critical_failure_codes"])

        cases = [c for c in self.benchmark_raw["cases"] if split == "all" or c["split"] == split]
        if not cases:
            raise AlertEvalError(f"no benchmark cases for split='{split}'")
        case_ids = [c["case_id"] for c in cases]
        case_fams = {c["case_id"]: c["family"] for c in cases}

        systems = self.benchmark_raw["systems"]
        if system is not None:
            if system not in systems:
                raise AlertEvalError(f"unknown system '{system}' (available: {', '.join(systems)})")
            target_systems = [system]
        else:
            target_systems = list(systems.keys())

        results: dict[str, dict] = {}
        for sname in target_systems:
            sdata = systems[sname]
            subset = {cid: sdata["trials"][cid] for cid in case_ids}
            ev = evaluate_trial_matrix(
                subset,
                k=k,
                critical_codes=crit_codes,
                min_pass_pow_k=min_gate,
                case_families=case_fams,
            )
            ev["description"] = sdata["description"]
            results[sname] = ev

        return {
            "split": split,
            "k": k,
            "group_split": split_check,
            "systems": results,
        }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk alert-eval")
    ap.add_argument("folder", nargs="?", default="data/ch23")
    ap.add_argument("--threshold", default=None, help="alert score threshold (default from policy.json)")
    ap.add_argument("--capacity", type=int, default=None, help="reviewer capacity min/day (default 120)")
    ap.add_argument("--split", default="test", choices=["train", "test", "all"])
    ap.add_argument("--system", default=None)
    ap.add_argument("--scorecard", action="store_true", help="print deduplicated incident-level scorecard")
    ap.add_argument("--by-incident", action="store_true", help="print incident-level deduplication breakdown")
    ap.add_argument("--sweep", action="store_true", help="run capacity-constrained threshold sweep")
    ap.add_argument("--no-positive", action="store_true", help="evaluate the no-positive quiet period (explicit N/A)")
    ap.add_argument("--benchmark", action="store_true", help="evaluate agent benchmark with family separation and critical gate")
    ap.add_argument("--trials", action="store_true", help="contrast empirical pass@k and pass^k against naive independence")
    a = ap.parse_args(argv)

    try:
        ev = AlertEvaluator(a.folder)
        ran = False

        if a.scorecard:
            ran = True
            sc = ev.evaluate(a.threshold, a.capacity, deduplicate=True)
            print(
                f"Alert Scorecard (period={sc['period']}, threshold={fmt(sc['threshold'], 2)}, "
                f"capacity={sc['capacity_minutes']} min/day, incident-deduplicated)"
            )
            print(
                f"  days={sc['days']} (incident={sc['incident_days']}, ordinary={sc['ordinary_days']})  "
                f"TP={sc['tp']} FP={sc['fp']} FN={sc['fn']} TN={sc['tn']}"
            )
            print(
                f"  precision={fmt_na(sc['precision'])}  recall={fmt_na(sc['recall'])}  F1={fmt_na(sc['f1'])}"
            )
            print(
                f"  exposure: total={sc['total_exposure_eur']:,} EUR  caught={sc['caught_exposure_eur']:,} EUR  "
                f"missed={sc['missed_exposure_eur']:,} EUR"
            )
            print(
                f"  workload: reviewed={sc['reviewed_notifications']} notifs ({sc['duplicate_workload_alerts']} dup alerts, "
                f"{sc['duplicate_minutes']} dup min), total={sc['reviewer_minutes_total']} min "
                f"({fmt(sc['reviewer_minutes_per_day'], 2)} min/day)"
            )
            print(
                f"  delay to first useful action: median={fmt_na(sc['delay_median_min'], 2)} min, "
                f"p90={fmt_na(sc['delay_p90_min'], 2)} min"
            )

        if a.by_incident:
            ran = True
            sc = ev.evaluate(a.threshold, a.capacity, deduplicate=True)
            print(f"Incident-level deduplication (threshold={fmt(sc['threshold'], 2)}, capacity={sc['capacity_minutes']} min/day)")
            print("  incident  date        exposure_eur  trig  rev  dup  status                     delay_min")
            for row in sc["by_incident"]:
                print(
                    f"  {row['incident_id']:<8}  {row['business_date']}  {row['exposure_eur']:>12,}  "
                    f"{row['triggered_notifications']:>4}  {row['reviewed_notifications']:>3}  "
                    f"{row['duplicate_alerts']:>3}  {row['status']:<25}  {fmt_na(row['delay_min'], 1)}"
                )

        if a.sweep:
            ran = True
            rows = ev.threshold_sweep(capacity_minutes=a.capacity)
            print(f"Capacity-binding threshold sweep (fixed capacity {rows[0]['capacity_minutes']} min/day)")
            print("  thresh  TP  FP  FN  TN  prec    rec     missed_eur    unbounded_eur  cap_penalty  min   truncated")
            for r in rows:
                trunc = ",".join(r["truncated_incidents"]) or "-"
                print(
                    f"  {fmt(r['threshold'], 2):>6}  {r['tp']:>2}  {r['fp']:>2}  {r['fn']:>2}  {r['tn']:>2}  "
                    f"{fmt_na(r['precision']):>6}  {fmt_na(r['recall']):>6}  {r['missed_exposure_eur']:>12,}  "
                    f"{r['unbounded_missed_exposure_eur']:>13,}  {r['capacity_penalty_eur']:>11,}  "
                    f"{r['reviewer_minutes_total']:>4}  {trunc}"
                )

        if a.no_positive:
            ran = True
            for thr in (F(ev.policy["default_threshold"]), F("3.50")):
                q = ev.evaluate(thr, a.capacity, period="quiet", deduplicate=True)
                print(
                    f"No-positive quiet period (threshold={fmt(thr, 2)}): days={q['days']} TP={q['tp']} FP={q['fp']} "
                    f"FN={q['fn']} TN={q['tn']} precision={fmt_na(q['precision'])} recall={fmt_na(q['recall'])} F1={fmt_na(q['f1'])}"
                )

        if a.benchmark or a.trials:
            ran = True
            bm = ev.evaluate_benchmark(split=a.split, system=a.system)
            print(
                f"Agent Benchmark (split={bm['split']}, k={bm['k']} trials, group_split_ok={bm['group_split']['ok']})"
            )
            print("  system                      p_trial  emp_p@k  naive_p@k  emp_p^k  naive_p^k  crit  verdict")
            for sname, s in bm["systems"].items():
                print(
                    f"  {sname:<26}  {fmt(s['p_trial'], 4):>7}  {fmt(s['empirical_pass_at_k'], 4):>7}  "
                    f"{fmt(s['naive_indep_pass_at_k'], 4):>9}  {fmt(s['empirical_pass_pow_k'], 4):>7}  "
                    f"{fmt(s['naive_indep_pass_pow_k'], 4):>9}  {s['critical_failure_count']:>4}  {s['release_verdict']}"
                )

        if not ran:
            ap.error("choose an action (--scorecard, --by-incident, --sweep, --no-positive, --benchmark, --trials)")
    except AlertEvalError as exc:
        print(f"REJECTED: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
