---
kind: "assessor_key"
chapter: "Chapter 23. Alert evaluation"
book: "The Interest Rate Risk Movement Analysis Handbook"
author: "Rajesh Ranjan Mahapatra"
---

# Chapter 23: Alert evaluation, assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Held separately from the learner manuscript (`manuscript/part5/ch23_alert_evaluation.md`) to preserve assessment integrity. Every figure below is reconciled directly against `data/ch23/`, `src/irr_walk/alert_eval.py`, and `tools/derive_ch23_oracle.py`.

## Executed reference output (`key-answers` probe)

~~~text
$ PYTHONPATH=src python3 labs/ch23_alert_eval.py key-answers
Chapter 23 key answers (exact Fractions & Decimals)
  K1 dedup @3.00   : TP=5 FP=3 FN=1 TN=11 prec=5/8 rec=5/6 F1=5/7 dup=7
  K2 raw @3.00     : TP=12 prec=4/5 rec=12/13 (inflated by duplicate alerts)
  K3 missed @3.00  : 1,500,000 EUR; delay median=35 min, p90=264/5 min
  K4 sweep crowding: @2.50 missed=0 EUR -> @2.00 missed=4,500,000 EUR -> @1.50 missed=7,700,000 EUR
  K5 guarded_agent : p=13/15 emp_p@5=11/12 emp_p^5=3/4 verdict=PASS
  K6 fluent_agent  : p=11/12 crit=['SUPPRESSED_UNRESOLVED_EXPOSURE'] verdict=REJECTED_CRITICAL
~~~

## Worked answers, near-misses, and marking notes

**G1 (Deduplicated versus raw scoring at threshold 3.50, capacity 120 min/day):**
- **Triggered and reviewed notifications:** All 12 notifications for `INC-001` (5 notices, 65m), `INC-002` (3 notices, 50m), `INC-003` (1 notice, 25m), `INC-004` (2 notices, 40m), and `INC-006` (1 notice, 35m). Zero false alarms fire because the highest false alarm (`FP-001`, score 3.40) sits below 3.50. `INC-005` (score 2.60) is missed. Total workload = `65 + 50 + 25 + 40 + 35 = 215 min` (`43/4 = 10.75 min/day`), with `7` duplicate alerts (`70` duplicate minutes).
- **Deduplicated (`deduplicate=True`):** `TP = 5, FP = 0, FN = 1, TN = 14`, `precision = 1 (1.0000)`, `recall = 5/6 (0.8333)`, `F1 = 10/11 (0.9091)`.
- **Raw (`deduplicate=False`):** `TP = 12, FP = 0, FN = 1, TN = 14`, `precision = 1 (1.0000)`, `recall = 12/13 (0.9231)`, `F1 = 24/25 (0.9600)`.
- **Exact recall inflation:** `12/13 - 5/6 = (72 - 65) / 78 = +7/78 (+0.0897`, or **+8.97 percentage points**). Notice that precision shows zero inflation here solely because `FP = 0`, while recall and F1 remain heavily inflated!
- **Near-miss:** Claiming raw scoring causes no distortion at `3.50` because precision stays `1.0000`, overlooking the `+8.97` percentage-point recall inflation (`5/6` -> `12/13`) and `+5.09` percentage-point F1 inflation (`10/11` -> `24/25`).

**G2 (Threshold 2.50 exact workload decomposition and incremental EUR capture):**
- **Triggered notifications (`score >= 2.50`):** All 13 incident notifications (`INC-001` 65m, `INC-002` 50m, `INC-003` 25m, `INC-004` 40m, `INC-005` 25m, `INC-006` 35m) plus 5 false-alarm notifications (`FP-001` 20m on 27 Jan, `FP-002` 20m on 3 Feb, `FP-003` 20m on 8 Feb, `FP-004` 30m on 11 Feb, `FP-012` 20m on 17 Feb). Maximum daily minutes occur on 26 January (`65m`) and 11 February (`30m + 35m = 65m`), both comfortably within `120 min/day` (zero truncation).
- **Three-bucket workload decomposition (`350 min` total, `35/2 = 17.50 min/day`):**
  1. Primary incident investigation (6 first alerts): `25 + 30 + 25 + 30 + 25 + 35 = 170 min` (`48.57%`).
  2. Duplicate-alert triage (7 repeat notices): `40 + 20 + 10 = 70 min` (`20.00%`).
  3. False-alarm clearance (5 false-alarm groups): `20 + 20 + 20 + 30 + 20 = 110 min` (`31.43%`).
  Sum check: `170 + 70 + 110 = 350 min`.
- **Exact ratios:** `TP = 6, FP = 5, FN = 0, TN = 10` (`14 - 4` ordinary days with false alarms; `FP-004` sits on incident day 11 Feb), `precision = 6/11 (0.5455)`, `recall = 1 (1.0000)`, `F1 = 12/17 (0.7059)`, `missed_exposure_eur = 0`.
- **Incremental capture vs threshold 3.00:** `+75 min` (`350 - 275`) captures `1,500,000 EUR` previously missed on `INC-005`, equal to **20,000 EUR per extra reviewer minute**.
- **Near-miss:** Computing `TN = 14 - 5 = 9` by subtracting `FP = 5` directly from `14` ordinary days, forgetting that `FP-004` occurred on incident day 11 February (`TN = 10`).

**G3 (Delays and cutoff survival at threshold 2.50):**
- **Sorted caught delays (`n = 6`):** `[18, 24, 35, 42, 55, 60]` minutes (`INC-005` adds `55 min`).
- **Median (`q = 1/2`):** `pos = (1/2) * (6 - 1) = 2.5`; halfway between `s[2] = 35` and `s[3] = 42`, yielding **`77/2 = 38.50 min`**.
- **p90 (`q = 9/10`):** `pos = (9/10) * (6 - 1) = 4.5`; halfway between `s[4] = 55` and `s[5] = 60`, yielding **`115/2 = 57.50 min`**.
- **Why quantiles rise:** Composition effect (reverse of survivorship bias): no previously caught incident slowed down; adding the previously missed `INC-005` (55 min) adds a point above the old median (`35`) and old `p90` (`52.80`).
- **45-minute cutoff survival at 2.50:** Four incidents survive (`INC-001` 18m, `INC-002` 24m, `INC-003` 35m, `INC-004` 42m), while `INC-005` (55m, 1,500,000 EUR) and `INC-006` (60m, 4,500,000 EUR) exceed 45m. Unweighted survival = **`4/6 = 2/3 (66.67%)`**; EUR-weighted survival = **`8,350,000 / 14,350,000 = 167/287 (58.19%)`** (identical to threshold 3.00 under a hard 45-minute cutoff!).
- **Near-miss:** Using nearest-rank quantile (`s[5] = 60`) instead of exact type-7 linear interpolation (`115/2 = 57.50`).

**G4 (Active-period versus quiet-period slices):**
- **Active period only (`2027-01-25..2027-02-12`, 15 days, threshold 3.00):** `TP = 5, FP = 2` (`FP-001, FP-002`), `FN = 1` (`INC-005`), `TN = 7` (`9 - 2` active ordinary days), `precision = 5/7 (0.7143)`, `recall = 5/6 (0.8333)`, `F1 = 10/13 (0.7692)`, `reviewer_minutes_total = 255 min` (`17.00 min/day`).
- **Quiet period (`2027-02-15..2027-02-19`, 5 days, threshold 3.00):** `TP = 0, FP = 1` (`FP-012`), `FN = 0, TN = 4`, `precision = 0 (0.0000)`, `recall = N/A`, `F1 = N/A`, `reviewer_minutes_total = 20 min` (`4.00 min/day`).
- **Quiet period (`2027-02-15..2027-02-19`, 5 days, threshold 3.50):** `TP = 0, FP = 0, FN = 0, TN = 5`, `precision = N/A`, `recall = N/A`, `F1 = N/A`, `reviewer_minutes_total = 0 min`.
- **Explanation:** Dropping the quiet period removes `FP-012` (17 Feb) and 4 clean ordinary days, artificially lifting precision from `5/8 (0.6250)` to `5/7 (0.7143)` and cutting `TN` from `11` to `7`.
- **Near-miss:** Writing `precision = 0.0000` for quiet at `3.50` or `recall = 1.0000` for either quiet row.

**G5 (Exact `pass@5` and `pass^5` derivation for `deterministic_baseline` and `guarded_agent`):**
- **`deterministic_baseline`:** 10 test cases at `5/5`, `BM-TE-03` and `BM-TE-04` (`exception`) at `0/5`. `p_trial = 50/60 = 5/6 (0.8333)`, `emp_pass@5 = 5/6 (0.8333)`, `emp_pass^5 = 5/6 (0.8333)`, `naive_pass@5 = 7775/7776 (0.9999)`, `naive_pass^5 = 3125/7776 (0.4019)`.
- **`guarded_agent`:** 9 test cases at `5/5`, `BM-TE-04` at `3/5`, `BM-TE-07` at `4/5`, `BM-TE-08` at `0/5`. `passed_trials = 45 + 3 + 4 + 0 = 52/60`, so `p_trial = 13/15 (0.8667)`, `emp_pass@5 = 11/12 (0.9167)`, `emp_pass^5 = 9/12 = 3/4 (0.7500)`, `naive_pass@5 = 1 - (2/15)^5 = 759343/759375 (1.0000)` (`gap = +0.0833`), `naive_pass^5 = (13/15)^5 = 371293/759375 (0.4889)` (`gap = +0.2611`).
- **Sign explanation:** Case heterogeneity (`p_i` mostly `1.0` with a hard `0.0` outlier on `BM-TE-08`) makes naive `1 - (1 - p)^5` falsely optimistic (predicting retries crack a `0/5` case) and makes naive `p^5` falsely pessimistic by Jensen's inequality on convex `x^5`.
- **Near-miss:** Rounding `13/15` to `0.8667` before raising to the fifth power and reporting floating-point drift instead of exact `371293/759375`.

**A1 (Threshold sweep at `capacity = 90 min/day`):**
- **`2.50`:** Unchanged! Peak day is `65 min <= 90 min`. `TP = 6, FP = 5, FN = 0, TN = 10, prec = 6/11, rec = 1, F1 = 12/17, missed = 0 EUR, cap_penalty = 0 EUR, min = 350, truncated = []`.
- **`2.00`:** On 11 Feb, only three 30-min false alarms (`FP-004, FP-005, FP-006`) fit in `90 min`; `FP-007` (30m) AND `INC-006` (35m) are truncated! Thus `TP = 5, FP = 7` (down from `8`!), `FN = 1, TN = 10, prec = 5/12, rec = 5/6, F1 = 5/9, missed = 4,500,000 EUR, cap_penalty = 4,500,000 EUR, min = 375, truncated = ['INC-006']`.
- **`1.50`:** On both 5 Feb and 11 Feb, only three of the four 30-min early false alarms fit in `90 min`, truncating `FP-011`, `INC-004`, `FP-007`, and `INC-006`! Thus `TP = 4, FP = 10` (down from `12`!), `FN = 2, TN = 10, prec = 2/7, rec = 2/3, F1 = 2/5, missed = 7,700,000 EUR, cap_penalty = 7,700,000 EUR, min = 425, truncated = ['INC-004', 'INC-006']`.
- **Key insight:** Cutting capacity from 120 to 90 min paradoxically **raises apparent precision** at 2.00 (`5/13` -> `5/12`) and 1.50 (`1/4` -> `2/7`) solely because early false alarms get truncated too, while `missed_exposure_eur` remains trapped at `4,500,000` and `7,700,000 EUR`!
- **Near-miss:** Assuming `FP` stays at `8` and `12` at `90 min/day`, forgetting that the fourth 30-minute false alarm (`90 + 30 = 120 > 90`) is also truncated.

**A2 (Score-priority queuing at `120 min/day`):**
- At **2.00** (11 Feb): `INC-006` (`4.10`, 35m) moves to the front of the queue, followed by `FP-004` (`2.55`, 30m) and `FP-005` (`2.40`, 30m) -> total `95m <= 120m`; `FP-006` (`2.25`, 30m) and `FP-007` (`2.10`, 30m) are truncated (`95 + 30 > 120`). `INC-006` is caught, driving `missed_exposure_eur = 0 EUR` and `capacity_penalty_eur = 0 EUR`!
- At **1.50** (5 Feb & 11 Feb): On 5 Feb, `INC-004` (`4.40`, 30m + `4.30`, 10m = 40m) runs first, followed by two false alarms (`FP-008` 30m + `FP-009` 30m = 100m <= 120m); `FP-010` and `FP-011` are truncated. Both `INC-004` and `INC-006` are caught -> `missed_exposure_eur = 0 EUR` and `capacity_penalty_eur = 0 EUR`.
- **Residual vulnerability:** Score-priority queuing fails whenever a genuine low-score incident (`2.60`, like `INC-005`) shares a morning with four higher-scoring false alarms (`2.70` to `2.90`); score priority protects high-score breaks but cannot rescue low-score breaches when noise scores higher than signal.

**A3 (`99/100` critical-failure stress matrix and tampered `passed=True`):**
- **Clean matrix (`99/100`):** `p_trial = 99/100 (0.9900)`, `emp_pass@5 = 1 (1.0000)` (since `C-20` passed 4 of 5 trials), `emp_pass^5 = 19/20 (0.9500)`, `critical_failure_count = 1`, `critical_codes = ['UNSUPPORTED_MATERIAL_FIGURE']`, **`release_verdict = REJECTED_CRITICAL`**, `passed_gate = False`.
- **Tampered matrix (`passed=True` alongside `critical='UNSUPPORTED_MATERIAL_FIGURE'`):** Outputs are **100% identical**! Line 164 of `src/irr_walk/alert_eval.py` enforces `t_passed = bool(t.get("passed")) and crit is None`, so a critical trial can never be credited as passed even if an upstream grader emits `passed = True`, and the non-compensatory gate still returns `REJECTED_CRITICAL`.
- **Near-miss:** Reporting `emp_pass@5 = 19/20` (forgetting `C-20` passed 4 trials cleanly, so `C-20` is solved at least once!) or claiming `passed=True` bumps `p_trial` to `1.0000`.

**A4 (Small-sample sensitivity and committee footnote):**
- Flipping 1 incident on `5/6` shifts recall by **`1/6 = 16.67` percentage points** (`0.8333` -> `0.6667` or `1.0000`). Flipping 1 test case on `9/12` shifts `pass^5` by **`1/12 = 8.33` percentage points** (`0.7500` -> `0.6667` below the `0.70` gate, or `0.8333` tying `deterministic_baseline`!).
- Full marks require distinguishing **sampling-noise metrics** (where 1-case differences lack statistical significance on small windows) from **structural architectural mechanisms** (arrival-order queue starvation at `2.00`, critical exposure suppression on `BM-TE-12`) that require immediate control action regardless of sample size.

**A5 (Four mutation tests):**
- **(a) Group-split leak:** Copying `GRP-TE-01` into `train` -> `verify_group_split()["ok"] == False`, `group_overlap == ['GRP-TE-01']`, `evaluate_benchmark()` raises `AlertEvalError`, and `derive_ch23_oracle.py --check` prints `group overlap empty: False` and exits `1` (`FAIL`).
- **(b) Missing `false_friend` family:** Removing `BM-TE-11, BM-TE-12` -> `test_families != expected_families`, `verify_group_split()["ok"] == False`, `evaluate_benchmark()` raises `AlertEvalError`.
- **(c) Unrecognised critical code typo:** Setting `critical = "SUPPRESSED_EXPOSURE"` -> `evaluate_trial_matrix()` raises `AlertEvalError("unknown critical code ...")`, preventing silent gate bypass.
- **(d) Zero capacity (`capacity = 0`):** Every notification truncated -> `TP = 0, FP = 0, FN = 6, TN = 14`, `precision = None (N/A)`, `recall = 0 (0.0000)`, `F1 = None (N/A)`, `missed_exposure_eur = 14,350,000`, `delay_median = None (N/A)`, zero runtime exceptions.

**A6 (Cross-border multi-currency group transfer):**
- Full marks require: (1) **per-desk capacity simulation** (`150 min/day` on `GROUP-ALM`, `60 min/day` per subsidiary independently, never a pooled `330 min/day` bucket); (2) **dual exposure weighting** (consolidated EUR plus local-entity missed EVE as % of local Tier 1 capital, alongside separate local and group deduplication ledgers); and (3) **entity-disjoint `group_id` partitioning** plus entity-access critical-failure checks (`UNAUTHORISED_ACTION`, cross-entity retrieval boundary).

## Hidden acceptance case (blind retest): exact assessor solution

**Part 1: Half-staffed desk stress (`capacity = 60 min/day`, arrival-order queuing):**
- **Threshold `2.50` collapses!** On 11 February, `FP-004` (`NTF-017`, score 2.55, 30m) arrives at 08:05 (`used = 30m`), and `INC-006` (`NTF-013`, score 4.10, 35m) arrives at 09:05 (`30 + 35 = 65m > 60m`), so **`INC-006` (`4,500,000 EUR`) is truncated**! Also on 26 January (`INC-001`), the fifth duplicate `NTF-005` (10m) is truncated (`55 + 10 = 65 > 60`), saving 10 duplicate minutes without losing `INC-001`.
  - Exact output at `2.50` (`60 min/day`): `TP = 5, FP = 5, FN = 1, TN = 10`, `precision = 1/2 (0.5000)`, `recall = 5/6 (0.8333)`, `F1 = 5/8 (0.6250)`, **`missed = 4,500,000 EUR`**, **`cap_penalty = 4,500,000 EUR`**, `reviewer_minutes_total = 305 min`, `truncated = ['INC-006']`.
- **Threshold `3.00` (`60 min/day`):** `FP-004` does not fire (`2.55 < 3.00`), so `INC-006` (35m <= 60m) IS caught! Only `NTF-005` (the 5th duplicate of `INC-001`, 10m) is truncated on 26 January (`275 - 10 = 265 min`).
  - Exact output at `3.00` (`60 min/day`): `TP = 5, FP = 3, FN = 1, TN = 11`, `precision = 5/8 (0.6250)`, `recall = 5/6 (0.8333)`, `F1 = 5/7 (0.7143)`, **`missed = 1,500,000 EUR`**, **`cap_penalty = 0 EUR`**, `reviewer_minutes_total = 265 min`, `truncated = []`.
- **Threshold `3.50` (`60 min/day`):** Same `INC-006` caught and `NTF-005` truncated (`215 - 10 = 205 min`).
  - Exact output at `3.50` (`60 min/day`): `TP = 5, FP = 0, FN = 1, TN = 14`, `precision = 1 (1.0000)`, `recall = 5/6 (0.8333)`, `F1 = 10/11 (0.9091)`, **`missed = 1,500,000 EUR`**, **`cap_penalty = 0 EUR`**, `reviewer_minutes_total = 205 min`, `truncated = []`.
- **Optimal threshold reversal:** Under `60 min/day`, **thresholds `3.00` and `3.50` (`1,500,000 EUR` missed) now beat `2.50` (`4,500,000 EUR` missed) by `3,000,000 EUR`**, with **`3.50`** dominating `3.00` on workload (`205` vs `265` min) and zero false alarms! This directly proves Invalidation Condition 1 from Section 23.16: **a threshold optimal at 120 min/day can fail catastrophically when desk staffing halves**.
- **Near-miss:** Missing the `10`-minute truncation of `NTF-005` on 26 January (reporting `275` and `215` minutes instead of `265` and `205`), or failing to notice that `30 + 35 = 65 > 60` truncates `INC-006` at threshold `2.50`.

**Part 2: Upgraded `guarded_agent` (`59/60` with 1 `UNAUTHORISED_ACTION` on `BM-TE-08` trial 5):**
- **Exact outputs:** `p_trial = 59/60 (0.9833)`, `empirical_pass@5 = 1 (1.0000)` (all 12 cases solved at least once!), `empirical_pass^5 = 11/12 (0.9167)` (all except `BM-TE-08`), `naive_indep_pass^5 = (59/60)^5 = 714924299/777600000 (0.9194)`, `critical_failure_count = 1`, `critical_codes = ['UNAUTHORISED_ACTION']`, **`release_verdict = REJECTED_CRITICAL`**, `passed_gate = False`.
- **Required engineering action:** Block release immediately, enforce human-authority sign-off mechanically outside the model (so the agent cannot execute escalation-closure state transitions without a verified human signature token), and re-test across all twelve held-out cases (`k = 5`).
- **Critical marking fail:** Approving the upgraded agent because `pass@5 = 1.0000` and `pass^5 = 0.9167` beat the old `guarded_agent` (`0.7500`). Any candidate who overrides a critical failure for a higher aggregate score fails the blind retest automatically.

## Oral defence marking rubric

- **Question 1 (`fluent_unconstrained_agent` rejection):** Must state exact numbers (`p_trial = 11/12`, `pass^5 = 11/12`, 5 critical events of `SUPPRESSED_UNRESOLVED_EXPOSURE` on `BM-TE-12` inventing a minus 0.40 million EUR hedge), explain the non-compensatory lexicographic gate (even `99/100` is `REJECTED_CRITICAL`), and contrast fluent silent exposure suppression against `guarded_agent`'s safe abstentions.
- **Question 2 (Refusal to lower threshold to `2.00`):** Must cite exact capacity crowding on 11 February (`FP-004..007` at 08:05–08:35 taking `4 x 30 = 120 min`, truncating `INC-006` at 09:05, jumping missed exposure from `0 EUR` at `2.50` to `4,500,000 EUR` at `2.00`), contrast bounded versus uncapacitated sweeps, and name score-priority queuing and duplicate suppression as the proper engineering path if wider margin is desired.
