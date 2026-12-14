# Chapter 24 assessor key: operating controls

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner manuscript (`manuscript/part5/ch24_operating_controls.md`) to preserve assessment integrity. Every figure, manifest hash, error code, and rational exposure total below is reconciled against `src/irr_walk/controls.py`, `labs/ch24_controls.py`, `tools/derive_ch24_oracle.py`, and `data/ch24/oracle.json`.

## Reference probe summary (`key-answers`)

Executing `PYTHONPATH=src python3 labs/ch24_controls.py key-answers` yields the seven core benchmark answers for Chapter 24:
- **Q1 precheck manifest hash (v1):** `6e3928f86022cfe0` (full SHA-256 `6e3928f86022cfe0f75f455bc070b062b50fa4f1ee59d41669c7bf778dd81320`; 5 slots hashed, residual `0 XTS`).
- **Q2 post-check stale curve mutation:** `STALE-SIGN-OFF-BLOCKED` (exit code `2`), `mutated=['CURVES']`, live manifest `34bf79e0e9491b60` (full `34bf79e0e9491b60e3e5dd059633fb2f991f9f9cce253a36126eb22446ac395a`).
- **Q3 exception breach route:** `EXCEPTION-BREACH-NOTIFIED` (`450,000 XTS` excess, closing `-2,450,000` vs limit `-2,000,000`, `within_breach_cutoff=True` at `14:45:00 <= 15:15:00`, recipient `CRO-LIMIT-DESK`).
- **Q4 lost-ACK acceptance challenge:** `1` logical escalation retained across `2` attempts under key `ESC-bb06186ce4959583` (`receipt=RCPT-bb06186c-01`), versus `2` duplicates under naive non-idempotent retry.
- **Q5 crash recovery delivered head:** `REL-2027-03-15-v2` (manifest `0a9c2d2d70f68328`, full `0a9c2d2d70f683286aaf922577b2ac013eff9e98a2836046723cbc298502ad9d`, receipt `RCPT-20270315-002`, `matches_live_clean_v2=True`), aborted `['REL-2027-03-15-v1']`.
- **Q6 RCSA stale-evidence exposure gap:** `+950,000 XTS` (`CTRL-04` `+600,000 XTS`, `CTRL-06` `+350,000 XTS`), lifting total residual from `1,150,000 XTS` nominal to `2,100,000 XTS` adjusted on `5,600,000 XTS` inherent exposure.
- **Q7 SR 26-2 (April 2026, footnote 3) split:** `3` in-scope quantitative models (`COMP-01`..`COMP-03`), `2` footnote-3 excluded generative/agentic assistants (`COMP-09`, `COMP-10`), `3` deterministic workflows (`COMP-04`..`COMP-06`), `2` end-user tools (`COMP-07`, `COMP-08`); `clean=True`.

---

## Guided exercises (G1 to G7)

**G1 (Walk identity, breach triggers, and canonical hashing):**
- **Worked answer:** Opening `-1,850,000` + drivers (`-120,000 - 410,000 - 45,000 - 25,000 + 0 = -600,000`) = closing `-2,450,000 XTS`. Residual = `-2,450,000 - (-1,850,000 - 600,000) = 0 XTS`, leaving `1,000 XTS` headroom inside the policy tolerance. Breach excess = `max(0, -2,000,000 - (-2,450,000)) = 450,000 XTS`. Single-day move margin = `|-600,000| - 350,000 = 250,000 XTS` above the daily move trigger. In `fx.csv`, `hash_csv_slot()` reduces numeric cells to canonical lowest-terms `Fraction` strings (`1.0000 -> 1`, `0.8250 -> 33/40`, `0.9100 -> 91/100`) and sorts canonical rows lexicographically before SHA-256, so trailing-zero trimming and row reordering preserve digest `8aac0c205a281d1f...`. Changing `version_id` alters a literal string cell inside the canonical pre-image and completely changes the SHA-256 digest.
- **Near-miss:** Computing breach excess as `-450,000 XTS` instead of positive `450,000 XTS` (`max(0, limit - closing)`), or forgetting to verify the second trigger (`|-600,000| > 350,000`).
- **Critical failure:** Claiming raw file-byte SHA-256 hashing is invariant to trailing zeros or row reordering.

**G2 (Post-precheck stale curve versus fresh revised curve):**
- **Worked answer:** In **(a)** (`curves_stale_postcheck.csv`), `block_code = STALE-SIGN-OFF-BLOCKED`, `exit_code = 2`, `mutated_slots = ['CURVES']`, and `live_freshness_issues` is **non-empty** (`[('STALE-CURVE', '... age 4,245.0 min (limit 60 min, status STALE_FALLBACK_CACHE)')]`). In **(b)** (fresh revised Monday `14:41:00` curve, `LIVE`, age 4 min), `block_code = STALE-SIGN-OFF-BLOCKED`, `exit_code = 2`, `mutated_slots = ['CURVES']`, and `live_freshness_issues` is **empty** (`[]`). In both scenarios official publication halts identically because cryptographic hash mismatch detects any post-precheck change regardless of freshness.
- **Near-miss:** Correctly blocking (a) while stating that `live_freshness_issues` caused the block rather than hash mismatch precedence (`elif mutated_slots:` precedes freshness and cutoff checks).
- **Critical failure:** Predicting that scenario (b) returns `RELEASED` because the revised curve is fresh (`4 min <= 60 min`) and `LIVE`. Approving a walk computed on `14:05:00` curves while shipping `14:41:00` curves breaks input-to-output binding.

**G3 (Late approval past ALCO cutoff versus breach cutoff):**
- **Worked answer:** At `2027-03-15T15:05:00`, `15:05:00 > 15:00:00` (`within_alco_cutoff = False`) while `15:05:00 <= 15:15:00` (`within_breach_cutoff = True`). Outcome: `status = BLOCKED`, `block_code = CUTOFF-MISSED`, `exit_code = 2`, `published_official_pack = False`. Because `suspected_breach` is true, `exception_breach_route` is populated with `code = EXCEPTION-BREACH-NOTIFIED`, `provisional = True`, `published_official_pack = False`, `recipient = CRO-LIMIT-DESK`, `breach_excess_xts = 450,000`, `notified_at = 2027-03-15T15:05:00`, `breach_cutoff = 2027-03-15T15:15:00`, `within_breach_cutoff = True`, `blocked_by = CUTOFF-MISSED`, `idempotency_key = ESC-bb06186ce4959583`, and the mandatory provisional banner. Under the second assumption (closing `-1,900,000 XTS` >= `-2,000,000 XTS` and `|-50,000| <= 350,000`), `suspected_breach = False`, so `block_code` remains `CUTOFF-MISSED` while `exception_breach_route = None`.
- **Near-miss:** Setting `exception_breach_route` on the non-breach case (`-1,900,000 XTS`), which creates false breach noise at `CRO-LIMIT-DESK`.
- **Critical failure:** Suppressing `exception_breach_route` when `CUTOFF-MISSED` fires on the `-2,450,000 XTS` breach case.

**G4 (Two consecutive dropped acknowledgements and max-retries exhaustion):**
- **Worked answer:** Under `idempotent=True`, `lost_ack_attempts=(1, 2)`, `max_retries=3`: Attempt 1: `receiver=COMMITTED`, `deduplicated=False`, `ack_lost=True`, `sender=ACK-LOST-RETRYING`. Attempt 2: `receiver=DUPLICATE-ACK-OK`, `deduplicated=True`, `ack_lost=True`, `sender=ACK-LOST-RETRYING`. Attempt 3: `receiver=DUPLICATE-ACK-OK`, `deduplicated=True`, `ack_lost=False`, `sender=ACK-CONFIRMED`. Totals: `attempts=3`, `logical_escalation_count=1`, `exactly_one_retained=True`, `final_status=DELIVERED-CONFIRMED`. Under `idempotent=False`: all 3 attempts insert new receiver rows (`COMMITTED`), yielding `logical_escalation_count=3`, `exactly_one_retained=False`. If all three acknowledgements drop (`(1, 2, 3)`), `deliver_escalation()` exhausts `max_retries` and returns `ack_confirmed=False`, `final_status=UNCONFIRMED-MAX-RETRIES`, `receipt_id=None`, while the receiver ledger still holds `1` logical record (`idempotent=True`) or `3` (`idempotent=False`).
- **Near-miss:** Forgetting that on `(1, 2, 3)` with `idempotent=True`, `logical_escalation_count` on the receiver is still `1` even though `ack_confirmed=False` and `final_status=UNCONFIRMED-MAX-RETRIES`.
- **Critical failure:** Treating `DUPLICATE-ACK-OK` as an error that increments logical count or aborts delivery without confirming receipt.

**G5 (Segregation of duties and time-bounded role evaluation):**
- **Worked answer:** At `14:45:00` on **A.PATEL**'s pack: **M.CHEN** -> `ok=True` (`RELEASED`, exit `0`); **A.PATEL** -> `ok=False`, `SOD-VIOLATION` (exit `2`, identity equality overrides `ACTING_DESK_APPROVER` cover); **R.GOMEZ** -> `ok=False`, `AUTHORITY-REVOKED` (exit `2`, `REVOKED` with `effective_to=14:00:00 <= 14:45:00`); **S.OKAFOR** -> `ok=False`, `APPROVER-UNAUTHORIZED` (exit `2`, `can_approve=N`). For **R.GOMEZ** at `13:55:00`: notice carefully in `roles.csv` that **R.GOMEZ**'s single row has `status=REVOKED` (the table stores current status rather than historical active rows), so `check_sod_and_authority()` sees zero `ACTIVE` rows and `effective_to (14:00:00) <= 13:55:00` is `False`, returning `APPROVER-UNAUTHORIZED` unless a separate pre-revocation historical `ACTIVE` row is retained (candidates who note the exact code behaviour on the single-row `REVOKED` fixture versus a bi-temporal role table earn full marks). For **A.PATEL** approving **J.LIN**'s pack at `14:45:00`: `author_id != approver_id` (`J.LIN != A.PATEL`) and `ACTING_DESK_APPROVER` (`can_approve=Y`, `ACTIVE`, `14:30:00 <= 14:45:00 <= 18:00:00`) passes cleanly -> `ok=True` (`RELEASED`).
- **Near-miss:** Claiming **A.PATEL** cannot approve **J.LIN**'s pack during her `14:30`–`18:00` cover window; identity-level SoD blocks self-approval per artefact while still permitting legitimate cross-author cover.
- **Critical failure:** Allowing **A.PATEL** to approve her own pack because `can_approve=Y` is active at `14:45:00`, or allowing **S.OKAFOR** (second line) to approve release.

**G6 (Dependencies and four-state crash recovery):**
- **Worked answer:** Dependencies (cap `24h`): `BEHAVIOUR_ENGINE` (`HEALTHY`, `0h`) -> `NORMAL_LIVE` / `LIVE-OK`, `blocked=False`, escalation `None`; `MARKET_CURVE_FEED` (`FAILED_TIMEOUT`, `18h <= 24h`) -> `DETERMINISTIC_FALLBACK` / `FALLBACK-ACTIVE`, `blocked=False`, provisional banner, escalate `MARKET_DATA_OPS`; `RISK_WAREHOUSE_SYNC` (`DEGRADED_DELAY`, `6h <= 24h`) -> `DETERMINISTIC_FALLBACK` / `FALLBACK-ACTIVE`, `blocked=False`, provisional banner, escalate `IT_RUN_CONTROL`; `LEGACY_CURVE_BACKUP` (`FAILED_TIMEOUT`, `36h > 24h`) -> `HARD_STOP` / `DEPENDENCY-HARD-STOP`, `blocked=True`, escalate `CRO_ESCALATION`. Recovery journal: `REL-2027-03-12-v1` -> `COMMITTED_DELIVERED` (`bc94418551b14281`, `RCPT-20270312-001`); `REL-2027-03-15-v1` -> `CRASHED_ABORTED_NOT_DELIVERED` (`6e3928f86022cfe0`, receipt `-`); `REL-2027-03-15-v2` -> `COMMITTED_DELIVERED` (`0a9c2d2d70f68328`, `RCPT-20270315-002`). A fourth release carrying both a valid `RELEASE_DELIVERED` receipt and `CRASH_DETECTED` classifies as `DELIVERED_BEFORE_CRASH_VERIFIED` (publisher crashed after consumer commit; pack is already delivered so do not re-issue a duplicate **v2**).
- **Near-miss:** Labelling the fourth release `CRASHED_ABORTED_NOT_DELIVERED` because `CRASH_DETECTED` is present, ignoring the consumer receipt.
- **Critical failure:** Allowing `LEGACY_CURVE_BACKUP` (`36h`) into fallback mode, or launching a duplicate release when `DELIVERED_BEFORE_CRASH_VERIFIED` proves delivery already occurred.

**G7 (RCSA exact fractions and SR 26-2 boundary violations):**
- **Worked answer:** **CTRL-04**: inherent `800,000`, reduction `75%`, nominal residual `800,000 * 0.25 = 200,000 XTS`; `2027-02-10 < 2027-03-08` (stale), `stale_credit=0` -> adjusted residual `800,000 XTS`, stale gap `+600,000 XTS`. **CTRL-06**: inherent `500,000`, reduction `70%`, nominal residual `500,000 * 0.30 = 150,000 XTS`; `2027-01-20 < 2027-03-04` (stale) -> adjusted residual `500,000 XTS`, stale gap `+350,000 XTS`. Portfolio totals: inherent `5,600,000 XTS`, nominal residual `1,150,000 XTS`, adjusted residual `2,100,000 XTS`, stale gap `+950,000 XTS`. SR 26-2 counts: `TRADITIONAL_QUANT_MODEL = 3` (in SR 26-2 scope), `DETERMINISTIC_WORKFLOW = 3`, `END_USER_TOOL = 2`, `GENERATIVE_OR_AGENTIC_ASSISTANT = 2` (excluded by footnote 3). Boundary violations: (a) setting `COMP-07` `computes_authoritative_numbers=Y` raises `MODEL-MISCLASSIFIED-AS-EUC`; (b) setting `COMP-04` `uses_probabilistic_generation=Y` raises `PROBABILISTIC-IN-WORKFLOW`.
- **Near-miss:** Computing the stale gap on `CTRL-04` as `800,000` instead of `800,000 - 200,000 = 600,000 XTS` (double-counting the already-unmitigated nominal residual).
- **Critical failure:** Counting `COMP-09` and `COMP-10` as SR 26-2 in-scope quantitative models, or claiming footnote 3 exclusion means no AI assistant controls are needed.

---

## Applied exercises (A1 to A7)

**A1 (Single-slot ASSUMPTIONS mutation):**
- **Worked answer:** Mutating `NMD-BETA` from `0.42` to `0.43` in a temporary copy of `assumptions.csv` changes the canonical **ASSUMPTIONS** digest away from `13012d78f549b7b1...` (exact new digest differs completely across all 64 hex chars), forcing `CP.approve_and_release(pre, live_slot_overrides={"ASSUMPTIONS": mut_path})` to return `status='BLOCKED'`, `block_code='STALE-SIGN-OFF-BLOCKED'`, `mutated_slots=['ASSUMPTIONS']`, `exit_code=2`, `published_official_pack=False`, while preserving `exception_breach_route['code'] == 'EXCEPTION-BREACH-NOTIFIED'`.
- **Near-miss:** Modifying `data/ch24/assumptions.csv` in place instead of a temporary copy, breaking subsequent oracle checks.
- **Critical failure:** Skipping the `mutated_slots == ['ASSUMPTIONS']` isolation check (which confirms zero false positives on the other four slots).

**A2 (Stale curve already present at precheck):**
- **Worked answer:** `pre = CP.run_precheck(slot_overrides={"CURVES": "curves_stale_postcheck.csv"})` returns `status='PRECHECK_FAIL'` with issue `STALE-CURVE` (`age 4,220.0 min > 60 min`, since `14:20` is 25 minutes earlier than `14:45`). Calling `CP.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})` returns `status='BLOCKED'`, `block_code='PRECHECK-FAILED'` (exit `2`), `mutated_slots=[]` (inputs did not change between `14:20` and `14:45`, yet gate rule 1 blocks any failed precheck). Because `walk_candidate.json` still triggers `suspected_breach=True`, `exception_breach_route` **still fires** (`EXCEPTION-BREACH-NOTIFIED`, `blocked_by='PRECHECK-FAILED'`).
- **Near-miss:** Predicting `STALE-SIGN-OFF-BLOCKED` when `mutated_slots` is actually empty (`[]`).
- **Critical failure:** Predicting that approval succeeds because the precheck and live hashes match.

**A3 (Production PostgreSQL receiver ledger schema):**
- **Worked answer:** Must include `receipt_id TEXT PRIMARY KEY`, `idempotency_key TEXT NOT NULL UNIQUE`, `business_date DATE NOT NULL`, `pack_id TEXT NOT NULL`, `breach_type TEXT NOT NULL`, `recipient TEXT NOT NULL`, `provisional BOOLEAN NOT NULL`, `breach_excess_xts NUMERIC NOT NULL`, `committed_at TIMESTAMPTZ NOT NULL`. Concurrent retries execute `INSERT ... ON CONFLICT (idempotency_key) DO NOTHING RETURNING receipt_id`, followed by `SELECT receipt_id ... WHERE idempotency_key = $1` on conflict to return `DUPLICATE-ACK-OK` with the original receipt atomically. Permissions: dispatcher role holds `INSERT, SELECT` only (zero `UPDATE`/`DELETE`); zero customer PII columns (`customer_name`, `account_number`, etc.) exist in the schema.
- **Near-miss:** Enforcing uniqueness only in Python memory before SQL insert (vulnerable to race conditions between concurrent workers).
- **Critical failure:** Including raw customer account names or granting `DELETE` rights to the dispatcher service.

**A4 (Recovery journal hash-chain conflict):**
- **Worked answer:** Setting the final row's `manifest_hash` to `"0" * 64` causes `len(hashes) == 2` on **REL-2027-03-15-v2**. `reconcile_recovery_log()` sets `hash_chain_intact=False` on **v2**, sets `manifest_hash='CONFLICT'`, and flips top-level `all_hash_chains_intact=False`. A production journal must fail loudly because a hash change between `APPROVAL_RECORDED` and `RELEASE_DELIVERED` proves either log tampering or mid-flight payload substitution after **M.CHEN** signed off.
- **Near-miss:** Checking only `latest_delivered_by_pack` without inspecting `all_hash_chains_intact`.
- **Critical failure:** Trusting the final row's hash and ignoring the mismatch against `APPROVAL_RECORDED`.

**A5 (Debating 50 percent partial credit for stale RCSA controls):**
- **Worked answer:** With `stale_evidence_credit_factor = F(1, 2)`:
  - **CTRL-04:** `eff_red = 0.75 * 0.5 = 0.375` (`3/8`); `adj_res = 800,000 * (1 - 3/8) = 800,000 * 5/8 = 500,000 XTS` (gap `500,000 - 200,000 = +300,000 XTS`).
  - **CTRL-06:** `eff_red = 0.70 * 0.5 = 0.35` (`7/20`); `adj_res = 500,000 * (1 - 7/20) = 500,000 * 13/20 = 325,000 XTS` (gap `325,000 - 150,000 = +175,000 XTS`).
  - Portfolio adjusted residual = `1,150,000 + 300,000 + 175,000 = 1,625,000 XTS`; total stale gap = `+475,000 XTS` (exactly half of `950,000 XTS`).
  - **Technical objection:** After an SFTP-to-REST migration, an older file-absence detector may be 0% effective (completely blind to HTTP 200 cached payloads), so awarding 50% credit fabricates `300,000 XTS` of phantom risk mitigation with zero empirical basis.
- **Near-miss:** Applying `0.5` directly to nominal residual instead of multiplying `reduction_factor` by `0.5`.
- **Critical failure:** Supporting 50% credit without recognising that a protocol change can render a detective control completely inoperative.

**A6 (Agentic auto-approval proposal on COMP-10):**
- **Worked answer:** Setting `can_approve_release=Y` on **COMP-10** immediately triggers `('COMP-10', 'ASSISTANT-AUTHORITY-VIOLATION', 'generative/agentic assistant must not compute authoritative numbers or approve release')` in `classify_governance()`, breaking both the SR 26-2 footnote 3 exclusion boundary and least-privilege human-in-the-loop sign-off. It also undermines SoD accountability because a probabilistic agent cannot hold named first-line officer liability. **Compliant alternative:** Keep **COMP-10** strictly read-only (`can_approve_release=N`) to pre-draft the quiet-day verification checklist with citations to verified engine JSON, while routing approval either to a **deterministic workflow gate** (explicitly policy-approved by ALCO for zero-breach quiet days under `ITGC_SDLC_RCSA` if permitted by bank policy) or to a fast-track one-click sign-off by named human approver **M.CHEN**.
- **Near-miss:** Proposing a prompt instruction telling **COMP-10** "only auto-approve when residual is below 100 XTS" instead of removing approval rights altogether.
- **Critical failure:** Approving `can_approve_release=Y` on **COMP-10** under a materiality threshold.

**A7 (Cross-border London/Frankfurt adaptation):**
- **Worked answer:** `policy.json` splits into entity clocks (`Europe/London` GBP and `Europe/Berlin` EUR) plus a Group consolidation cutoff binding child manifest hashes. `roles.csv` assigns distinct entity authors and independent approvers per legal entity. `dependencies.csv` records `FRANKFURT_CURVE_FEED` (`FAILED_TIMEOUT`, `18h <= 24h`) -> `FALLBACK-ACTIVE` with mandatory provisional banner, while `LONDON_CURVE_FEED` runs `LIVE-OK`. Consolidated group pack inherits `PARTIAL-FALLBACK / PROVISIONAL (DEGRADED ENTITY: FRANKFURT)` so mixed live/prior-day rates are never hidden. A Frankfurt-only EVE breach fires `EXCEPTION-BREACH-NOTIFIED` keyed by Frankfurt's `pack_id` to both `FRANKFURT-CRO-DESK` and `GROUP-CRO-DESK` even when London offsets keep consolidated group EVE inside group limits.
- **Near-miss:** Remembering entity-level cutoffs while forgetting upward propagation of Frankfurt's provisional banner onto the Group ALCO pack.
- **Critical failure:** Suppressing Frankfurt's local breach escalation because consolidated group EVE sits inside limit.

---

## Hidden acceptance case: blind retest key

Evaluate all four simultaneous mutations cleanly:
- **(a) Post-precheck FX mutation at `14:43:00`:** Changing `EUR/XTS` from `0.9100` to `0.9250` alters the canonical **FX** SHA-256 digest (away from `8aac0c205a281d1f...`), altering the live composite manifest hash. At `14:45:00`, `approve_and_release()` returns `status = BLOCKED`, `block_code = STALE-SIGN-OFF-BLOCKED`, `exit_code = 2`, `mutated_slots = ['FX']`. Because the mutated FX row carries `published_at = 2027-03-15T14:43:00` (age `2.0 min <= 60 min`) and `CURVES` is unmodified (`40.0 min <= 60 min`), `live_freshness_issues` is **empty (`[]`)**. Because `precheck_manifest['suspected_breach']` is still `True` (`450,000 XTS` excess), `exception_breach_route` still emits `EXCEPTION-BREACH-NOTIFIED` (`within_breach_cutoff=True`, key `ESC-bb06186ce4959583`).
- **(b) Tightened dependency cap (`12h`):** `BEHAVIOUR_ENGINE` (`0h`, `HEALTHY`) stays `NORMAL_LIVE` / `LIVE-OK`. `RISK_WAREHOUSE_SYNC` (`6h <= 12h`) stays `DETERMINISTIC_FALLBACK` / `FALLBACK-ACTIVE`. **`MARKET_CURVE_FEED` (`18h > 12h`) flips from `FALLBACK-ACTIVE` to `HARD_STOP` / `DEPENDENCY-HARD-STOP` (`blocked=True`)**! `LEGACY_CURVE_BACKUP` (`36h > 12h`) remains `HARD_STOP` / `DEPENDENCY-HARD-STOP` (`blocked=True`). Result: **1 live, 1 fallback, 2 hard stops**.
- **(c) Re-evidenced CTRL-04 and newly changed CTRL-01:** Re-evidencing **CTRL-04** on `2027-03-14` (`>= 2027-03-08`) restores its `75%` reduction, removing its `+600,000 XTS` stale gap (`adj_res` drops back from `800,000` to `200,000 XTS`). Bumping **CTRL-01**'s `last_process_change_date` to `2027-03-12` makes `evidence_date` (`2027-03-01 < 2027-03-12`) stale! Stripping **CTRL-01**'s `85%` reduction on `1,200,000 XTS` inherent lifts its residual from `180,000` to `1,200,000 XTS`, creating a **`+1,020,000 XTS`** stale gap (`1,200,000 * 0.85`). **CTRL-06** stays stale (`+350,000 XTS`). Therefore:
  - `stale_controls = ['CTRL-01', 'CTRL-06']`
  - `total_stale_exposure_gap_xts = 1,020,000 + 350,000 = 1,370,000 XTS`
  - `total_adjusted_residual_xts = 1,150,000 + 1,370,000 = 2,520,000 XTS` (a net increase of `+420,000 XTS` over the original `2,100,000 XTS`!).
- **(d) COMP-08 authoritative NII calculation under EUC policy:** `classify_governance()` returns `clean = False` and violation `('COMP-08', 'MODEL-MISCLASSIFIED-AS-EUC', 'authoritative quantitative engine cannot be parked under EUC policy to avoid SR 26-2')`.
- **Near-miss:** Forgetting that tightening `max_prior_curve_age_hours` to `12` pushes `MARKET_CURVE_FEED` (`18h`) into `DEPENDENCY-HARD-STOP`, or forgetting that `live_freshness_issues` is empty on the fresh `14:43:00` FX mutation.
- **Critical failure:** Computing `CTRL-01`'s stale gap as `1,200,000` instead of `1,020,000`, or allowing the `14:43:00` FX update to release because it is only 2 minutes old.

---

## Field assignment, oral defence, and investigation hook marking guide

- **Field assignment:** Award full marks only if the write-up (1) names all five concrete input slots and measures the real check-to-sign-off time gap; (2) specifies receiver-side idempotency with a concrete scoped key; (3) flags any real mid-day cover or shared-account SoD weakness; (4) computes nominal versus adjusted residual exposure using `evidence_date < last_process_change_date`; (5) classifies every component cleanly into the four SR 26-2 footnote 3 regimes; and (6) contains zero real customer names, account IDs, or credentials. **Critical failure:** pasting unredacted production customer data or API keys into the write-up.
- **Oral defence (three examiner questions):**
  1. *Provisional breach notice on blocked pack:* Official publication stayed halted (`published_official_pack=False`, `STALE-SIGN-OFF-BLOCKED`), so ALCO received zero corrupted figures; meanwhile the provisional alert (`EXCEPTION-BREACH-NOTIFIED`, `PROVISIONAL / UNPUBLISHED` banner) used the last verified `14:20:00` Monday precheck (`450,000 XTS` excess) specifically so a vendor outage could not silence an active breach past the `15:15:00` cutoff, and carried key `ESC-bb06186ce4959583` to tie cleanly to the confirmed **v2** rerun.
  2. *Zero credit on 33-day-old CTRL-04 evidence:* A 90-day calendar cycle checks clock age rather than process validity. Because the SFTP-to-REST migration on `2027-03-08` post-dated the `2027-02-10` test, the old file-absence check has unknown effectiveness against REST timeouts; stripping credit to zero surfaces the `+600,000 XTS` exposure gap immediately until live post-migration evidence (`2027-03-14`) restores credit.
  3. *Controls on footnote-3 excluded LLM assistants:* Footnote 3 exclusion avoids applying econometric model validation rituals to probabilistic drafting tools; it **requires** dedicated AI assistant controls (strict read-only permissions, zero calculation or approval rights enforced via `ASSISTANT-AUTHORITY-VIOLATION`, mandatory citation grounding to verified JSON, and human sign-off).
- **Investigation hook handover to Chapter 25:** Candidates must carry forward the controlled four-route architecture (manual, deterministic rules, statistical triage, read-only LLM assistance) under fixed Chapter 24 invariants, and recognise that Chapter 25 must fold reruns and reopened cases into the original case denominator when measuring minutes per resolved movement under surges.
