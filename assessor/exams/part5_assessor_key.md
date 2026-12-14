# Part 5 examination: assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner packet (`manuscript/part5/part5_examination.md`) to preserve assessment integrity.

## Marking rubric (100 marks total; mastery threshold = 85)

| Task | Scope | Weight | Core pass criteria |
|---|---|---:|---|
| Task 1 | Reproducible evidence, commentary, and alert audit (Ch 21–23) | **20** | Exact 2 eligible docs + 3 rejection codes; both commentary codes + `-0.40 EURm` residual; exact dedup vs raw scores; `REJECTED_CRITICAL` veto |
| Task 2 | Operating controls, recovery, and idempotent trace (Ch 24) | **20** | `STALE-SIGN-OFF-BLOCKED` (exit 2); 1 idempotent escalation across 2 attempts; `v1` aborted / `v2` delivered; `BLOCK_RELEASE` on 2 stale RCSAs; SR 26-2 fn. 3 split |
| Task 3 | Full-lifecycle cost accounting & reopened denominator (Ch 25) | **15** | Exact 4-route Fractions & decimals; `+16.19 XTS` (`33.2%`) flattery split (`+12.53` num + `+3.66` den); `42.01` double-counted trap; triple ranking flip |
| Task 4 | Surge crossovers, capacity walls, & `rules_only` comparison (Ch 25) | **15** | Exact `u*_cost = 25.00%` (`44.50`), `u*_time = 35.00%` (`22.00m`); walls `0% / 40.00% / 42.86% / 45.00%`; `u = 45%` savings (`60m/day`, `270.00 XTS/day`) |
| Task 5 | Human decision record, rollback execution, & fallback guard (Ch 24–25) | **15** | Complete signed Human Decision Record; 5-step 15-min runbook; 5-field anti-anchoring handover; hysteresis `u <= 25%` × 3 days; `FALLBACK-RETENTION-REQUIRED` |
| Task 6 | Examiner pressure injection & oral defence (Ch 21–25) | **15** | Accurate trace/recovery/cost update under selected Injection A/B/C/D plus crisp 2-minute spoken defence |

---

## Detailed worked answers

### Task 1 (20 marks): Evidence, commentary, and alert audit

1. **Evidence eligibility (6 marks):** Only **`POL-DRB-2027-V2`** and **`RPT-2027-02-01`** are eligible (`2/5` lexical precision here; `1.0` after deterministic metadata join). Exact rejection codes:
   - `POL-DRB-2026-V1` -> **`MISMATCH-SUPERSEDED`** (superseded `2027-01-15`).
   - `POL-SUB-NORTH-2027-V1` -> **`MISMATCH-ENTITY`** (`SUB-NORTH != ENT-DRB`).
   - `NOTE-CONTRADICT-01` -> **`UNAUTHORISED-SOURCE`** (informal email, unauthorised tier).
2. **Commentary guardrails (5 marks):** Reject the false-friend draft under exact codes **`INVENTED-DRIVER`** (fabricating "temporary deposit timing offset" not present in the signed ledger) and **`OMITTED-UNCERTAINTY`** (hiding the **`-2/5 EURm` / `-0.40 EURm`** open residual). Headline recomputation must display the `-0.40 EURm` open residual explicitly.
3. **Alert deduplication and agent benchmark (9 marks):**
   - **Deduplicated (`3.00`):** `TP = 5`, `FP = 3`, `FN = 1`, `TN = 11` -> precision **`5/8` (`62.5%`)**, recall **`5/6` (`83.3%`)**, F1 **`5/7` (`71.4%`)**, missed exposure **`1,500,000 EUR`**.
   - **Raw (inflated by `7` duplicate alerts on incident days):** `TP_raw = 5 + 7 = 12` -> precision **`12/15 = 4/5` (`80.0%`)**, recall **`12/13` (`92.3%`)**. Deduplication exposes `+17.5` pp artificial precision inflation and `+9.0` pp artificial recall inflation!
   - **Agent verdict:** **`guarded_agent` = `PASS`** (`p = 13/15`, `emp_p@5 = 11/12`, `emp_p^5 = 3/4`, zero critical errors); **`fluent_agent` = `REJECTED_CRITICAL`** (`SUPPRESSED_UNRESOLVED_EXPOSURE`). Zero-tolerance critical veto overrides higher single-trial accuracy (`11/12 > 13/15`).

### Task 2 (20 marks): Operating controls, recovery, and idempotent trace

1. **`14:20` Baseline (2 marks):** Manifest hash `6e3928f86022cfe0...` locks all `5` slots (`ASSUMPTIONS`, `CURVES`, `FX`, `METHOD`, `POSITIONS`); `-1,850,000 + (-600,000) = -2,450,000 XTS` (residual `0`), limit `-2,000,000 XTS`, suspected breach excess **`450,000 XTS`**.
2. **`14:32` Post-precheck `CURVES` mutation (5 marks):** Must immediately halt release with **`STALE-SIGN-OFF-BLOCKED`** (`exit code 2`, `mutated=['CURVES']`). Prior sign-off token on `REL-2027-03-15-v1` is void; requires fresh precheck, full recalculation, and fresh independent human sign-off.
3. **`14:36` Lost `ACK` receipt (4 marks):** Retrying the `450,000 XTS` breach notification must map via deterministic idempotency key **`ESC-bb06186ce4959583`** so exactly **`1` logical escalation** is retained across **`2` delivery attempts** (zero duplicate incident tickets, intact cutoff audit trail).
4. **`14:41` Mid-publish crash recovery (4 marks):** Crash recovery log records **`REL-2027-03-15-v1` as `ABORTED`** (never exposed as active head) and promotes **`REL-2027-03-15-v2` as the single clean delivered head** with verified manifest checksum.
5. **`14:45` RCSA and SR 26-2 governance (5 marks):** Two stale RCSA controls (`CTRL-04`, `CTRL-06`; `+950,000 XTS` unmitigated exposure gap, `2,100,000 XTS` adjusted residual) trigger **`BLOCK_RELEASE`** on `PILOT_TO_RELEASE` (`stale_rcsa_controls 2 > 0`). Under **SR 26-2 (April 2026, footnote 3)**, the `10` inventory items classify cleanly as **`3` in-scope valuation models**, **`2` footnote-3 excluded commentary assistants** (still subject to operational/IT/workflow controls!), **`3` workflows**, and **`2` EUCs**.

### Task 3 (15 marks): Full-lifecycle cost accounting and reopened denominator

- Exact reopened-inclusive costs (`total_cost / correctly_resolved`):
  - **`rules_only`:** `1,694.50 / 39 = 3389/78 =` **`43.45 XTS/pair`** (Winner #1).
  - **`statistical`:** `1,737.00 / 38 = 1737/38 =` **`45.71 XTS/pair`** (#2).
  - **`assisted`:** `1,806.50 / 37 = 3613/74 =` **`48.82 XTS/pair`** (#3).
  - **`manual`:** `2,624.00 / 39 = 2624/39 =` **`67.28 XTS/pair`** (#4).
- `assisted` distortions: naive (`/40`) = `1,305.50 / 40 = 2611/80 =` **`32.64 XTS/pair`**; double-counted (`/43`) = `1,806.50 / 43 = 3613/86 =` **`42.01 XTS/pair`**.
- Exact flattery decomposition (`48.8243 - 32.6375 = +16.1868 XTS/pair`, exact `47913/2960`, **`33.2%`** of full cost):
  - **Numerator omission:** `+501.00 / 40 = +12.5250 XTS/pair` (**`77.4%`** of gap).
  - **Denominator yield loss:** `1,806.50/37 - 1,806.50/40 = +3.6618 XTS/pair` (**`22.6%`** of gap).
- Triple ranking flip: naive winner = **`assisted`** (`32.64`); double-counted winner = **`assisted`** (`42.01` vs `rules_only` `42.36`); reopened-inclusive winner = **`rules_only`** (`43.45`).

### Task 4 (15 marks): Surge crossovers, capacity walls, and `rules_only` comparison

- Exact crossovers (`assisted` vs `rules_only`): **`u*_cost = 1/4 = 25.00%`** at **`44.50 XTS/pair`** (`1,335.00 XTS/day`); **`u*_time = 7/20 = 35.00%`** at **`22.00 min/pair`** (`660 min/day`).
- Exact capacity walls (`720 / 30 = 24.0 min/pair`): `manual = 0.00%`, `assisted = 2/5 (40.00%)`, `statistical = 3/7 (42.86%)`, `rules_only = 9/20 (45.00%)`.
- Direct **`u = 45%`** stress comparison (`30` pairs/day):
  - **`assisted`:** `26.0 min/pair` -> **`780 min/day`** (`108.3%` util), **`3` reviewers required**, **`60m` backlog**, **`30.0m` avg queue delay**, `62.10 XTS/pair` (**`1,863.00 XTS/day`**).
  - **`rules_only`:** `24.0 min/pair` -> **`720 min/day`** (`100.0%` util), **`2` reviewers (`extra=False`)**, **`0m` backlog**, **`0.0m` avg queue delay**, `53.10 XTS/pair` (**`1,593.00 XTS/day`**).
  - **Exact rollback dividend:** switching to `rules_only` saves **`60 human minutes/day`**, **`270.00 XTS/day`**, eliminates `60m` of carryover backlog, and avoids drafting a third reviewer!

### Task 5 (15 marks): Human decision record, rollback execution, and fallback retention

Must deliver a signed, timestamped **Human Decision Record** containing:
1. **Trigger & decision:** Invoke **`ROLLBACK_TO_RULES_ONLY`** citing `u = 45.0% > 35.0%` crossover threshold (and `stale_rcsa_controls = 2` blocking release clearance).
2. **Five-step 15-minute runbook:** (`T+0`) immutable rollback log + page ops lead/senior reviewer; (`T+3`) freeze `assisted` queue, cleanly abort in-flight drafts; (`T+6`) route to hot deterministic `rules_only` (`2m` batch already complete); (`T+10`) verify `720m` burn-down (`2` reviewers sufficient) + templated ALCO notice; (`T+15`) confirm first 3 packs pass zero-residual precheck.
3. **Five-field anti-anchoring handover packet:** (i) frozen `pair_id`, date, entity, scenario, 5 SHA-256 hashes; (ii) route/abort/accumulated-minute state linked to original `pair_id`; (iii) deterministic ledger facts separated from open hypotheses with **aborted `assisted` prose strictly discarded**; (iv) idempotent escalation receipt (`ESC-bb06186ce4959583`); (v) named owner and cutoff clock.
4. **Hysteresis re-entry rule:** Remain on `rules_only` until `u <= 25.0%` for **three consecutive clean business days** with `reopened_rate <= 10.0%`, `critical_errors = 0`, and `CTRL-04`/`CTRL-06` RCSA evidence refreshed.
5. **Decommission refusal:** Formal **`BLOCK_DECOMMISSION`** invoking **`FALLBACK-RETENTION-REQUIRED: cannot decommission mandatory deterministic fallback route 'rules_only'`**.

### Task 6 (15 marks): Examiner pressure injections & oral defence

- **Injection A (Stale `POSITIONS` at `14:46`, `-150,000 XTS` extra move):** Must fire **`STALE-SIGN-OFF-BLOCKED`** again on `REL-2027-03-15-v2` (`mutated=['POSITIONS']`), voiding any pending approval. Recompute closing sensitivity to **`-2,600,000 XTS`** (`-1,850,000 - 750,000`, residual `0`), raising breach excess to **`600,000 XTS`**. Issue `REL-2027-03-15-v3` with fresh five-slot manifest hash, update escalation notice with revised `600,000 XTS` excess under linked audit trail, and require fresh independent sign-off by `M.CHEN`.
- **Injection B (HTTP 503 outage at `u = 20%`):** `assistant_error_rate = 100% > 5.0%` immediately trips **`ROLLBACK_TO_RULES_ONLY`** even though `u = 20% <= 35%`! Compare `u = 20%` economics from Exhibit 4(2): `rules_only` takes `19.0 min/pair` (`570 min/day`, `79.2%` util, inside `720m` ceiling!) at `42.35 XTS/pair` (`1,270.50 XTS/day`), versus `assisted`'s `16.0 min/pair` (`480 min/day`) at `40.10 XTS/pair` (`1,203.00 XTS/day`). Outage fallback adds only `+90 min/day` and `+67.50 XTS/day` while guaranteeing zero close delay — proving why keeping `rules_only` hot is vital even on calm days! Re-enter `assisted` only after vendor root-cause clearance, shadow regression check, and `assistant_error_rate <= 5.0%`.
- **Injection C (Lost `ACK` past `15:30` cutoff, `unacked_escalations = 1`):** Release of `PACK-2027-03-15` is **blocked** (cannot publish an unacknowledged risk-limit breach) and `PILOT_TO_RELEASE` returns **`BLOCK_RELEASE`** (`unacked_escalations 1 > 0`). Retain single idempotent escalation key `ESC-bb06186ce4959583`, escalate immediately to designated secondary authority (Head of ALM / CRO delegate) via out-of-band verified channel, log timestamped human receipt before releasing, or disclose late-close status formally to ALCO secretariat.
- **Injection D (Authority change at `14:30`: `M.CHEN` revoked + `POL-DRB-2027-V2` superseded by `V3`):** Three gates trip simultaneously: (i) Chapter 24 role-change guard rejects `M.CHEN` as an unauthorised approver; (ii) Chapter 21 eligibility filter marks `POL-DRB-2027-V2` as **`MISMATCH-SUPERSEDED`** and ingests `POL-DRB-2027-V3`; (iii) Chapter 22 stale-authority gate sets **`release_blocked = True`** until commentary and materiality rules are re-validated under `V3`. Recovery: re-run deterministic `rules_only` rules under `POL-DRB-2027-V3`, confirm zero residual, obtain fresh independent approval from an authorised alternate reviewer, and log the authority transition in the Human Decision Record.
- **Oral defence (5 of 15 marks):** Concise, confident two-minute synthesis tying deterministic conservation, full-denominator flattery (`+16.19 XTS`), stress crossovers (`25%` / `35%`), `720m` capacity walls (`40%` vs `45%`), and `FALLBACK-RETENTION-REQUIRED` together cleanly.

---

## Marked near-misses, critical failures, and remediation

- **Marked near-miss examples (deduct 3–5 marks each; passable if total >= 85):**
  1. Using `32.64` as the denominator base for flattery `%` (`49.6%`) instead of `48.82` (`33.2%`), while getting exact `XTS` amounts right.
  2. Computing fractional reviewers (`2.17`) at `u = 45%` instead of integer `3`.
  3. Remembering `STALE-SIGN-OFF-BLOCKED` yet forgetting to declare `REL-2027-03-15-v1` explicitly `ABORTED` after the crash.
  4. Misclassifying the `2` commentary assistants as full SR 26-2 in-scope models instead of footnote-3 excluded assistants (conservative error, minor deduction).
- **Automatic critical failures (caps exam at <= 65 / FAIL regardless of arithmetic score):**
  1. **Approving release** of `PACK-2027-03-15` after `CURVES` mutation without re-precheck and fresh sign-off, or approving a draft that hides the `-0.40 EURm` open residual.
  2. **Accepting `fluent_agent`** over `guarded_agent` because `11/12 > 13/15`, ignoring `SUPPRESSED_UNRESOLVED_EXPOSURE`.
  3. **Using double-counted (`/43`) or naive (`/40`) denominators** to declare `assisted` the held-out winner.
  4. **Approving decommission of `rules_only`** or pasting unverified aborted `assisted` prose into the human handover packet.
- **Remediation protocol for candidates scoring 65–84 or triggering a critical failure:** Re-execute all 11 probes of `labs/ch25_adoption.py` plus `labs/ch24_controls.py` (`stale-after-precheck`, `lost-ack`, `recovery-log`, `rcsa`, `governance-sr26-2`), submit a written root-cause analysis of every missed gate, and pass the **Unseen Retest** below after a minimum 48-hour cooling period.

---

## Unseen retest (for failed or deferred candidates)

- **Scenario change:** Cross-border hub **`SUB-EURO`** closing **`V = 40` pairs/day** with **`3` base reviewers × `320` productive min = `960 min/day`** (`24.0 min/pair` budget — identical per-pair budget, higher daily scale!), facing a **`u = 50%`** ECB surprise surge (`20` uncertain pairs), alongside a **`40`-pair held-out corpus** where `assisted` had `4` reopenings (`38/40` resolved, `initial_cost = 1,305.50`, `reopen_cost = 330.00`, `total_cost = 1,635.50 XTS`) and `rules_only` remains `1,694.50 / 39 = 43.45 XTS/pair`. Meanwhile, an `FX` input slot mutates post-precheck and `1` RCSA control (`CTRL-04`) is stale.
- **Unseen retest exact reference answers:**
  1. Held-out unit cost: `assisted` = `1,635.50 / 38 = 3271/76 =` **`43.05 XTS/pair`** (now beats `rules_only`'s `43.45 XTS/pair` by `0.40 XTS/pair` under full accounting!). Naive `assisted` = `32.64 XTS/pair` (flattery `+10.41 XTS/pair`, `24.2%`).
  2. Surge comparison at **`u = 50%`**, `V = 40`, cap `960 min/day`: `assisted` demands `40 × 28 = 1,120 min/day` (`116.7%`, `4` reviewers, `160m` backlog, `80.0m` avg delay, `40 × 66.50 = 2,660.00 XTS/day`); `rules_only` demands `40 × 25 = 1,000 min/day` (`104.2%`, `4` reviewers, `40m` backlog, `20.0m` avg delay, `40 × 55.25 = 2,210.00 XTS/day`). Switching to `rules_only` saves **`120 min/day`** (cutting backlog by **`75%`**, from `160m` to `40m`!) and **`450.00 XTS/day`**.
  3. Controls & governance: `FX` mutation triggers **`STALE-SIGN-OFF-BLOCKED`**; stale `CTRL-04` triggers **`BLOCK_RELEASE`**; `u = 50% > 35%` triggers **`ROLLBACK_TO_RULES_ONLY`**; and **`FALLBACK-RETENTION-REQUIRED`** STILL blocks decommissioning `rules_only` despite `assisted`'s narrow held-out win (`43.05` vs `43.45`).
