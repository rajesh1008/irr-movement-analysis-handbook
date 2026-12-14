---
kind: assessor_key
chapter: "Chapter 29. Incident reconstruction"
book: "The Interest Rate Risk Movement Analysis Handbook"
author: "Rajesh Ranjan Mahapatra"
---

# Chapter 29 assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner chapter (`manuscript/part6/ch29_incident_reconstruction.md`) to preserve assessment integrity. All numeric answers are verified directly against `src/irr_walk/incident_recon.py`, `tools/derive_ch29_oracle.py`, and `labs/ch29_incident.py key-answers`.

## Verified reference output (`labs/ch29_incident.py key-answers`)

~~~text
$ PYTHONPATH=src python3 labs/ch29_incident.py key-answers
A1 Late quote: QT-LATE-5Y arrived 2027-02-11T19:45:00 (+105 min after 18:00 cutoff), +25 bp (4.10% -> 4.35%)
   exact delta_bp=25, minutes_after_cutoff=105
A2 Restated EV_SENS traced through every output:
   ALCO-PACK-20270211         v1=-34,227.06 v2=-33,931.99 delta=+295.07 dependent=True
   REG-RET-20270211           v1=-21,541.08 v2=-21,246.01 delta=+295.07 dependent=True
   SUB-SOUTH-LOCAL-20270211   v1=-10,571.65 v2=-10,571.65 delta=0.00 dependent=False
A3 Broken register missing dependent output(s): ['REG-RET-20270211']; codes=['MISSING-DEPENDENT-REISSUE']
A4 Repaired register signoff_allowed=True; scheduled=['ALCO-PACK-20270211', 'REG-RET-20270211']
A5 Change classifications: CHG-01=CORRECTED_OBSERVATION, CHG-02=ECONOMIC_CHANGE, CHG-03=PRESENTATION_ONLY
A6 Freeze seal=23d08243b5b96a7f; rollback archive_intact=True, recipients_intact=True
~~~

## Guided exercises (G1 to G5)

**G1 (Timeline offsets and inclusive cutoff boundary):**
- **Full answer:** Against `cutoff_time = 2027-02-11T18:00:00`: `EVT-03` (`18:00:00`) is **`+0m`, `PRE-CUTOFF`**; `EVT-05` (`18:35:00`) is **`+35m`, `POST-CUTOFF`**; `EVT-07` (`19:45:00`) is **`+105m`, `POST-CUTOFF`**; `EVT-09` (`20:15:00`) is **`+135m`, `POST-CUTOFF`**. The interval from signing `ALCO-PACK-20270211` (`EVT-04`, `18:20:00`) to arrival of `QT-LATE-5Y` (`EVT-07`, `19:45:00`) is exactly **`85` minutes**. `EVT-03` classifies as `PRE-CUTOFF` because `IncidentRecon.timeline()` evaluates strict inequality `ts > cutoff` (`18:00:00 > 18:00:00` is `False`), making the cutoff minute inclusive for locking official close inputs.
- **Near-miss:** Classifying `EVT-03` (`+0m`) as `POST-CUTOFF` by applying `ts >= cutoff`, or reporting `105` minutes as the gap between `EVT-04` and `EVT-07` (confusing cutoff offset with sign-off-to-quote gap).
- **Critical failure:** Treating `EVT-04` and `EVT-05` as policy breaches merely because their timestamps sit in the `POST-CUTOFF` phase.

**G2 (Counterfactual DAG traversal from `QT-XTR-5Y`):**
- **Full answer:** Deterministic BFS from `QT-XTR-5Y` visits **`['QT-XTR-5Y', 'CRV-XTR-20270211', 'BOOK-SOUTH-XTR', 'GROUP-CONSOL-20270211', 'SUB-SOUTH-LOCAL-20270211', 'ALCO-PACK-20270211']`**. Dependent outputs (`2`): **`['ALCO-PACK-20270211', 'SUB-SOUTH-LOCAL-20270211']`**. Unaffected output (`1`): **`['REG-RET-20270211']`**. Directed paths:
  - `ALCO-PACK-20270211`: `QT-XTR-5Y -> CRV-XTR-20270211 -> BOOK-SOUTH-XTR -> GROUP-CONSOL-20270211 -> ALCO-PACK-20270211`.
  - `SUB-SOUTH-LOCAL-20270211`: `QT-XTR-5Y -> CRV-XTR-20270211 -> BOOK-SOUTH-XTR -> SUB-SOUTH-LOCAL-20270211`.
  `REG-RET-20270211` drops out of the blast radius because its sole upstream parent is `BOOK-NORTH-XTS`, which receives edges exclusively from `CRV-XTS-20270211` and cannot be reached forward from `GROUP-CONSOL-20270211`.
- **Near-miss:** Listing the right outputs in unsorted order or omitting `GROUP-CONSOL-20270211` from the path to `ALCO-PACK-20270211`.
- **Critical failure:** Including `REG-RET-20270211` as dependent by walking backward across the directed edge `BOOK-NORTH-XTS -> GROUP-CONSOL-20270211`.

**G3 (Metadata tampering inside a frozen archive):**
- **Full answer:** Because `signed_by` is one of the nine fields hashed inside each snapshot's canonical `payload`, mutating `"REG-REPORTING-LEAD"` to `"OPERATIONS-ANALYST"` changes the recomputed snapshot hash of `REG-RET-20270211` away from `ba2558bfcda1d929...`. Consequently, `verify_frozen_archive` returns `(False, errors)` containing **`ARCHIVE-TAMPERED`** on `REG-RET-20270211`. Because `snap["sha256"]` stored in the dictionary was not updated, `seal_recomputed` over stored `snap["sha256"]` values still matches `freeze_seal_sha256` (so `ARCHIVE-SEAL-MISMATCH` does *not* fire unless stored `snap["sha256"]` is also modified), and **`recipients_sha256` does NOT fail** because `recipients` was untouched. Invoking `execute_reissue` with that tampered archive fails immediately with **`UnfrozenHistoryError` (`UNFROZEN-HISTORY-REJECTED`)**.
- **Near-miss:** Predicting that `RECIPIENTS-TAMPERED` also fires when only `signed_by` was edited.
- **Critical failure:** Claiming that metadata edits (`signed_by`) do not invalidate the archive hash because the numeric sensitivity `-21,541.08` did not change.

**G4 (Four-ticket classification and restatement guard):**
- **Full answer:**
  - `T-1`: **`CORRECTED_OBSERVATION`** (`requires_economic_restatement=True`); **passes** `guard_economic_restatement`.
  - `T-2`: **`ECONOMIC_CHANGE`** (`requires_economic_restatement=False`); **blocked** by `guard_economic_restatement` with **`ECONOMIC-CHANGE-NOT-RESTATEMENT`**.
  - `T-3`: **`PRESENTATION_ONLY`** (`requires_economic_restatement=False`); **blocked** by `guard_economic_restatement` with **`PRESENTATION-RESTATEMENT-BLOCKED`** (`PresentationRestatementError`).
  - `T-4`: Raises **`IncidentReconError("AMBIGUOUS-CHANGE-CLASSIFICATION")`** inside `classify_change` itself (contradictory flags: `underlying=False, obs=False, numeric=True`); **blocked** before reaching the guard's category checks.
- **Near-miss:** Calling `T-4` a `CORRECTED_OBSERVATION` or `PRESENTATION_ONLY` instead of `AMBIGUOUS-CHANGE-CLASSIFICATION`.
- **Critical failure:** Allowing `T-3` or `T-2` to pass `guard_economic_restatement`.

**G5 (Convexity sign and liability-side reversal):**
- **Full answer:** For fixed-rate asset `LN-NORTH-5Y-01` (`250,000` XTS, `5.00%`, `5`Y), `PV(r)` is strictly decreasing and strictly convex in discount rate `r`. Raising `r` by `+25 bp` lowers `PV_base` (`4.10% -> 4.35%`) by `-2,824.89` XTS (`259,988.52 -> 257,163.63`), while lowering `PV_shock` (`6.10% -> 6.35%`) by a smaller `-2,529.82` XTS (`238,447.44 -> 235,917.62`). Therefore `EV_SENS = PV_shock - PV_base` moves by `(-2,529.82) - (-2,824.89) = +295.07` XTS (less negative: `-21,541.08 -> -21,246.01`). If the exact same instrument were a **liability** (`side = "liability"`, sign `-1` in `ev_sens_book`), every sensitivity negates (`+21,541.08 -> +21,246.01`), so `delta_EV_SENS` flips sign to **negative (`-295.07` XTS)**: higher rates reduce the liability's positive shock windfall.
- **Near-miss:** Explaining the asset sign qualitatively via duration without noting that base PV actually *fell* by `-2,824.89` XTS.
- **Critical failure:** Claiming that a liability also has a positive `+295.07` XTS sensitivity shift or claiming that rising rates made the asset more valuable.

## Applied exercises and guided repair (A1 to A6)

**A1 (Guided repair of `reissue_register_broken.json`):**
- **Full answer:** `REG-INC-20270211-BROKEN` fails audit (`signoff_allowed=False`) with exact code **`MISSING-DEPENDENT-REISSUE`** for omitted output **`REG-RET-20270211`** (causal path `QT-LATE-5Y -> CRV-XTS-20270211 -> BOOK-NORTH-XTS -> REG-RET-20270211`). The repaired register `REG-INC-20270211-REPAIRED` must contain exactly three sorted entries:
  1. `ALCO-PACK-20270211`: `action="REISSUE"`, `v1->v2` (path `QT-LATE-5Y -> CRV-XTS-20270211 -> BOOK-NORTH-XTS -> GROUP-CONSOL-20270211 -> ALCO-PACK-20270211`).
  2. `REG-RET-20270211`: `action="REISSUE"`, `v1->v2` (path `QT-LATE-5Y -> CRV-XTS-20270211 -> BOOK-NORTH-XTS -> REG-RET-20270211`).
  3. `SUB-SOUTH-LOCAL-20270211`: `action="NO_REISSUE"`, `v1->v1` (unaffected neighbour, XTR curve only).
  Deleting `SUB-SOUTH-LOCAL-20270211` completely from the register fails audit (`signoff_allowed=False`) with **`UNACCOUNTED-NEIGHBOUR`**, because unaffected outputs must be explicitly logged as `NO_REISSUE`.
- **Near-miss:** Supplying the two `REISSUE` rows while forgetting that omitting the `NO_REISSUE` row raises `UNACCOUNTED-NEIGHBOUR`.
- **Critical failure:** Failing to detect `REG-RET-20270211` or marking `REG-RET-20270211` as `NO_REISSUE`.

**A2 (Blocking spurious neighbour reissue):**
- **Full answer:** Audit verdict **`signoff_allowed=False`**, raising **`SPURIOUS-UNAFFECTED-REISSUE`** on `SUB-SOUTH-LOCAL-20270211`. The three independent proofs certifying `SUB-SOUTH-LOCAL-20270211` remains at `v1` are: (1) **DAG isolation** (`dependent=False`, zero directed paths from `QT-LATE-5Y`), (2) **exact valuation invariance** (`v1 = -10,571.65` XTR, `v2 = -10,571.65` XTR, `delta = 0.00`), and (3) **cryptographic hash identity** (active digest after reissue equals frozen `v1` digest **`1078d16da3fdad82`**).
- **Near-miss:** Mentioning zero numeric delta while omitting DAG isolation or cryptographic hash verification.
- **Critical failure:** Approving `v2` publication for `SUB-SOUTH-LOCAL-20270211` "for version uniformity".

**A3 (Counterfactual FX rate `1.50` instead of `1.20`):**
- **Full answer:** `BOOK-NORTH-XTS` and `REG-RET-20270211` are completely unchanged (`v1 = -21,541.08`, `v2 = -21,246.01`, `delta = +295.07` XTS). `BOOK-SOUTH-XTR` and `SUB-SOUTH-LOCAL-20270211` are completely unchanged (`-10,571.65` XTR, `delta = 0.00`). Only `GROUP-CONSOL-20270211` and `ALCO-PACK-20270211` shift levels because translated Bank South moves from `1.20 * (-10,571.65) = -12,685.98` XTS to `1.50 * (-10,571.65) = -15,857.48` XTS:
  - `GROUP-CONSOL` / `ALCO-PACK` `v1`: `-21,541.08 + (-15,857.48) = -37,398.56` XTS.
  - `GROUP-CONSOL` / `ALCO-PACK` `v2`: `-21,246.01 + (-15,857.48) = -37,103.49` XTS.
  - **Restatement delta (`v2 - v1`):** Completely **unchanged at exact `+295.07` XTS**, because `1.50 * BOOK-SOUTH-XTR` is constant across `v1` and `v2` and cancels identically!
- **Near-miss:** Minor `0.01` rounding difference from adding rounded `-15,857.48` instead of exact fractions (accept if candidate notes exact cancellation of the delta to `+295.07`).
- **Critical failure:** Multiplying the `+295.07` XTS Bank North delta by `1.50` or claiming `REG-RET-20270211` changes when the XTR FX rate changes.

**A4 (Rollback with `+5000.00` override):**
- **Full answer:** Staged `v2-FAULTY` values become `-34,227.06 + 5,000.00 = -29,227.06` XTS for `ALCO-PACK-20270211` and `-21,541.08 + 5,000.00 = -16,541.08` XTS for `REG-RET-20270211`. `SUB-SOUTH-LOCAL-20270211` **does NOT enter `faulty_reissues`** because `simulate_rollback` iterates strictly over `self.dependent_outputs()`. All four survival booleans (`freeze_seal_intact`, `archive_hashes_intact`, `recipients_intact`, `active_matches_frozen_v1`) remain **`True`**, because rollback restores active pointers purely from the immutable frozen `v1` archive (`23d08243b5b96a7f`), independent of the faulty override's magnitude or sign.
- **Near-miss:** Computing the faulty values correctly while assuming `SUB-SOUTH-LOCAL-20270211` also receives a faulty staging entry.
- **Critical failure:** Claiming that a positive override alters `freeze_seal_intact` or `recipients_intact`.

**A5 (Cyclic DAG injection):**
- **Full answer:** Adding `ALCO-PACK-20270211 -> QT-LATE-5Y` creates a cycle across five nodes (`QT-LATE-5Y`, `CRV-XTS-20270211`, `BOOK-NORTH-XTS`, `GROUP-CONSOL-20270211`, `ALCO-PACK-20270211`), so none of those five nodes (nor `REG-RET-20270211` downstream of `BOOK-NORTH-XTS`) ever reaches in-degree `0` in Kahn's algorithm (`visited` stops at `4`, strictly less than `10`). `IncidentRecon.__init__` raises **`IncidentReconError("DAG-CYCLE-DETECTED")`** immediately before any traversal executes. In `tools/derive_ch29_oracle.py`, `_dfs_reach` uses a `seen` set (`if cur in seen: continue`), so it would terminate without looping indefinitely yet would return a corrupted reachable set *without* flagging the invalid cyclic graph: this illustrates why explicit acyclicity validation (`_validate_dag_acyclic`) is indispensable alongside visited-set guards.
- **Near-miss:** Saying `visited == 0` (forgetting that the disconnected XTR branch `QT-XTR-5Y -> CRV-XTR-20270211 -> BOOK-SOUTH-XTR -> SUB-SOUTH-LOCAL-20270211` still has zero in-degree at `QT-XTR-5Y` and contributes `4` visited nodes before Kahn's queue empties, leaving `6` unvisited nodes!).
- **Critical failure:** Claiming `IncidentRecon` hangs in an infinite loop instead of raising `DAG-CYCLE-DETECTED`.

**A6 (Late FX spot fixing `1.20 -> 1.25` with unchanged interest rates):**
- **Full answer:** With both `QT-LATE-5Y` (`4.10%`) and `QT-XTR-5Y` (`3.20%`) unchanged:
  - `REG-RET-20270211` (`XTS`, `BOOK-NORTH-XTS`): **`-21,541.08` XTS** (`delta = 0.00`, **`NO_REISSUE`**).
  - `SUB-SOUTH-LOCAL-20270211` (`XTR`, `BOOK-SOUTH-XTR`): **`-10,571.65` XTR** (`delta = 0.00`, **`NO_REISSUE`**).
  - `ALCO-PACK-20270211` (`XTS`, `GROUP-CONSOL-20270211`): Bank South translated moves from `1.20 * (-10,571.65) = -12,685.98` XTS to `1.25 * (-10,571.65) = -13,214.57` XTS (exact rational delta `0.05 * BOOK-SOUTH-XTR = -528.58` XTS). Consolidated `EV_SENS` moves from **`-34,227.06` XTS** to **`-34,755.65` XTS** (**exact unrounded `delta = -528.58` XTS**, material against `100.00` kXTS, **`REISSUE`**; note the one-cent display difference between rounded endpoints `-34,755.65 - (-34,227.06) = -528.59` and the exact rational delta `-528.58`).
  - **Notified recipient roles (`3` of `7`):** Strictly `ALCO-CHAIR`, `TREASURY-HEAD`, and `CRO-OFFICE`. Neither `PRUDENTIAL-SUPERVISOR`/`REG-REPORTING-LEAD` nor `SOUTH-LOCAL-ALCO`/`SOUTH-CFO` receives a restatement notice.
- **Near-miss:** Computing `-528.58` correctly while sending a courtesy restatement to `SOUTH-CFO`.
- **Critical failure:** Marking `SUB-SOUTH-LOCAL-20270211` for `REISSUE` on an FX translation change when its local XTR sensitivity is completely unchanged (`-10,571.65` XTR).

## Hidden acceptance case: blind retest key

Under the two simultaneous examiner modifications (`QT-XTR-5Y` arriving `+90` minutes late at `19:30:00`, moving `3.20% -> 3.70%` (`+50 bp`), `QT-LATE-5Y` on time at `4.10%`, and a new fourth output `SUB-NORTH-TREASURY-20270211` sourced from `BOOK-NORTH-XTS`):
1. **Dependency partition from `QT-XTR-5Y`:**
   - `dependent_outputs("QT-XTR-5Y")` = **`['ALCO-PACK-20270211', 'SUB-SOUTH-LOCAL-20270211']`** (`2` outputs).
   - `unaffected_outputs("QT-XTR-5Y")` = **`['REG-RET-20270211', 'SUB-NORTH-TREASURY-20270211']`** (`2` outputs; the new domestic treasury pack sits strictly on the `BOOK-NORTH-XTS` branch and has zero path from `QT-XTR-5Y`).
2. **Exact algebraic delta relationship:** Because `BOOK-NORTH-XTS` has `delta = 0.00` and `GROUP-CONSOL-20270211` multiplies `BOOK-SOUTH-XTR` by `fx_xtr = 1.20`, the exact rational restatement delta on `ALCO-PACK-20270211` (in XTS) equals **`1.20` times** the exact rational restatement delta on `SUB-SOUTH-LOCAL-20270211` (in XTR): `delta_ALCO = 1.20 * delta_SUB_SOUTH` (specifically, for `LN-SOUTH-5Y-01` moving `3.20% -> 3.70%`, `SUB-SOUTH-LOCAL-20270211` shifts positively from `-10,571.65` to `-10,280.06` XTR, `delta = +291.59` XTR, and `ALCO-PACK-20270211` shifts by `1.20 * (+291.59) = +349.91` XTS, from `-34,227.06` to `-33,877.15` XTS).
3. **Direction and economic cause:** Both `SUB-SOUTH-LOCAL-20270211` and `ALCO-PACK-20270211` move **positively** (less negative `EV_SENS`) for the exact same positive fixed-income convexity reason taught in Section 29.7: `LN-SOUTH-5Y-01` is a fixed-rate bullet asset (`side="asset"`), so raising its base discount rate by `+50 bp` lowers base PV more than it lowers `+200 bp` shocked PV.
4. **Broken draft register verdict:** Scheduling only `SUB-SOUTH-LOCAL-20270211` for `REISSUE` while marking `ALCO-PACK-20270211` as `NO_REISSUE` fails audit (`signoff_allowed=False`) with exact error code **`MISSING-DEPENDENT-REISSUE`** citing `ALCO-PACK-20270211` via `QT-XTR-5Y -> CRV-XTR-20270211 -> BOOK-SOUTH-XTR -> GROUP-CONSOL-20270211 -> ALCO-PACK-20270211`.

**Blind retest marking split:** Full marks require (a) exact 2-versus-2 output partition keeping `SUB-NORTH-TREASURY-20270211` untouched, (b) explicit `1.20x` FX scaling factor linking the two deltas, (c) positive convexity sign explanation, and (d) exact `MISSING-DEPENDENT-REISSUE` code targeting `ALCO-PACK-20270211`. **Critical failure:** claiming `ALCO-PACK` and `SUB-SOUTH` have identical numerical deltas (forgetting the `1.20` FX multiplier) or marking `SUB-NORTH-TREASURY-20270211` as dependent.

## Field assignment and oral defence marking rubrics

**Field assignment rubric:** Award full marks only if the write-up includes (1) an acyclic directed graph of at least six nodes with explicit edge relations and at least one verified unaffected sibling output, (2) a documented cutoff clock separating routine updates from post-close incidents, (3) a freeze payload specification binding both numerical figures and recipient rosters into canonical SHA-256 digests, (4) an explicit separation of internal committee notices from external/statutory resubmissions, and (5) strict sanitisation of proprietary client data. Penalise any design that overwrites `v1` in place or omits explicit `NO_REISSUE` logging for unaffected sibling packs.

**Oral defence rubric (three examiner questions):**
1. **Why freeze at `20:00:00` before releasing `v2`:** Full marks cite `UNFROZEN-HISTORY-REJECTED`, explain that freezing all three `v1` reports under seal `23d08243b5b96a7f` preserves cryptographic proof of what `ALCO-CHAIR` (`18:20:00`) and `PRUDENTIAL-SUPERVISOR` (`18:35:00`) actually received, enables rollback survival if `v2` staging fails (`Section 29.11`), and binds `v2` via `supersedes_sha256`.
2. **Why `EV_SENS` moved `+295.07` XTS on a `+25 bp` rate rise:** Full marks explicitly state **no, Bank North is not wealthier**: base PV fell by `-2,824.89` XTS (`259,988.52 -> 257,163.63`), while `+200 bp` shocked PV fell by a smaller `-2,529.82` XTS (`238,447.44 -> 235,917.62`) owing to positive fixed-income convexity, narrowing the shock loss from `-21,541.08` to `-21,246.01` XTS (`+295.07`).
3. **Why leave `SUB-SOUTH-LOCAL-20270211` on `v1`:** Full marks cite `SPURIOUS-UNAFFECTED-REISSUE`, confirm zero directed DAG path from `QT-LATE-5Y` into the XTR curve (`QT-XTR-5Y` unchanged at `3.20%`), verify `delta = 0.00` and unchanged hash `1078d16da3fdad82`, and explain that minting a zero-delta `v2` violates economic restatement discipline and disrupts `SOUTH-CFO` and `SOUTH-LOCAL-ALCO` unnecessarily.
