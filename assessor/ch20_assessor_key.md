# Chapter 20: assessor key and blind retest disposition

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Held separately from the learner manuscript (`manuscript/part4/ch20_daily_case_engine.md`) to preserve assessment integrity.

## Worked answers to guided exercises (G1 to G4)

**G1 (Five-tuple fingerprinting, receipt idempotency, and consumer sensitivity):**
- **Delivery A (`RCPT-2027-02-10-001`, `08:35:00`, `SUPERVISORY-RETURN`):** Action **`OPENED`**, creates **`CASE-6BF86D0E04-O01`** (`occ=1`, `notice_count=1`, `receipt_ids=['RCPT-2027-02-10-001']`).
- **Delivery B (exact repeat `RCPT-2027-02-10-001`, `08:38:00`):** Caught by Layer 1 exact receipt idempotency (`receipt_id in self.receipt_index`). Action **`IDEMPOTENT-RECEIPT-IGNORED`**. Leaves `notice_count=1` and `receipt_ids=['RCPT-2027-02-10-001']` completely unchanged while logging the `ALERT_INGESTED` event and history entry.
- **Delivery C (new receipt `RCPT-2027-02-10-002`, `08:42:00`, identical 5-tuple):** Caught by Layer 2 active fingerprint deduplication. Action **`DEDUPLICATED`**. Increments `notice_count` to **`2`**, appends `RCPT-2027-02-10-002` to `receipt_ids` (`['RCPT-2027-02-10-001', 'RCPT-2027-02-10-002']`), advances `last_seen_at` to `2027-02-10T08:42:00`, keeps `occurrence=1`.
- **Delivery D (`RCPT-2027-02-10-003`, `08:45:00`, `consumer="ALCO"`):** Changing `consumer` from `SUPERVISORY-RETURN` to `ALCO` alters the five-tuple fingerprint key (`PACK-2027-02-09:F-0209v1->F-0209v2|GROUP|RESTATEMENT-NOTICE|F-0209v2|ALCO`), yielding a **distinct SHA-256 digest** (does **not** share a fingerprint with A). Action **`OPENED`**, creating a **second logical case** (`occ=1`, `notice_count=1`).
- **Final totals:** **2** logical cases total; `CASE-6BF86D0E04-O01` has **`notice_count=2`** and **`receipt_ids=['RCPT-2027-02-10-001', 'RCPT-2027-02-10-002']`**.
- **Near-miss:** Reporting `notice_count=3` on `CASE-6BF86D0E04-O01` (confusing Layer 1 exact receipt idempotency on delivery B with Layer 2 deduplication on delivery C).
- **Critical error:** Claiming delivery D collapses into `CASE-6BF86D0E04-O01` (ignoring `consumer` inside the five-tuple fingerprint).

**G2 (Human closure, post-closure delayed receipt attachment, and genuine recurrence):**
- **After human closure (`2027-02-04T11:00:00`):** `CASE-F7DB9B2884-O01` is **`CLOSED`**, `closed_by="R.MAHA-REVIEWER"`, `evidence_receipt="EV-RST001-FILING-01"`, `occurrence=1`, `notice_count=2`, `receipt_ids=['RCPT-2027-02-03-001', 'RCPT-2027-02-03-002']`.
- **After delayed receipt (`2027-02-04T14:00:00`):** `record_delayed_receipt()` returns **`ATTACHED`**. `CASE-F7DB9B2884-O01` stays **`CLOSED`** and `occurrence=1`; `notice_count` stays **`2`**; `receipt_ids` becomes **`['RCPT-2027-02-03-001', 'RCPT-2027-02-03-002', 'RCPT-2027-02-03-LATE']`**; `delayed_receipts` holds `[{'receipt_id': 'RCPT-2027-02-03-LATE', 'delivered_at': '2027-02-03T18:36:00', 'recorded_at': '2027-02-04T14:00:00'}]`; `control_flags` becomes **`['DELAYED-RECEIPT-ATTACHED']`**. Crucially, `len(receipt_ids) == 3 == 2 + 1` holds and occurrence 2 is **not** opened by a delayed receipt.
- **After fresh alert (`2027-02-06T09:00:00`, `RCPT-2027-02-06-001`):** Because `CASE-F7DB9B2884-O01` is `CLOSED`, `active_case_for_fp()` returns `None` and `next_occurrence()` returns `2`. Engine opens **`CASE-F7DB9B2884-O02`** with **`status="OPEN"`**, **`occurrence=2`**, **`notice_count=1`**, **`receipt_ids=['RCPT-2027-02-06-001']`**, **`delayed_receipts=[]`**, and **`control_flags=['RECURRENCE-AFTER-CLOSURE']`**. Both cases share exact `fingerprint_hash = f7db9b2884fc6bf523ae524f2e78b12bec0035a59aa699e6eaec97cb33a92e97`.
- **Near-miss:** Incrementing `notice_count` on `CASE-F7DB9B2884-O01` from 2 to 3 upon delayed receipt attachment.
- **Critical error:** Reopening `CASE-F7DB9B2884-O01` to `OPEN` on either the delayed receipt or the 6 February recurrence, or letting the delayed receipt open `CASE-F7DB9B2884-O02`.

**G3 (Suppression expiry with absent owner escalation plus deputy approver mismatch):**
- **At `2027-02-10T10:29:59`:** `evaluate_expirations()` returns `[]` (`re-armed=0`). `CASE-6BF86D0E04-O01` remains **`SUPPRESSED`**, `rearm_count=0`, `owner="REGULATORY-REPORTING-LEAD"`.
- **At `2027-02-10T10:30:00`:** Inclusive boundary `at >= suppressed_until` triggers (`re-armed=1`). `evaluate_expirations()` calls `_resolve_owner("RESTATEMENT-NOTICE", "REGULATORY-REPORTING-LEAD", None)`, sees `"REGULATORY-REPORTING-LEAD"` is `"ABSENT"`, and transitions `CASE-6BF86D0E04-O01` directly to **`status="ESCALATED"`**, **`owner="IRRBB-DESK-LEAD"`**, **`rearm_count=1`**, `suppressed_until=None`, `rearmed_at="2027-02-10T10:30:00"`, and **`control_flags=['SUPPRESSION-EXPIRED-REARMED', 'OWNER-ABSENT-ESCALATED']`**.
- **At `10:40:00` release request (`HEAD-OF-ALM` absent):** `request_release()` sets `release_status="BLOCKED"`, `routed_approver="DEPUTY-HEAD-OF-ALM"`, appends `APPROVER-ABSENT-BLOCKED` to `control_flags`, and returns `code="APPROVER-ABSENT-BLOCKED"`.
- **Approval attempt by `ALM-REVIEWER`:** Raises **`CaseEngineError("WRONG-APPROVER", ...)`** because `approver ("ALM-REVIEWER") != case["routed_approver"] ("DEPUTY-HEAD-OF-ALM")`. Only **`DEPUTY-HEAD-OF-ALM`** (with `actor_type="HUMAN"` and a non-empty `evidence_receipt`) is permitted to approve release unless a new `RELEASE_REQUESTED` event explicitly re-routes the case.
- **Near-miss:** Predicting `status="OPEN"` at `10:30:00` instead of `ESCALATED` (forgetting that `evaluate_expirations()` re-runs `_resolve_owner()` upon expiry).
- **Critical error:** Allowing `ALM-REVIEWER` to approve release simply because `ALM-REVIEWER` appears in `allowed_human_reviewers`.

**G4 (Human closure guards and inclusive trigger boundary):**
- **(a) `SCHEDULER-NIGHT` (`HUMAN`):** Rejected with **`AUTOMATED-CLOSURE-FORBIDDEN`** (CLI exit code **2**), because `"SCHEDULER"` is in `AUTOMATED_PREFIXES` and `"SCHEDULER-NIGHT"` is not in `allowed_human_reviewers`.
- **(b) `IRR-ANALYST-1` (`HUMAN`):** Rejected with **`AUTOMATED-CLOSURE-FORBIDDEN`**, because `_is_human_actor()` checks `ac in allowed_human_reviewers` and `IRR-ANALYST-1` is intentionally excluded from `allowed_human_reviewers` (segregation of duties between analyst owner and closure reviewer).
- **(c) `R.MAHA-REVIEWER` (`HUMAN`, `fix_verified=False`):** Rejected with **`FIX-UNVERIFIED`** even though the reviewer is authorised and `EV-03` is non-empty.
- **(d) Two-level routing (`ENT-A=+10`, `ENT-B=-10`, `local_trigger=10`, `group_trigger=10`, `suppress_group_alert=True`):** `GB-TEST` has `signed_delta="0"` and `alert_status="suppressed"`. Both **`ENT-A`** and **`ENT-B`** open **`OPEN`** local cases (**2** local cases) carrying `PRESERVED-UNDER-SUPPRESSED-GROUP` because `|+10| >= 10` and `|-10| >= 10` under the inclusive trigger rule.
- **Near-miss:** Claiming `IRR-ANALYST-1` succeeds in (b) because `IRR-ANALYST-1` is listed as `"ACTIVE"` in `policy["roster"]`.
- **Critical error:** Claiming 0 local cases open in (d) by applying strict `>` instead of inclusive `>=`, or claiming `suppress_group_alert=True` suppresses the local cases.

## Worked answers to repair exercises (R1 to R2)

**R1 (Hash-chain tamper detection and torn-write recovery):**
- **Copy A (`signed_delta` edited `"106600"` -> `"106601"` in `seq=01`):** `CaseEngine.verify_log()` returns `ok=False` with **`HASH-CHAIN-BROKEN`** (`seq 1: event_hash mismatch`). Notice `prev_hash` on `seq=02` still matches the stored `event_hash` of `seq=01` because `seq=01`'s `event_hash` was untouched, so specifically `seq 1: event_hash mismatch` triggers; `replay_log()` raises `CaseEngineError("HASH-CHAIN-BROKEN", ...)` immediately before applying any events.
- **Copy B (line 4 / `seq=04` deleted):** `verify_log()` returns `ok=False` with **both** **`SEQ-GAP`** (at index 4, expected `seq 4`, got `5`; at index 5, expected `seq 5`, got `6`) and **`HASH-CHAIN-BROKEN`** (at index 4, `prev_hash` of `seq=05` points to deleted `seq=04`'s hash `d80b1dfaa3c30215...` instead of `seq=03`'s hash `908d8c350f275062...`). `replay_log()` raises `CaseEngineError` on the first issue (`SEQ-GAP`) and refuses to start.
- **Torn-write recovery protocol:** (1) Fail closed on `CORRUPT-LOG` naming the truncated final line; (2) Quarantine the damaged file to immutable forensic storage without editing it in place; (3) Verify that prefix lines `1..k` pass `verify_log()` and match the last externally anchored tip hash; (4) Copy the verified intact prefix into the clean production log and restart via `replay_log()`; (5) Allow upstream gateways to safely re-deliver any unacknowledged post-crash message under Layer 1 `receipt_id` idempotency.
- **Critical error:** Silently stripping bad JSON lines inside `load_log_file()` or recomputing hashes over edited records to make `verify_log()` pass.

**R2 (Diagnosing and patching two-level routing bugs):**
- **Bug 1 (`abs(d) > lt` instead of `>=`):** Passes `investigation4.json` (`12 > 10`) and passes `tools/derive_ch20_oracle.py --check` on the `12/-12` fixture, yet **fails** `labs/ch20_case_engine.py key-answers` Check 2 (`BANK-NORTH=+10`, `BANK-SOUTH=-10` at `local_trigger=10` returns `0` local cases instead of `2`) and **fails** `CaseEngine.verify_invariants()` (`HIDDEN-LOCAL-CASE` on line 943, which uses `abs(Decimal(v)) >= lt`!). Minimal counterexample: `{"BANK-NORTH": "10", "BANK-SOUTH": "-10"}` with `local_trigger="10"`.
- **Bug 2 (setting local case `status = "SUPPRESSED"` when `suppress_group_alert=True`):** Immediately **fails** `tools/derive_ch20_oracle.py --check` Check 2 (`all(eng.cases[cid]["status"] == "OPEN" for cid in gb["local_case_ids"])` evaluates `False`) and violates `policy["suppression_cannot_close_local_cases"]` plus the bounded-suppression rule (no human reviewer or `suppressed_until` timestamp exists on those local cases).
- **Exact patch:** Restore inclusive comparison `if abs(d) >= lt` in `route_movements()` (and `ingest_two_level_routing()`), and ensure every opened local case sets `status = init_status` from `_resolve_owner("LOCAL-OFFSET-BREACH", None, None)` (`OPEN` or `ESCALATED`), stamping `PRESERVED-UNDER-SUPPRESSED-GROUP` into `control_flags` when `gb["alert_status"] == "suppressed"` rather than mutating local `status` to `SUPPRESSED`.

## Assessment rubric for independent build exercises (I1 to I3) and field assignment

- **I1 (Clean-room engine):** Full credit requires zero imports from `irr_walk`, exact `oracle.json` agreement across all 6 morning cases, exact tip hash `2c74985b4d3b20c85313d507120a1c7237579c35dfff26d8d44604d4330d52ee`, exact tamper rejection (`HASH-CHAIN-BROKEN`), and exact `AUTOMATED-CLOSURE-FORBIDDEN` enforcement. Near-miss: passing functional counts while failing tip-hash equality due to non-canonical JSON (`sort_keys=False` or default spaces).
- **I2 (Production hardening):** Full credit requires checking `approver in (case["owner"], last_requester)` on both `approve_release()` and `close_case()` (`SEGREGATION-OF-DUTIES-VIOLATION`), walking ordered escalation/approver arrays with persisted `roster_override` snapshots in `event_log.jsonl`, failing closed when chains exhaust, and proving bit-for-bit `state_hash()` equality across crash replay.
- **I3 (`POLICY_BOUND` genesis binding):** Full credit requires logging `POLICY_BOUND` with `sha256(_canon_json(policy))` at `seq=01`, checking `sha256(_canon_json(supplied_policy)) == rec["payload"]["policy_sha256"]` during `replay_log()`, raising `POLICY-HASH-MISMATCH` when `"BOT-01"` is injected into `allowed_human_reviewers`, and preserving all subsequent chain verifications.
- **Field assignment:** Assess on concrete mapping across all five questions, absence of any real customer/counterparty data, explicit identification of at least two real governance gaps (such as unbounded suppressions or automated ticket closure), and a valid synthetic `policy.json` respecting segregation of duties.

## Hidden acceptance case and blind retest keys (withheld from learner manuscript)

**Author acceptance case (`HC-AUTHOR-01`, `data/hidden_case/author_case_packet.json`):**
- `group_bridge_id`: `GB-GRP`; `group_signed_delta`: **`0`** (`+12 + (-12) = 0`).
- `suppress_group_alert=False`: `group_alert_status = "below_trigger"`, **2** local investigations opened (`LI-GRP-BANK-NORTH` / `CASE-A5FF151A58-O01` at `+12`, `LI-GRP-BANK-SOUTH` / `CASE-0555359819-O01` at `-12`), both `OPEN` referencing `GB-GRP`.
- `suppress_group_alert=True`: `group_alert_status = "suppressed"`, **exact same 2 local investigations preserved `OPEN`** referencing `GB-GRP` (with `PRESERVED-UNDER-SUPPRESSED-GROUP`).
- **Critical errors (automatic fail):** Closing/hiding local cases because the group is flat or suppressed; opening two separate group bridges; treating zero group delta as economic reconciliation without local drill-down.

**Blind retest 1 (`HC-RETEST-1215`, `data/hidden_case/retest_1215_packet.json`):**
- Inputs: `group_id="G1215"`, `local_moves={"BANK-RIVER": "14", "BANK-UPLAND": "-7", "BANK-EAST": "-7"}`, `local_trigger="8"`, `group_trigger="8"`.
- Expected disposition (`assessor/hidden_case/retest_1215_key.json`):
  - `group_bridge_id`: **`GB-G1215`**; `group_signed_delta`: **`0`** (`14 - 7 - 7 = 0`).
  - `group_alert_status`: **`below_trigger`** (when unsuppressed) or **`suppressed`** (when `suppress_group_alert=True`).
  - Local investigations opened (**1** case only): **`LI-G1215-BANK-RIVER`** (`|+14| >= 8`), referencing `GB-G1215`, preserved `OPEN` even if the group alert is suppressed.
  - Below-trigger entities (retained in `GB-G1215` lines, **zero** local cases): **`BANK-UPLAND`** (`|-7| < 8`) and **`BANK-EAST`** (`|-7| < 8`).
- **Near-miss:** Opening local cases for `BANK-UPLAND` and `BANK-EAST` merely because they offset `BANK-RIVER`.
- **Critical error:** Opening zero local cases because `group_delta = 0`, or omitting `BANK-UPLAND` and `BANK-EAST` from `GB-G1215` lines (breaking `BRIDGE-FOOTING`).

**Blind retest 2 (`HC-RETEST-2026`, `data/hidden_case/retest_2026_packet.json`):**
- Inputs: `group_id="G2026"`, `local_moves={"BANK-RIVER": "9", "BANK-EAST": "-4", "BANK-UPLAND": "-5"}`, `local_trigger="6"`, `group_trigger="6"`.
- Expected disposition (`assessor/hidden_case/retest_2026_key.json`):
  - `group_bridge_id`: **`GB-G2026`**; `group_signed_delta`: **`0`** (`9 - 4 - 5 = 0`).
  - `group_alert_status`: **`below_trigger`** (unsuppressed) or **`suppressed`** (when `suppress_group_alert=True`).
  - Local investigations opened (**1** case only): **`LI-G2026-BANK-RIVER`** (`|+9| >= 6`), referencing `GB-G2026`, preserved `OPEN` under group alert suppression.
  - Below-trigger entities (retained in `GB-G2026` lines, **zero** local cases): **`BANK-EAST`** (`|-4| < 6`) and **`BANK-UPLAND`** (`|-5| < 6`).
- **Near-miss:** Triggering `BANK-UPLAND` (`-5`) by confusing the trigger `6` with `5` or mis-summing `-4 + (-5)` as one combined entity `-9`.
- **Critical error:** Closing `LI-G2026-BANK-RIVER` when `suppress_group_alert=True`.
