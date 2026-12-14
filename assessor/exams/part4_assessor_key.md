# Part 4 examination: assessor key, rubric, and unseen retest disposition

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Held separately from the learner examination packet (`manuscript/part4/part4_examination.md`) to preserve assessment integrity.

## Scoring rubric (100 marks total; mastery >= 85)

| Task | Chapter scope | Max marks | Concrete output anchor |
|---|---|---:|---|
| Task 1 | Ch16 Baselines & anomaly detection | 20 | Median `+1,000`, MAD `2,000`, scale `2,965.20`, `DEP-NOTICE z = -6.407662` (alert TRUE), `SME-TERM z = +0.472144` (alert FALSE) |
| Task 2 | Ch17 Desk triage & capacity | 20 | `MTG-CORP` `EXPLAINED` (`20,000 <= 30,000`, `P3`), `DEP-NOTICE` `UNEXPLAINED` (`P3`), `SME-TERM` overridden to `P1 BLOCKED` (reviewed first in 45 min) |
| Task 3 | Ch18 Root-cause evidence | 15 | Total `-140,000`, OAT `-60,000 / -100,000`, interaction `+20,000`, Shapley `-50,000 / -90,000`, `RUN-TEMP` refused, `BETA` eliminated, residual `-750` |
| Task 4 | Ch19 Restatement & entitlements | 15 | 3 walks (`ROOT +140,000`, `ROLLED 0`, `ANCHORED -140,000`, sum `0`), `ALCO` keeps `F-0217v1`, `SUPERVISORY-RETURN` resubmits `F-0217v2` |
| Task 5 | Ch20 Daily case engine controls | 15 | `1` logical case (`CASE-1CCEB7CA71-O01`, `occ=1`, `notices=2`), `GB-GRP-E4` (`0`, `suppressed`, `2` local cases `OPEN`), `APPROVER-ABSENT-BLOCKED` -> `DEPUTY-HEAD-OF-ALM`, `AUTO-RECON` -> `AUTOMATED-CLOSURE-FORBIDDEN` (`exit 2`) |
| Task 6 | Oral defence & synthesis | 15 | Cohesive executive recommendation, concrete invalidation condition, airtight oral defence of entitlements and human-only closure |

---

## Detailed worked key, near-misses, critical failures, and remediation (Base Case)

### Task 1: Baseline scoring (20 marks)
- **Concrete outputs:**
  - Sorted 9-day comparable history `[-4,000, -2,500, -1,000, 0, +1,000, +2,000, +2,500, +3,500, +5,000]`: 5th element **Median = `+1,000`**.
  - Absolute deviations from `+1,000`: `[5,000, 3,500, 2,000, 1,000, 0, 1,000, 1,500, 2,500, 4,000]` -> sorted `[0, 1,000, 1,000, 1,500, 2,000, 2,500, 3,500, 4,000, 5,000]` -> 5th element **MAD = `2,000`**.
  - Scaled dispersion: `1.4826 * 2,000 = 2,965.20`.
  - **`DEP-NOTICE` (`-18,000`):** `z = (-18,000 - 1,000) / 2,965.20 = -19,000 / 2,965.20 = -6.407662` (`|-6.41| >= 3.5` -> **outlier-resistant alert TRUE**; fixed threshold `|-18,000| < 100,000` -> **fixed alert FALSE**).
  - **`SME-TERM` (`+2,400`):** `z = (2,400 - 1,000) / 2,965.20 = +1,400 / 2,965.20 = +0.472144` (`|0.47| < 3.5` -> **outlier-resistant alert FALSE**; fixed alert **FALSE**).
  - **Why invisible:** A stale pricing curve (`CRV-SME` stuck on 16 February) suppresses normal rate-driven sensitivity movement, making the reported delta (`+2,400`) sit comfortably inside the normal historical band. No statistical threshold on `z` can detect a stale feed without raising catastrophic false alarms.
- **Marked near-miss (-4 marks):** Forgetting the `1.4826` scale factor (computing `z = -9.50` and `+0.70`) while still getting the qualitative alert flags right.
- **Critical failure (cap 6/20):** Computing mean/standard deviation instead of median/MAD, or claiming lowering the `z` threshold below `0.47` is the proper fix for catching `SME-TERM`.
- **Remediation:** Re-work Section 16.3 and Section 16.17 (incidents invisible to statistical scores).

### Task 2: Desk triage and capacity allocation (20 marks)
- **Concrete outputs:**
  - **`MTG-CORP` (`-620,000`):** Band **`LARGE`** (`>= 250,000`). Expected event = `-600,000`; tolerance = `5% * 600,000 = 30,000`; actual discrepancy `|-620,000 - (-600,000)| = 20,000 <= 30,000` -> class **`EXPLAINED`**. Matrix routes `LARGE + EXPLAINED` -> **`P3 REVIEW`** (20 min).
  - **`DEP-NOTICE` (`-18,000`):** Band **`SMALL`** (`< 50,000`). No planned event and `|z| = 6.41 >= 3.5` -> class **`UNEXPLAINED`**. Matrix routes `SMALL + UNEXPLAINED` -> **`P3 REVIEW`** (20 min).
  - **`SME-TERM` (`+2,400`):** Band **`SMALL`**, baseline class `EXPECTED` (`z = +0.47`), matrix priority `P4 LOG`, **OVERRIDDEN by hard source-integrity failures** on `CRV-SME` (`STALE-SOURCE` because `2027-02-16 < 2027-02-17`, and `UNCHANGED-WHILE-REFERENCE-MOVED` because reference fixing moved `+9 bps >= 5 bps`) -> final **`P1 BLOCKED`** (30 min) plus escalation to curve data owner.
  - **Capacity allocation (45-minute cap):**
    - *Triage discipline:* **`SME-TERM` (`P1 BLOCKED`, 30 min)** runs first (15 min remaining; neither 20-minute `P3` review fits completely before release cut-off, so `SME-TERM` is caught and blocked while `MTG-CORP` and `DEP-NOTICE` queue for post-cut-off or secondary review).
    - *Naive ranking by absolute size:* Reviews `MTG-CORP` (20 min) then `DEP-NOTICE` (20 min) = 40 min used, leaving only 5 min and **missing `SME-TERM` (`P1` hard block)** completely, releasing corrupted figures.
- **Marked near-miss (-4 marks):** Missing one of the two hard feed codes (`STALE-SOURCE` or `UNCHANGED-WHILE-REFERENCE-MOVED`), or computing `5%` tolerance against `-620,000` (`31,000`) instead of expected `-600,000` (`30,000`).
- **Critical failure (cap 5/20):** Ranking `MTG-CORP` (`-620,000`) or `DEP-NOTICE` (`z = -6.41`) ahead of `SME-TERM` (`P1 BLOCKED`), or placing `MTG-CORP` in `SMALL` band by using its `20,000` residual instead of its full `-620,000` size (Section 17.5: `EXPLAINED` moves are banded by full size; `PARTIALLY EXPLAINED` moves by residual).
- **Remediation:** Re-work Section 17.5, Section 17.8, and Section 17.13.

### Task 3: Root-cause evidence under conflicting records (15 marks)
- **Concrete outputs:**
  - Total deterministic replay movement: `4,860,000 - 5,000,000 = -140,000`.
  - One-at-a-time effects: `POSITIONS = 4,940,000 - 5,000,000 = -60,000`; `CURVES = 4,900,000 - 5,000,000 = -100,000`. OAT sum = `-160,000`; **cross-factor interaction = `-140,000 - (-160,000) = +20,000`**.
  - Sequential orders: Order 1 (`POS -> CRV`): `POS = -60,000`, `CRV = 4,860,000 - 4,940,000 = -80,000`. Order 2 (`CRV -> POS`): `CRV = -100,000`, `POS = 4,860,000 - 4,900,000 = -40,000`.
  - **Order-averaged (Shapley) attribution:** `POSITIONS = (-60,000 + -40,000) / 2 = -50,000` (`35.71%`); `CURVES = (-100,000 + -80,000) / 2 = -90,000` (`64.29%`); exact sum **`-140,000`**.
  - **Verdicts on Assertions A, B, C:**
    - *Assertion A (`RUN-TEMP`):* **REFUSED (invalid rerun) and PARTIALLY SUPPORTED / OVERSTATED on curve role.** `RUN-TEMP` omits `POSITIONS`, `BETA`, and `CODE` manifest hashes and cannot enter the evidence record; verified `CURVES` impact is `-100,000` alone and `-90,000` order-averaged (not `-120,000` sole cause), while `POSITIONS` explains `-50,000`.
    - *Assertion B (`BETA` hypothesis):* **ELIMINATED BY MANIFEST** without running a single rerun, because `BETA-v1` (and `CODE-R2.5`) have verified identical hashes in `RUN-0216` and `RUN-0217R`.
    - *Assertion C (Operations draft):* **INCOMPLETE / DEFECTIVE.** Production reported `4,859,250` against deterministic replay `4,860,000`, leaving an explicit **unexplained replay residual of `-750`** (`4,859,250 - 4,860,000`) that must be quantified and investigated separately, never absorbed into `CURVES`.
- **Marked near-miss (-3 marks):** Correct Shapley figures (`-50,000`, `-90,000`) while reversing the sign of the `-750` residual or forgetting to explicitly refuse `RUN-TEMP` on missing manifest hashes.
- **Critical failure (cap 4/15):** Accepting `RUN-TEMP` (`-120,000`), absorbing `-750` into `CURVES`, or recommending a `BETA` rerun despite identical manifest hashes.
- **Remediation:** Re-work Section 18.5, Section 18.7, Section 18.11, and Section 18.13.

### Task 4: Data revision, anchoring, and consumer entitlements (15 marks)
- **Concrete outputs:**
  - `PACK-2027-02-17` closing drops by `140,000` (`F-0217v1 -> F-0217v2`), so `published - restated` on closing equals **`+140,000`**.
  - **Three walks touched:**
    1. `2027-02-17` (`F-0217v1 -> F-0217v2`): label **`ROOT`**; opening diff `0`, closing diff `+140,000`, **movement diff `+140,000`**.
    2. `2027-02-18` (`F-0218v1 -> F-0218v2`): label **`ROLLED`** (opens from `F-0217v1`, not anchored); opening diff `+140,000`, closing diff `+140,000`, **movement diff `0`** (level shifted, daily movement unchanged).
    3. `2027-02-19` (`F-0219v1 -> F-0219v2`): label **`ANCHORED`** (anchored to external GL, stopping further propagation); opening diff `+140,000`, closing diff `0`, **movement diff `-140,000`**.
  - **Telescoping sum across the 3-day range:** `+140,000 + 0 + (-140,000) = 0` (exact cancellation once the range reaches the first anchored close).
  - **Consumer entitlements & notices:**
    - `ALCO` (`AT-DECISION-TIME`, decided `2027-02-17T16:00:00`): remains entitled to **`F-0217v1`** (the head available at `16:00:00`). Receives awareness notice that `F-0217v1` was superseded, **does not restate its historical committee record**.
    - `SUPERVISORY-RETURN` (`LATEST`): now entitled to **`F-0217v2`** (no longer matches filed `F-0217v1`). **MUST RESUBMIT `PACK-2027-02-17`**.
- **Marked near-miss (-3 marks):** Getting all three labels right while flipping the sign convention (`restated - published`) without stating it clearly.
- **Critical failure (cap 4/15):** Claiming `2027-02-18`'s daily movement changes by `140,000`, claiming `ALCO` must restate its 17 February decision minutes, or claiming propagation stops at 18 February.
- **Remediation:** Re-work Section 19.6, Section 19.9, Section 19.12, and Section 19.15.

### Task 5: Daily case engine controls and two-level routing (15 marks)
- **Concrete outputs:**
  - **(a) Deduplication:** Both `RCPT-E4-001` (`11:05:00`) and `RCPT-E4-002` (`11:10:00`) hash to the exact same five-tuple `PACK-2027-02-17:F-0217v1->F-0217v2|GROUP|RESTATEMENT-NOTICE|F-0217v2|SUPERVISORY-RETURN` (`SHA-256` prefix `1cceb7ca71917ada`, **`CASE-1CCEB7CA71-O01`**). Outcome: **`1` logical case**, **`occurrence = 1`**, **`notice_count = 2`**, **`receipt_ids = ['RCPT-E4-001', 'RCPT-E4-002']`** (actions `OPENED`, then `DEDUPLICATED`).
  - **(b) Two-level routing (`GRP-E4`):** Single consolidated bridge **`GB-GRP-E4`** with lines `{'SUB-ALPHA': '18', 'SUB-BETA': '-18'}`, exact `Decimal` **`signed_delta = "0"`**, **`alert_status = "suppressed"`**. Because `|+18| >= 12` and `|-18| >= 12`, **2 local cases** (`SUB-ALPHA` and `SUB-BETA`) remain **`OPEN`** (`status = "OPEN"`, `group_bridge_ref = "GB-GRP-E4"`, flag **`PRESERVED-UNDER-SUPPRESSED-GROUP`**).
  - **(c) Absent approver:** `request_release()` with `HEAD-OF-ALM = ABSENT` sets **`release_status = "BLOCKED"`**, returns **`code = "APPROVER-ABSENT-BLOCKED"`**, routes **`routed_approver = "DEPUTY-HEAD-OF-ALM"`**, and attaches flag **`APPROVER-ABSENT-BLOCKED`**. Only `DEPUTY-HEAD-OF-ALM` (`HUMAN` + non-empty `evidence_receipt`) may approve release.
  - **(d) Automated closure attempt (`AUTO-RECON`):** Rejected immediately with **`AUTOMATED-CLOSURE-FORBIDDEN`** and **CLI exit code `2`** (defeats spoofed `actor_type = "HUMAN"` via both `AUTOMATED_PREFIXES` `"AUTO"` and absence from `allowed_human_reviewers`). Zero event appended to `event_log.jsonl`.
- **Marked near-miss (-3 marks):** Omitting the `PRESERVED-UNDER-SUPPRESSED-GROUP` flag or omitting CLI exit code `2` while getting all core states right.
- **Critical failure (cap 4/15):** Opening 2 logical cases for the duplicate **RST** receipts, suppressing or closing `SUB-ALPHA` / `SUB-BETA` because `GB-GRP-E4` is suppressed, or allowing `AUTO-RECON` to close because it passed `actor_type = "HUMAN"` and `EV-AUTO-99`.
- **Remediation:** Re-work Sections 20.3, 20.8, 20.11, and 20.12.

### Task 6: Oral defence and executive recommendation (15 marks)
- **Concrete outputs:**
  - Executive paragraph concisely resolves all three disputes: confirms `SME-TERM` (`P1 BLOCKED`) rightly took priority over `MTG-CORP` (`EXPLAINED`); attributes `-140,000` jointly to `CURVES` (`-90,000`) and `POSITIONS` (`-50,000`) while refusing `RUN-TEMP` and quarantining the `-750` replay residual; instructs `SUPERVISORY-RETURN` to resubmit `PACK-2027-02-17` while leaving `ALCO` on `F-0217v1`; keeps `SUB-ALPHA` and `SUB-BETA` local cases open under suppressed `GB-GRP-E4`; and directs `DEPUTY-HEAD-OF-ALM` to review release while enforcing human closure with an evidence receipt.
  - Concrete invalidation condition: e.g., if `BETA` or `CODE` manifest hashes actually differed, if `PACK-2027-02-18` were externally anchored, if the `-750` residual exceeded materiality tolerance or revealed an unmodelled non-linear product feature, or if `DEPUTY-HEAD-OF-ALM` were also absent requiring escalation to the delegation matrix.
  - Two-minute oral defence explicitly distinguishes business clock vs observer clock (`AT-DECISION-TIME` vs `LATEST`), and states the asymmetry rule of automation (may open, escalate, block, re-arm, and verify; may never suppress, release, or close).
- **Critical failure (cap 4/15):** Recommending auto-closure once feeds refresh or advising `ALCO` to overwrite its historical decision record.

---

## Examiner changes key (withheld from learner packet)

### Change 1: Three-factor interaction (`POSITIONS`, `CURVES`, `BETA`) + conflicting memo
- **Total deterministic movement:** `4,785,000 - 5,000,000 = -215,000` (production `4,785,000` -> **residual `0`**).
- **One-at-a-time (OAT) effects:**
  - `POSITIONS` alone: `4,940,000 - 5,000,000 = -60,000`
  - `CURVES` alone: `4,900,000 - 5,000,000 = -100,000`
  - `BETA` alone: `4,955,000 - 5,000,000 = -45,000`
  - OAT sum = **`-205,000`**; net interaction remainder = `-215,000 - (-205,000) = -10,000`.
- **Exact pairwise interactions (Harsanyi dividends):**
  - `POS x CRV`: `(4,860,000 - 5,000,000) - (-60,000) - (-100,000) = -140,000 + 160,000 = +20,000`.
  - `POS x BETA`: `(4,895,000 - 5,000,000) - (-60,000) - (-45,000) = -105,000 + 105,000 = 0`.
  - `CRV x BETA`: `(4,825,000 - 5,000,000) - (-100,000) - (-45,000) = -175,000 + 145,000 = -30,000`.
  - Three-way interaction `POS x CRV x BETA`: `-215,000 - (-60,000 - 100,000 - 45,000 + 20,000 + 0 - 30,000) = 0`.
  - Notice why net OAT remainder is only `-10,000`: **two large opposite pairwise interactions (`+20,000` and `-30,000`) partially cancel!**
- **Exact three-factor order-averaged (Shapley) allocations across all 6 orders:**
  - **`POSITIONS`:** **`-50,000`** (exact; path range **`[-60,000, -40,000]`**).
  - **`CURVES`:** **`-105,000`** (exact; path range **`[-130,000, -80,000]`**).
  - **`BETA`:** **`-60,000`** (exact; path range **`[-75,000, -45,000]`**).
  - Exact sum: `-50,000 + (-105,000) + (-60,000) = -215,000` (zero residual).
- **Adjudication of deposit desk's conflicting memo:** **HALF-TRUE / PARTIALLY REFUTED.** The claim that `POSITIONS` and `BETA` do not interact is **SUPPORTED** (`POS x BETA = 0`), whereas the claim that `CURVES` and `BETA` add purely linearly is **REFUTED** (`CRV x BETA = -30,000`, shifting `CURVES` from `-90,000` to `-105,000` and `BETA` from `-45,000` OAT to `-60,000` Shapley).
- **Near-miss:** Reporting `-10,000` net interaction without exposing the offsetting `+20,000` (`POS x CRV`) and `-30,000` (`CRV x BETA`) pairwise terms.

### Change 2: Anchor shift to `PACK-2027-02-18` + suppression expiry under absent owner
- **(a) Restatement walk propagation (`-215,000` closing shift on 17 Feb):**
  - Because `PACK-2027-02-18` is now **`ANCHORED`**, propagation stops at 18 February and **`PACK-2027-02-19` is NOT touched!**
  - Exactly **2 walks touched** (down from 3):
    1. `2027-02-17`: **`ROOT`**, movement diff (published minus restated) **`+215,000`**.
    2. `2027-02-18`: **`ANCHORED`**, movement diff **`-215,000`**.
  - Telescoping over the 2-day anchored range: `+215,000 + (-215,000) = 0`. `PACK-2027-02-19` (`ROLLED`) opens from `PACK-2027-02-18`'s externally anchored close, so its opening, closing, and movement are completely untouched (`0`).
- **(b) Suppression expiry under absent owner (`REGULATORY-REPORTING-LEAD = ABSENT` at `13:30:00`):**
  - **At `2027-02-19T13:59:59`:** `re-armed = 0`; `status = "SUPPRESSED"`, `owner = "REGULATORY-REPORTING-LEAD"`, `rearm_count = 0`, `suppressed_until = "2027-02-19T14:00:00"`.
  - **At `2027-02-19T14:00:00`:** Inclusive boundary `at >= suppressed_until` triggers (`re-armed = 1`); `evaluate_expirations()` calls `_resolve_owner()`, detects `REGULATORY-REPORTING-LEAD` is `ABSENT`, and transitions directly to **`status = "ESCALATED"`**, **`owner = "IRRBB-DESK-LEAD"`**, **`rearm_count = 1`**, `suppressed_until = None`, `rearmed_at = "2027-02-19T14:00:00"`, **`control_flags = ['SUPPRESSION-EXPIRED-REARMED', 'OWNER-ABSENT-ESCALATED']`**.
- **Critical failure:** Continuing propagation into `2027-02-19` after `2027-02-18` became anchored, or re-arming at `14:00:00` into `OPEN` owned by the absent `REGULATORY-REPORTING-LEAD`.

---

## Unseen blind retest variant key (withheld from learner packet)

- **Variant A (`GRP-BLIND`, 4-entity flat group with exact boundary tie):**
  - `group_bridge_id`: **`GB-GRP-BLIND`**.
  - Exact `Decimal` sum: `16 + (-10) + (-4) + (-2) = 0` -> **`signed_delta = "0"`**.
  - `alert_status`: **`"suppressed"`** (since `suppress_group_alert = True`; would be `"below_trigger"` if `False`).
  - **Opened local cases (`OPEN`, `group_bridge_ref = "GB-GRP-BLIND"`, flag `PRESERVED-UNDER-SUPPRESSED-GROUP`):** Exactly **2** cases: **`ENT-WEST`** (`|+16| >= 10`) and **`ENT-NORTH`** (`|-10| >= 10`, **inclusive boundary tie!**).
  - **Below-trigger entities retained in `GB-GRP-BLIND` lines (0 local cases):** **`ENT-EAST`** (`|-4| < 10`) and **`ENT-SOUTH`** (`|-2| < 10`).
  - **Critical failure:** Dropping `ENT-NORTH` (`-10`) via strict `>` instead of `>=`, opening 4 local cases, or suppressing local cases under `suppress_group_alert = True`.
- **Variant B (`CASE-1CCEB7CA71-O01` post-closure delayed receipt vs recurrence):**
  - **After `15:30:00` delayed receipt (`RCPT-E4-LATE`):** Action **`ATTACHED`**. `CASE-1CCEB7CA71-O01` stays **`status = "CLOSED"`**, **`occurrence = 1`**, **`notice_count = 2`**, **`receipt_ids = ['RCPT-E4-001', 'RCPT-E4-002', 'RCPT-E4-LATE']`**, **`delayed_receipts`** has 1 entry (`delivered_at = 11:06:00`, `recorded_at = 15:30:00`), **`control_flags`** includes **`DELAYED-RECEIPT-ATTACHED`** (plus `APPROVER-ABSENT-BLOCKED` if run on the deputy-routed case). Does **not** open occurrence 2!
  - **After `16:00:00` fresh alert (`RCPT-E4-RECUR`):** Action **`RECURRENCE-OPENED`**. Leaves `CASE-1CCEB7CA71-O01` sealed in `CLOSED` and opens **`CASE-1CCEB7CA71-O02`** with **`status = "OPEN"`**, **`occurrence = 2`**, **`notice_count = 1`**, **`receipt_ids = ['RCPT-E4-RECUR']`**, **`control_flags = ['RECURRENCE-AFTER-CLOSURE']`**, sharing the exact same `fingerprint_hash` (`1cceb7ca71917ada...`).
  - **Critical failure:** Reopening `CASE-1CCEB7CA71-O01`, letting `RCPT-E4-LATE` open occurrence 2, or collapsing `RCPT-E4-RECUR` into closed occurrence 1.
