# Chapter 26 Assessor Key: Implausibly quiet day

*The Interest Rate Risk Movement Analysis Handbook*, by **Rajesh Ranjan Mahapatra**. Kept outside `manuscript/` and `drafts/ch26/` so learner packets never leak worked answers, boundary edge-case outcomes, or blind retest keys. Every number and exit code below has been verified directly against `src/irr_walk/quiet_day.py`, `tools/derive_ch26_oracle.py`, and `data/ch26/`.

---

## Core Invariant Reference (`data/ch26/`)

- **Byte-identical five-segment headline across 2027-02-15, 2027-02-16, and 2027-02-17:**
  - `BOND-HTM`: `-1,250,000.00` -> `-1,250,000.00` (`0.00`)
  - `DEP-SIGHT`: `410,000.00` -> `410,000.00` (`0.00`)
  - `DEP-TERM`: `290,000.00` -> `290,000.00` (`0.00`)
  - `MTG-FIXED`: `-1,850,000.00` -> `-1,850,000.00` (`0.00`)
  - `SME-LOAN`: `-600,000.00` -> `-600,000.00` (`0.00`)
  - **TOTAL:** `-3,000,000.00` -> `-3,000,000.00` (`0.00`)
- **Canonical SHA-256 curve digests:**
  - `CRV-XTS-20270212` (12 Feb and 15 Feb): `bbc0a5767cfbdc66793de0f55c175cf342eba4d4204190c4ab68a83510049d26`
  - `CRV-XTS-20270216` (16 Feb and 17 Feb): `740b6709a52ae5132ec541229273abccd584554727ef57409a70629008df51dd`
- **Staged actions and earliest final stages:**
  - `DAY-HOLIDAY` (`2027-02-15`): S1 `INDETERMINATE` -> S2 `HOLD_CHECK_CALENDAR` -> S3 `NO_ACTION_HOLIDAY` (DECISIVE) -> S4 `NO_ACTION_HOLIDAY` (**earliest final = Stage 3**, `--strict` exit `0`).
  - `DAY-GENUINE-FLAT` (`2027-02-16`): S1 `INDETERMINATE` -> S2 `PROVISIONAL_FLAT_VERIFY_OBS` -> S3 `PROVISIONAL_FLAT_VERIFY_OBS` -> S4 `CONFIRM_GENUINE_FLAT` (DECISIVE) (**earliest final = Stage 4**, `--strict` exit `0`).
  - `DAY-FROZEN-REPLAY` (`2027-02-17`): S1 `INDETERMINATE` -> S2 `HOLD_CHECK_CALENDAR` -> S3 `HOLD_STALE_FEED_VERIFY_MARKET` -> S4 `BLOCK_STALE_REPLAY_ESCALATE` (DECISIVE) (**earliest final = Stage 4**, `--strict` exit `2`).

---

## Worked Answers: Guided Exercises (G1 to G4)

### G1: Headline verification and Stage 1 non-identifiability
- **Friday 12 February 2027 (`DAY-PRIOR-CLOSE`):**
  - Opening total: `-1,200,000 + 400,000 + 285,000 - 1,780,000 - 580,000 = -2,875,000.00 XTS`.
  - Closing total: `-1,250,000 + 410,000 + 290,000 - 1,850,000 - 600,000 = -3,000,000.00 XTS`.
  - Movement total: `-50,000 + 10,000 + 5,000 - 70,000 - 20,000 = -125,000.00 XTS` (`-3,000,000 - (-2,875,000) = -125,000.00`).
  - Stage 1 verdict: **`NORMAL_MOVEMENT_WALK`** (`decisive=True`), because `all_zero_movements` is `False`.
- **Monday 15 Feb, Tuesday 16 Feb, Wednesday 17 Feb (`DAY-HOLIDAY`, `DAY-GENUINE-FLAT`, `DAY-FROZEN-REPLAY`):**
  - Opening total `-3,000,000.00 XTS`, closing total `-3,000,000.00 XTS`, movement `0.00 XTS` on all five segments (`all_zero_movements=True`).
  - Stage 1 verdict for all three: **`INDETERMINATE`** (`decisive=False`), `remaining_hypotheses = ["LEGITIMATE_HOLIDAY", "GENUINE_FLAT", "FROZEN_REPLAY"]`.
- **Proof of non-identifiability:** Because all three flat days share the exact same byte-identical displayed table (`displayed_identical == True`), any deterministic function of headline outputs alone must emit the exact same verdict for all three days. Auto-approving leaks `DAY-FROZEN-REPLAY`; auto-blocking triggers false P1 escalations on `DAY-HOLIDAY` and `DAY-GENUINE-FLAT`; clearing as holiday misclassifies both open days.
- **Near-miss:** Computing total movement `0.00` without verifying that all five individual segment movements equal `0.00` (which confuses horizontal segment cancellation with an all-zero snapshot).
- **Critical failure:** Assigning `NO_ACTION_HOLIDAY` to `2027-02-15` at Stage 1 using informal date memory before Stage 3 calendar evidence is joined.

### G2: Canonical curve fraction lines and SHA-256 invariance
- **Exact reduced fractions for `CRV-XTS-20270216` sorted lexicographically by tenor string (`sorted(["1Y","2Y","5Y","7Y","10Y"])` places `"10Y"` FIRST because `"10Y" < "1Y"` in ASCII!):**
  ```text
  10Y|1901/500
  1Y|17/5
  2Y|863/250
  5Y|3603/1000
  7Y|3701/1000
  ```
  (With trailing newline `\n`, UTF-8 SHA-256 = `740b6709a52ae5132ec541229273abccd584554727ef57409a70629008df51dd`.)
- **Tenor-by-tenor shifts relative to `CRV-XTS-20270212`:**
  - `1Y`: `3.4000 - 3.4000 = 0.00 bp` (`0`)
  - `2Y`: `3.4520 - 3.4500 = +0.20 bp` (`1/5`)
  - `5Y`: `3.6030 - 3.6000 = +0.30 bp` (`3/10`)
  - `7Y`: `3.7010 - 3.7000 = +0.10 bp` (`1/10`)
  - `10Y`: `3.8020 - 3.8000 = +0.20 bp` (`1/5`)
  - **`max_curve_move_bp`**: exact fraction **`3/10`** (`0.30 bp`).
- **Invariance explanation:** `canonical_curve_hash` sorts keys lexicographically (`sorted(quotes)`) and parses every numeric string into a reduced `Fraction` (`3.4` and `3.4000` both reduce to `17/5`). Therefore neither CSV row re-ordering nor decimal trailing-zero formatting alters the hashed byte stream, defeating benign serialisation drift.
- **Near-miss:** Sorting tenors numerically (`1Y`, `2Y`, `5Y`, `7Y`, `10Y`) instead of lexicographically (`10Y`, `1Y`, `2Y`, `5Y`, `7Y`). That produces a completely different SHA-256 hash than `740b6709a52ae513...`!
- **Critical failure:** Hashing unreduced decimal strings (`3.4000`) or IEEE 754 float representations, which breaks deterministic reproducibility across formatting changes.

### G3: Exact policy threshold boundary audit (`< 0.5 bp` vs `>= 5.0 bp`)
- **Scenario 1 (`fresh_feed = True`, `net_position_change = 0.00`, open business day):**
  - `+0.49 bp`: `within_flat_tolerance = True` (`0.49 < 0.5`), `exceeds_stale_threshold = False` -> **`CONFIRM_GENUINE_FLAT`**.
  - `+0.50 bp`: `within_flat_tolerance = False` (strict `< 0.5` fails at `0.50`!), `exceeds_stale_threshold = False` -> **`INVESTIGATE_UNEXPLAINED_FLAT`**.
  - `-0.50 bp`: `abs(-0.50) = 0.50`, so `within_flat_tolerance = False`, `exceeds_stale_threshold = False` -> **`INVESTIGATE_UNEXPLAINED_FLAT`**.
  - `+5.00 bp`: `within_flat_tolerance = False`, `exceeds_stale_threshold = True` (inclusive `>= 5.0`) -> **`INVESTIGATE_UNEXPLAINED_FLAT`**.
- **Scenario 2 (`fresh_feed = False`, `cache_hit = True`, open business day):**
  - `+0.20 bp`: `within_flat_tolerance = True`, `exceeds_stale_threshold = False` -> **`BLOCK_STALE_REPLAY_ESCALATE`**!
  - `+4.99 bp`: `within_flat_tolerance = False`, `exceeds_stale_threshold = False` -> **`BLOCK_STALE_REPLAY_ESCALATE`**!
  - `+5.00 bp`: `within_flat_tolerance = False`, `exceeds_stale_threshold = True` -> **`BLOCK_STALE_REPLAY_ESCALATE`**!
- **Key rule:** In Stage 4 (`src/irr_walk/quiet_day.py` lines 469 to 484), `if not fresh_feed:` executes **before** checking `within_flat_tolerance`. Any open-day stale replay is blocked unconditionally regardless of how small the external benchmark move was; `exceeds_stale_threshold` (`>= 5.0 bp`) calibrates incident severity rather than excusing a stale replay.
- **Near-miss:** Classifying `+0.50 bp` in Scenario 1 as `CONFIRM_GENUINE_FLAT` (forgetting strict `< 0.5`), or classifying `+4.99 bp` as `exceeds_stale_threshold = True`.
- **Critical failure:** Allowing Scenario 2 at `+0.20 bp` to clear as `CONFIRM_GENUINE_FLAT` simply because `within_flat_tolerance` is `True`. That creates an unblocked broken feed!

### G4: Statistical anomaly score on `DAY-FROZEN-REPLAY`
- **Window A:** `scaled_spread = max(1.4826 * 2,023.47, 500.00) = 2,999.996622 ≈ 3,000.00 XTS`. Score for `x_t = 0.00`: `(0.00 - (-1,250.00)) / 3,000.00 = +0.4167` (`+0.42`). Since `|+0.42| < 3.5`, **no statistical alert**.
- **Window B:** `scaled_spread = max(1.4826 * 1,500.00, 500.00) = 2,223.90 XTS`. Score for `x_t = 0.00`: `(0.00 - 0.00) / 2,223.90 = 0.00`. Since `|0.00| < 3.5`, **no statistical alert**.
- **Why threshold tuning fails on Window B:** Because the score equals **exact `0.00`**, no positive alert threshold `tau > 0` can ever trigger `|score| >= tau`. Even on Window A, lowering `tau` below `0.42` alerts on most ordinary business days and destroys precision.
- **Two-layer override rule:** Layer 1 (Hard Freshness and Source-Integrity Gates) executes **lexicographically ahead of** Layer 2 (Statistical Anomaly Baselines). A Layer 1 block (`BLOCK_STALE_REPLAY_ESCALATE`) unconditionally overrides a `0.00` statistical score.
- **Near-miss:** Forgetting the `1.4826` scale factor and dividing by raw MAD (`1,250 / 2,023.47 = +0.62`), which still does not alert yet misses exact Chapter 16 arithmetic.
- **Critical failure:** Proposing a proximity-to-zero statistical rule (`|movement| < 1.00`) as a replacement for freshness gates without acknowledging that it falsely alerts on `DAY-HOLIDAY`, `DAY-GENUINE-FLAT`, and low-volatility segments while missing stale curves when positions move.

---

## Worked Answers: Applied Exercises (A1 to A6)

### A1: Tamper drill on `DAY-GENUINE-FLAT` (`5Y` changed to `3.9999`)
- **`--verify` output:** `VALIDATION: 1 ISSUE(S)` with **`HASH-MISMATCH: DAY-GENUINE-FLAT: computed 281609aa3055 != recorded 740b6709a52a`**.
- **Staged reveal on `DAY-GENUINE-FLAT`:**
  - Stage 1: `INDETERMINATE` (`decisive=False`)
  - Stage 2: `HOLD_CHECK_CALENDAR` (`decisive=False`) (because `hash_integrity_ok` flips to `False`, forcing `fresh_feed = False`!)
  - Stage 3: `HOLD_STALE_FEED_VERIFY_MARKET` (`decisive=False`)
  - Stage 4: **`BLOCK_STALE_REPLAY_ESCALATE`** (`decisive=True`, `earliest_final_stage = 4`).
- **Strict CLI exit code:** **`2`**.
- **Marking note:** Full marks require using a scratch directory (modifying `data/ch26/` directly fails the oracle check) and explaining the exact causal chain (`HASH-MISMATCH` -> `hash_integrity_ok=False` -> `fresh_feed=False` -> `BLOCK_STALE_REPLAY_ESCALATE`).

### A2: Fresh feed paired with large external benchmark move (`+12.50 bp`)
- **Staged reveal on `DAY-GENUINE-FLAT`:**
  - Stage 1: `INDETERMINATE` (`decisive=False`)
  - Stage 2: `PROVISIONAL_FLAT_VERIFY_OBS` (`decisive=False`)
  - Stage 3: `PROVISIONAL_FLAT_VERIFY_OBS` (`decisive=False`)
  - Stage 4: **`INVESTIGATE_UNEXPLAINED_FLAT`** (`decisive=True`, `earliest_final_stage = 4`).
- **Strict CLI exit code in current `quiet_day.py`:** **`0`** (because line 634 checks `ACTION_BLOCK_STALE_REPLAY` specifically; candidates earn full credit for noting this exact observed exit code `0` AND specifying that production orchestrators must also parse `final_action` in the JSON receipt and halt straight-through release unless `final_action in {"NORMAL_MOVEMENT_WALK", "NO_ACTION_HOLIDAY", "CONFIRM_GENUINE_FLAT"}`!).
- **Two production root causes:** (1) Partial tenor freeze (short-end tenor ticked, flipping the SHA-256 hash, while the 5Y belly stayed frozen during a `+12.50 bp` move); (2) Valuation-engine output cache bug (curve ingested cleanly, yet engine returned cached prior-day sensitivities).
- **Near-miss:** Guessing exit code `2` without running the scratch test!

### A3: Holiday anomaly drill (`trades_booked = 2` on `DAY-HOLIDAY`)
- **Staged reveal on `DAY-HOLIDAY`:**
  - Stage 1: `INDETERMINATE` (`decisive=False`)
  - Stage 2: `HOLD_CHECK_CALENDAR` (`decisive=False`)
  - Stage 3: **`HOLD_HOLIDAY_ANOMALY`** (`decisive=False`)
  - Stage 4: **`HOLD_HOLIDAY_ANOMALY`** (`decisive=True`)
  - **`earliest_final_stage`:** **`3`** (first stage whose action matches `final_action`).
- **Mechanism:** Stage 3 requires three consistency invariants on a non-business day (`vintage_matches_prior_bday == True`, `hash_changed == False`, and `trades_booked == 0`). Setting `trades_booked = 2` violates the third invariant, flagging unexpected holiday booking activity rather than rubber-stamping the calendar.

### A4: Strict production gate and Provisional Stale-Feed Delay Notice
- **Exact `--strict` exit codes:** `2027-02-15` -> **`0`** (`NO_ACTION_HOLIDAY`); `2027-02-16` -> **`0`** (`CONFIRM_GENUINE_FLAT`); `2027-02-17` -> **`2`** (`BLOCK_STALE_REPLAY_ESCALATE`).
- **Provisional Stale-Feed Delay Notice (08:45) must contain all six mandatory fields:**
  1. Explicit hold banner (`STATUS: OFFICIAL 2027-02-17 RISK PACK HELD (STALE MARKET FEED DETECTED)`).
  2. Provenance facts (`CRV-XTS-20270216`, `vintage 2027-02-16T18:00:00`, hash `740b6709a52a`, `cache_hit=True`, `trades=0`).
  3. Independent market impact (`XTS-SWAP-5Y` moved `+18.00 bp`, `3.6030%` -> `3.7830%`, exceeding `5.0 bp` severity threshold).
  4. Last verified official close (`2027-02-16: -3,000,000.00 XTS`) clearly marked as non-official for 17 Feb, with zero fabricated ad-hoc numbers.
  5. Named owners (Market Data Owner, Run Controller), Ticket ID, revised ETA, and guaranteed next update timestamp.
  6. Immutable reference to `2027-02-17_attempt01_blocked.json`.
- **Critical failure:** Attaching the stale `-3,000,000.00` sheet labelled as Wednesday's official close "subject to tomorrow's true-up".

### A5: Multi-calendar cross-border audit (`CAL-XTS` vs `CAL-XTR`)
- **Monday 15 Feb:** `CAL-XTS` open=`False` (`prev_bday=2027-02-12`, Home = `NO_ACTION_HOLIDAY` at S3); `CAL-XTR` open=`True` (`prev_bday=2027-02-12`, frozen `CRV-XTR` vs `+14.00 bp` -> Overseas = **`BLOCK_STALE_REPLAY_ESCALATE`**). **Group roll-up:** **`BLOCK_GROUP_PUBLICATION` (exit 2)**. (Broken parent-only calendar wrongly clears the whole group as `NO_ACTION_HOLIDAY` and misses the `+14.00 bp` overseas incident!)
- **Tuesday 16 Feb:** `CAL-XTS` open=`True` (`prev_bday=2027-02-12`, Home = `CONFIRM_GENUINE_FLAT` at S4); `CAL-XTR` open=`False` (**`prev_bday=2027-02-15`**, Overseas carries Monday's curve -> `NO_ACTION_HOLIDAY` at S3); `FX-XTR-XTS` fresh (`+1.2%`). **Group roll-up:** **`CLEAR_MIXED_CALENDAR`** disclosing `PARTIAL_HOLIDAY_CARRY(XTR)`. (Broken parent-only calendar wrongly blocks Overseas as a stale replay on Tuesday, AND running Stage 1 after FX translation hides local flatness behind the `+1.2%` FX move!)
- **Wednesday 17 Feb:** Both open (`CAL-XTS prev_bday=2027-02-16`, `CAL-XTR prev_bday=2027-02-15` because Overseas was closed Tuesday!); Overseas fresh, Home = `BLOCK_STALE_REPLAY_ESCALATE` (`+18.00 bp`). **Group roll-up:** **`BLOCK_GROUP_PUBLICATION` (exit 2)**.
- **Near-miss:** Writing `prev_bday = 2027-02-16` for `Bank Overseas` on Wednesday 17 Feb instead of `2027-02-15` (forgetting Overseas was closed Tuesday!).

### A6: Mutual-society transfer specification
- Must cover five points for full marks: (1) Stage 2 canonical SHA-256 hashing of vendor-exported **wholesale swap/gilt curves** (defeating hidden vendor `cache_hit` flags) kept strictly separate from administered retail deposit rate tables; (2) Stage 2 decoupling curve freshness from intentionally static mid-week position tapes (`trades_booked == 0` Tuesday–Thursday is normal, paired with weekly position-tape lineage check); (3) Stage 3 domestic calendar check; (4) Stage 4 low-cost independent public benchmark (central-bank daily yield curve / public swap fixing script); and (5) functional separation across lean headcount (ALM Analyst runs gate, IT/Vendor Liaison owns feed/four-eyes manual loads, Finance Director/CRO owns watermarked Provisional Carry Waiver, Internal Audit runs semi-annual oracle check).

---

## Hidden Acceptance Case: Blind Retest Key

### Case X (Silent API fallback: re-stamped `2027-02-17T18:00:00`, `cache_hit=N`, `feed_status=LIVE`, repeated hash `740b6709...`, external move `+0.20 bp`)
1. **`fresh_feed`:** **`False`**. Even though `vintage_matches_date=True`, `hash_integrity_ok=True`, and `not cache_hit=True`, the fourth predicate **`hash_changed` is `False`** because canonical SHA-256 hash `740b6709a52ae513...` repeats Tuesday's exact curve!
2. **Stage 1 to Stage 4 actions:**
   - Stage 1: `INDETERMINATE` (`decisive=False`)
   - Stage 2: `HOLD_CHECK_CALENDAR` (`decisive=False`)
   - Stage 3: `HOLD_STALE_FEED_VERIFY_MARKET` (`decisive=False`)
   - Stage 4: **`BLOCK_STALE_REPLAY_ESCALATE`** (`decisive=True`)
3. **`earliest_final_stage`:** **`4`**.
4. **`--strict` CLI exit code:** **`2`**.
5. **Required operational disposition:** Block automated pack publication, open a stale-feed incident ticket to diagnose the silent API fallback (spoofed wall-clock timestamp + hidden proxy cache), and require a live Wednesday curve rerun even though the external market only moved `+0.20 bp`.
- **Critical failure:** Clearing Case X as `CONFIRM_GENUINE_FLAT` because `vintage_ts` matches today, `cache_hit=N`, and `+0.20 bp < 0.5 bp`. That fails both the canonical-hash check AND the safety-first precedence rule (`if not fresh_feed:` ahead of `within_flat_tolerance`)!

### Case Y (Fresh live curve on `2027-02-16` with exact boundary external move `+0.50 bp`)
1. **`fresh_feed`:** **`True`** (`vintage_matches_date=True`, `hash_changed=True`, `hash_integrity_ok=True`, `cache_hit=False`).
2. **Stage 1 to Stage 4 actions:**
   - Stage 1: `INDETERMINATE` (`decisive=False`)
   - Stage 2: `PROVISIONAL_FLAT_VERIFY_OBS` (`decisive=False`)
   - Stage 3: `PROVISIONAL_FLAT_VERIFY_OBS` (`decisive=False`)
   - Stage 4: **`INVESTIGATE_UNEXPLAINED_FLAT`** (`decisive=True`)
3. **`earliest_final_stage`:** **`4`**.
4. **`--strict` CLI exit code:** **`0`** in `quiet_day.py` (with mandatory JSON-receipt gate halt because `final_action != CONFIRM_GENUINE_FLAT`).
5. **Required operational disposition:** Refuse automatic confirmation of a genuine flat day because `flat_tolerance_bp = 0.5` uses a **strict inequality** (`abs(obs_move_bp) < 0.5`), which fails at exact `0.50 bp` (`within_flat_tolerance = False`). Route to desk/valuation investigation to confirm whether the engine truly repriced against the `+0.50 bp` move before authorising release.
- **Near-miss:** Treating `<= 0.5` as inclusive and confirming Case Y as `CONFIRM_GENUINE_FLAT`.

---

## Field Assignment and Oral Defence Rubrics

### Field Assignment Marking Rubric (100 marks)
- **Canonical rational hashing (30 marks):** Exact `Fraction` reduction, lexicographic tenor sorting, UTF-8 SHA-256 verification reproducing identical hashes on the public holiday and distinct hashes on open days.
- **Calendar and Stage 3 separation (25 marks):** Authoritative holiday schedule separating the closed holiday (`NO_ACTION_HOLIDAY` at Stage 3) from open sessions without manual overrides.
- **Independent external benchmark and injected replay block (30 marks):** Genuine transport-independent benchmark source plus verified `--strict` exit code `2` on the injected open-day replay.
- **Governance hygiene (15 marks):** Zero real customer data, clean scratch isolation, and explicit statement of `flat_tolerance_bp` and `stale_external_move_bp` rationale.

### Oral Defence Rubric (100 marks)
- **Question 1 (Why hold despite 0.00 movement and 0.00 z-score, 40 marks):** Strong answer explains immediately that a frozen replay collapses every segment onto the `0.00` origin (the centre of daily history), guaranteeing a `0.00` anomaly score and a clean `closing - opening == 0.00` identity by tautology. Cites exact provenance: `CRV-XTS-20270216` (`vintage 2027-02-16T18:00:00`, hash `740b6709a52a`, `cache_hit=True`, `trades=0`) replayed on open `CAL-XTS` business day `2027-02-17` while independent `XTS-SWAP-5Y` jumped **`+18.00 bp`** (`3.6030%` to `3.7830%`).
- **Question 2 (Why clear 16 Feb yet block identical `-3,000,000.00` on 17 Feb, 40 marks):** Strong answer contrasts exact source evidence: on `2027-02-16`, vintage matched date (`2027-02-16T18:00:00`), SHA-256 hash changed cleanly (`bbc0a576...` -> `740b6709...`), `cache_hit=False`, four offsetting trades booked (`net_pos=0.00`), and `XTS-SWAP-5Y` moved only **`+0.30 bp`** (`< 0.5 bp` tolerance). On `2027-02-17`, hash repeated (`740b6709...`), `cache_hit=True`, and external rates jumped **`+18.00 bp`** (`>= 5.0 bp`).
- **08:50 Operational Action (20 marks):** Refuse unlabelled stale release; issue the **Provisional Stale-Feed Delay Notice** at 08:45–08:50 citing the blocked JSON receipt, last verified close (`2027-02-16: -3,000,000.00`), unreflected `+18.00 bp` market move, named owners, and revised rerun ETA; reserve watermarked Provisional Carry Waiver strictly for CRO/Head of ALM sign-off if an immovable statutory deadline applies.
- **Critical failure:** Offering to release the stale `-3,000,000.00` pack at 09:00 "with a footnote tomorrow" or defending the block vaguely ("the system flagged an error") without citing exact hashes, timestamps, and `+18.00 bp` external movement.
