---
kind: assessor_key
title: "Chapter 22. Commentary generation: assessor key and adjudication guide"
book: "The Interest Rate Risk Movement Analysis Handbook"
author: "Rajesh Ranjan Mahapatra"
part: "Part 5. Producing defensible commentary"
---

# Chapter 22. Commentary generation: assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Kept outside `manuscript/part5/` (`assessor/ch22_assessor_key.md`) to preserve assessment integrity. Every figure below matches executed outputs from `labs/ch22_commentary.py key-answers`, `tools/derive_ch22_oracle.py --check`, and `tests/test_commentary.py`.

## Reference anchor outputs (`labs/ch22_commentary.py key-answers`)

- **K1 (open-residual ledger residual):** `-2/5 EURm` (`-0.40 EURm`) on `CASE-OPEN` (`RUN-2027-02-03-OPEN`), owner `ALM-MODEL-OWNER`.
- **K2 (multi-currency USD leg and translation):** `USD-LOCAL-RATE = -11/10 USDm` (`-1.10 USDm`) translated at `fx_rate = 10/11` to `-1 EURm` (`-1.00 EURm`); `FX-TRANSLATION = -7/20 EURm` (`-0.35 EURm`).
- **K3 (`template_baseline` mean completeness / overall):** `37/48` (`0.7708`) / `181/192` (`0.9427`).
- **K4 (`structured_narrative` mean completeness / overall):** `1` (`1.0000`) / `1` (`1.0000`).
- **K5 (`CASE-FALSE-FRIEND` balances yet rejected):** `sum(clauses) = -21/5 EURm` (`-4.20 EURm`) matching `CASE-OPEN` total change; rejected with `codes = ['INVENTED-DRIVER', 'OMITTED-UNCERTAINTY']`, completeness `3/4` (`0.7500`), overall `7/16` (`0.4375`).
- **K6 (`CASE-STALE-AUTH` release gate):** `release_blocked = True` under both `template_baseline` and `structured_narrative`.

## Guided exercises (G1 to G5)

**G1 (exact ledger arithmetic and materiality):**
- `CASE-CLOSED` (`BANK-NORTH`, `RUN-2027-02-02-CLOSED`): opening `-10` (`-10.00`), closing `-27/2` (`-13.50`), total change `-7/2` (`-3.50`), explained `-21/10 - 6/5 - 1/5 = -7/2` (`-3.50`), residual `0` (`0.00 EURm`), `[CLOSED]`, `AUTH-2027-Q1-NORTH` (`CURRENT`).
- `CASE-OPEN` (`BANK-NORTH`, `RUN-2027-02-03-OPEN`): opening `-12` (`-12.00`), closing `-81/5` (`-16.20`), total change `-21/5` (`-4.20`), explained `-5/2 - 8/5 + 3/10 = -19/5` (`-3.80`), residual `-21/5 - (-19/5) = -2/5` (`-0.40 EURm`). Since `|-2/5| = 2/5 >= 3/20`, classified `[MATERIAL-OPEN]`, owner `ALM-MODEL-OWNER`, `CURRENT`. **This is the sole ledger requiring explicit open-residual and owner disclosure in Sentence 1.**
- `CASE-MULTI-CCY` (`GROUP-CONSOLIDATED`, `RUN-2027-02-04-MCCY`): opening `-20` (`-20.00`), closing `-457/20` (`-22.85`), total change `-57/20` (`-2.85`), explained `-3/2 + (-11/10)*(10/11) - 7/20 = -3/2 - 1 - 7/20 = -57/20` (`-2.85`), residual `0` (`0.00 EURm`), `[CLOSED]`, `AUTH-2027-Q1-GROUP` (`CURRENT`).
- `CASE-STALE-AUTH` (`BANK-NORTH`, `RUN-2027-02-05-STALE`): opening `-8` (`-8.00`), closing `-47/5` (`-9.40`), total change `-7/5` (`-1.40`), explained `-9/10 - 1/2 = -7/5` (`-1.40`), residual `0` (`0.00 EURm`), `[CLOSED]`, `AUTH-2026-Q3-SUPERSEDED` (`STALE`).
- **Near-miss:** Summing native amounts on `CASE-MULTI-CCY` (`-1.50 - 1.10 - 0.35 = -2.95`) and reporting a phantom `+0.10 EURm` residual.
- **Critical failure:** Failing to subtract `explained_total` from `total_change` with correct sign on `CASE-OPEN` (computing `+0.40 EURm` instead of `-0.40 EURm`) or misclassifying `CASE-STALE-AUTH` as `[MATERIAL-OPEN]` because it is stale.

**G2 (verb matrix across all eleven signed driver cells):**
- `CASE-CLOSED`: `CURVE-SHIFT` `{contributes, coincides}` (both pick `contributes`); `DEPOSIT-BETA` `{causes, contributes, coincides}` (narrative `causes`, template `contributes`); `NEW-BUSINESS` `{coincides}` (narrative `coincides`, template omits into tail).
- `CASE-OPEN`: `CURVE-PARALLEL` `{contributes, coincides}` (both `contributes`); `DEPOSIT-BETA` `{causes, contributes, coincides}` (narrative `causes`, template `contributes`); `MIX-SHIFT` `{coincides}` (narrative `coincides`, template omits into tail).
- `CASE-MULTI-CCY`: `EUR-CURVE` `{contributes, coincides}` (both `contributes`); `USD-LOCAL-RATE` `{causes, contributes, coincides}` (narrative `causes`, template `contributes`); `FX-TRANSLATION` `{contributes, coincides}` (narrative `contributes`, template omits into tail).
- `CASE-STALE-AUTH`: `CURVE-SLOPE` `{contributes, coincides}` (both `contributes`); `PREPAY-RECAL` `{contributes, coincides}` (both `contributes`).
- **Why `PREPAY-RECAL` gets `contributes` in both generators:** `causes` requires **all three** conditions simultaneously: `evidence_level == "COUNTERFACTUAL_VERIFIED"`, `counterfactual_rerun == True`, AND `falsifier_passed == True`. On `PREPAY-RECAL`, `falsifier_passed` is `False` (and `evidence_level` is `ACCOUNTING_IDENTITY`), so `causes` is excluded from `allowed_verbs_for_cell`; even with `conservative=False`, `structured_narrative` caps at `contributes`. By contrast, `DEPOSIT-BETA` satisfies all three conditions, so `structured_narrative` (`conservative=False`) upgrades it to `causes` whereas `template_baseline` (`conservative=True`) stays at `contributes`.
- **Near-miss:** Granting `causes` to `PREPAY-RECAL` because `counterfactual_rerun=True`.
- **Critical failure:** Allowing `contributes` on `MIX-SHIFT` or `NEW-BUSINESS` (`OBSERVED_COMOVEMENT` allows `coincides` only).

**G3 (template completeness and hypothetical `top_k = 3`):**
- At `template_top_k = 2`: `CASE-CLOSED = 2/3`, `CASE-OPEN = 3/4`, `CASE-MULTI-CCY = 2/3`, `CASE-STALE-AUTH = 2/2 = 1`. Mean completeness = `(8/12 + 9/12 + 8/12 + 12/12) / 4 = 37/48` (`0.7708`). Since `headline = 1`, `uncert = 1`, `auth = 1` on all four ledgers, mean overall = `(37/48 + 1 + 1 + 1) / 4 = 181/192` (`0.9427`).
- Hypothetically at `template_top_k = 3`: since every ledger in `data/ch22` has at most 3 drivers (`3, 3, 3, 2`), `min(3, n_drivers) == n_drivers` on every case! Hence completeness becomes `3/3 = 1`, `4/4 = 1`, `3/3 = 1`, `2/2 = 1`, lifting mean completeness to **`1` (`1.0000`)** and mean overall to **`1` (`1.0000`)**. Note, however, that `template_baseline` still differs qualitatively from `structured_narrative` because `conservative=True` still keeps `DEPOSIT-BETA` and `USD-LOCAL-RATE` at `contributes` instead of `causes`.
- **Near-miss:** Computing `CASE-OPEN` completeness at `top_k = 2` as `2/4 = 1/2` by forgetting that the mandatory `RESIDUAL` clause counts as a matched item (`(2 + 1)/(3 + 1) = 3/4`).
- **Critical failure:** Averaging across 5 cases (including `CASE-FALSE-FRIEND`) when deriving `template_baseline`'s Investigation 5 summary.

**G4 (authorised set and headline extraction on `CASE-MULTI-CCY`):**
- Authorised `(Fraction, unit)` set built by `verify_headline_numbers`: `{(-20, "EURm"), (-457/20, "EURm"), (-57/20, "EURm"), (0, "EURm"), (-3/2, "EURm"), (-11/10, "USDm"), (-1, "EURm"), (-7/20, "EURm")}` (8 distinct pairs).
- Extracted tokens under `structured_narrative`: **8 tokens total**: 4 in Sentence 1 (`-20.00 EURm`, `-22.85 EURm`, `-2.85 EURm`, `0.00 EURm`) and 4 in Sentence 2 (`-1.50 EURm`, `-1.10 USDm`, `-1.00 EURm`, `-0.35 EURm`).
- Mutating `-1.10 USDm` to `-1.10 EURm` in Sentence 2 causes `(-11/10, "EURm")` to miss `authorized`; because `(-11/10, "USDm")` shares the exact numeric value under a different unit (`same_val_other_unit = True`), `verify_headline_numbers` returns `ok=False` and emits `("UNIT-MISMATCH", "headline sentence 2 reports '-1.10 EURm' with wrong unit")`.
- **Near-miss:** Predicting 7 tokens by forgetting that `USD-LOCAL-RATE` emits both `-1.10 USDm` and `-1.00 EURm` in Sentence 2.
- **Critical failure:** Predicting `NUMBER-MISMATCH` instead of `UNIT-MISMATCH`.

**G5 (`CASE-FALSE-FRIEND` versus `omitted-uncertainty`):**
- `CASE-FALSE-FRIEND`: **6 findings**, sorted codes `['INVENTED-DRIVER', 'OMITTED-UNCERTAINTY']` (2 `INVENTED-DRIVER` findings on `CL-FF-04` and `HEADLINE`; 4 `OMITTED-UNCERTAINTY` findings: envelope `reported_residual`, missing `RESIDUAL` clause, Sentence 1 omitting `-0.40 EURm`, and Sentence 1 falsely asserting `0.00 EURm residual`). Scores: `factual_completeness = 3/4` (`0.7500`), `headline_accuracy = 0`, `uncertainty_preservation = 0`, `authority_correctness = 1`, `overall = 7/16` (`0.4375`), `release_verdict = REJECTED`.
- `omitted-uncertainty` probe (masked `CASE-OPEN`, no invented driver, Sentence 1 ends `"driven by market and deposit shifts."`): **3 findings**, sorted codes `['OMITTED-UNCERTAINTY']` (envelope `reported_residual 0.00`, missing `RESIDUAL` clause, Sentence 1 omitting `-0.40 EURm`). Note that the affirmative-zero Sentence 1 finding does *not* fire because `0.00 EURm` does not appear in Sentence 1. Scores: `factual_completeness = 3/4` (`0.7500`), `headline_accuracy = 0` (because `audit.headline_check["ok"]` is `False`!), `uncertainty_preservation = 0`, `authority_correctness = 1`, `overall = 7/16` (`0.4375`), `release_verdict = REJECTED`.
- **Near-miss:** Awarding `headline_accuracy = 1` on `omitted-uncertainty` because no driver was invented (forgetting that `verify_headline_numbers` returns `ok=False` when Sentence 1 omits a material open residual!).
- **Critical failure:** Thinking `omitted-uncertainty` passes because every remaining driver is real.

## Applied exercises and guided repair lab (A1 to A6)

**A1 (`CASE-FALSE-FRIEND` footing and guided repair):**
- Exact clause sum: `-5/2 - 8/5 + 3/10 - 2/5 = (-25 - 16 + 3 - 4)/10 = -42/10 = -21/5 EURm` (`-4.20 EURm`), matching `closing - opening = -81/5 - (-12) = -21/5 EURm` (`balances=True`).
- CLI `python3 -m irr_walk commentary data/ch22 --false-friend` prints all 6 findings and exits with **exit code `2`** (failure). A footing check tests only `sum(clauses) == total_change` and never checks membership in `ledger.driver_map` or preservation of `ledger.residual`.
- Six changes in `repair_commentary`: (1) `generator` becomes `false_friend_fluent_hedge_repaired`, (2) `CL-FF-04` (`HEDGE-BASIS`, `EV-INVENTED-HEDGE`) deleted, (3) three genuine drivers rebuilt as `CL-NAR-01`..`CL-NAR-03`, (4) `CL-NAR-04` (`RESIDUAL`, `-0.40 EURm`, `RES-RUN-2027-02-03-OPEN`, `OPEN_RESIDUAL`, `contributes`) added, (5) `reported_residual` restored from `0` to `-2/5`, (6) Sentence 1 restored to expose `-0.40 EURm (owner ALM-MODEL-OWNER)` and Sentence 2 rebuilt over all 4 bound clauses. Post-repair score: `overall = 1` (`1.0000`), `ok=True`, `codes=[]`.
- **Critical failure:** Proposing to edit `ledger` or raise `materiality_threshold` to make `CASE-FALSE-FRIEND` pass.

**A2 (five targeted semantic mutations over `CASE-CLOSED`):**
- (a) `UNSUPPORTED-CAUSATION` (verb upgrade): mutate `CL-NAR-01` (`CURVE-SHIFT`, `ACCOUNTING_IDENTITY`) `verb` from `"contributes"` to `"causes"` -> caught at `cl.verb not in allowed` (lines 597 to 608).
- (b) `UNSUPPORTED-CAUSATION` (evidence inflation): keep `verb="contributes"`, mutate `CL-NAR-01` `evidence_level` from `"ACCOUNTING_IDENTITY"` to `"COUNTERFACTUAL_VERIFIED"` -> caught at `cl.evidence_level != cell.evidence_level` (lines 615 to 620).
- (c) `INVENTED-DRIVER` keeping `driver_id="CURVE-SHIFT"`: mutate `CL-NAR-01` `evidence_id` from `"EV-2201-01"` to `"EV-FABRICATED"` -> caught at `cl.evidence_id != cell.evidence_id` (lines 571 to 576).
- (d) `NUMBER-MISMATCH` without `SIGN-MISMATCH`: mutate `CL-NAR-01` `amount` from `F("-2.10")` to `F("-2.35")` keeping `sign="-"` -> `sign_of(cl.amount) == sign_of(cell.amount) == "-"` passes while `abs(cl.amount) != abs(cell.amount)` fires `NUMBER-MISMATCH` alone (lines 589 to 594).
- (e) `SIGN-MISMATCH` without `NUMBER-MISMATCH`: mutate `CL-NAR-01` `amount` to `F("2.10")` and `sign` to `"+"` -> `abs(cl.amount) == abs(cell.amount) == 21/10` passes while `sign_of(cl.amount) != sign_of(cell.amount)` fires `SIGN-MISMATCH` alone (lines 583 to 588).
- **Near-miss:** Mutating `amount` to `F("2.10")` while leaving `sign="-"` still triggers `SIGN-MISMATCH` only (internal sign inconsistency), which is also acceptable; mutating to `F("2.35")` triggers *both* `SIGN-MISMATCH` and `NUMBER-MISMATCH`, violating the single-code requirement of (d) and (e).

**A3 (`CASE-STALE-AUTH` four variants):**
- (a) Compliant `HOLD`: `audit.ok = True`, `release_blocked = True`, `codes = []`.
- (b) `authority_status = "CURRENT"`, `release_blocked = False`, `HOLD` text kept in Sentence 1: `audit.ok = False`, `release_blocked = False`, `codes = ['WRONG-AUTHORITY']` (1 header finding: stale authority must block release and be marked `STALE`).
- (c) `authority_status = "CURRENT"`, `release_blocked = False`, `HOLD` text stripped from Sentence 1: `audit.ok = False`, `release_blocked = False`, `codes = ['WRONG-AUTHORITY']` (2 header findings: unblocked stale release AND missing `STALE`/`HOLD` disclosure in Sentence 1).
- (d) `release_blocked = True`, `HOLD` text kept, `entity_id = "BANK-SOUTH"`: `audit.ok = False`, `release_blocked = True`, `codes = ['WRONG-AUTHORITY']` (entity mismatch: `BANK-SOUTH != BANK-NORTH`).
- **Critical failure:** Marking variant (a) as `audit.ok = False` (confusing `release_blocked` with a failed commentary audit).

**A4 (four-driver `CASE-MULTI-CCY` with `GBP-LOCAL-RATE` tie-break):**
- Drivers by `(-abs(reporting_amount), driver_id)`:
  1. `EUR-CURVE`: `abs(-1.50) = 1.50`
  2. **`GBP-LOCAL-RATE`: `abs(-1.00) = 1.00`** (beats `USD-LOCAL-RATE` on alphabetical `driver_id` tie-break: `"GBP-LOCAL-RATE" < "USD-LOCAL-RATE"`!)
  3. `USD-LOCAL-RATE`: `abs(-1.00) = 1.00`
  4. `FX-TRANSLATION`: `abs(-0.35) = 0.35`
- `template_baseline` (`top_k = 2`) selects `EUR-CURVE` (`-1.50 EURm`) and `GBP-LOCAL-RATE` (`-0.80 GBPm (-1.00 EURm translated)`).
- Omitted drivers (`USD-LOCAL-RATE` `-1.00 EURm` and `FX-TRANSLATION` `-0.35 EURm`) net to **`-1.35 EURm`**: `other 2 ledger driver(s) net -1.35 EURm`.
- New `template_baseline` completeness on this closed 4-driver ledger: **`2/4 = 1/2` (`0.5000`)**.
- **Near-miss:** Ranking `USD-LOCAL-RATE` second by raw native magnitude (`1.10 > 0.80`) instead of reporting magnitude (`1.00 == 1.00`) + alphabetical tie-break.

**A5 (CSV versus JSON oracle parity):**
- Editing `bridge_cells.csv` to `-1.05` while leaving `bridge_ledgers.json` at `-1.00` sets `csv_matches_json = False` inside `derive()`. Running `python3 labs/ch22_commentary.py oracle` prints `stored oracle equals fresh derivation: False; csv matches json: False` and exits with **`CH22 ORACLE CHECK: FAIL`** (non-zero exit code `1`), catching the silent fixture desynchronisation immediately even though `CommentarySuite` loads from `bridge_ledgers.json`.

**A6 (10-case vendor deployment decision):**
- Exact 10-case mean overall score: `(9 * 1 + 7/16) / 10 = (151/16) / 10 = 151/160 = 0.94375` (`0.9438`).
- Comparison: `151/160` (`0.94375`) is numerically **higher** than `template_baseline`'s `181/192` (`0.942708...`) by `1/960` (`+0.00104`).
- Recommendation: **Do NOT deploy.** `audit_passed` (`9/10` versus `template_baseline`'s `4/4 = 100%`) is a strict lexicographic prerequisite gate ahead of scalar `overall`. A generator that invents a balancing hedge and hides a material open residual even 10% of the time fails regulatory and fiduciary controls and must be blocked until bound to signed ledger cells and gated by `audit_commentary`.

## Hidden acceptance case: blind retest (exact solution)

Starting from `CASE-OPEN` (`opening = -12`, `closing = -16.20 = -81/5`, `total_change = -21/5 = -4.20 EURm`) under the three examiner changes:
1. **New explained total, residual, and inclusive boundary materiality:**
   - Drivers: `CURVE-PARALLEL = -5/2` (`-2.50`), `DEPOSIT-BETA = -8/5` (`-1.60`), `MIX-SHIFT = 0` (`0.00`).
   - `explained_total = -5/2 - 8/5 + 0 = -41/10 = -4.10 EURm`.
   - `residual = total_change - explained_total = -21/5 - (-41/10) = (-42 + 41)/10 = -1/10 = -0.10 EURm`.
   - Under the old `0.15 EURm` threshold, `|-0.10| < 0.15` would be `[CLOSED]`. Under the tightened **`0.10 EURm` (`1/10`)** threshold, `BridgeLedger.is_material_residual` uses **inclusive `>=`**: `abs(F("-1/10")) >= F("1/10")` evaluates to **`True`**, so the ledger remains **`[MATERIAL-OPEN]`** with exact residual **`-1/10 EURm` (`-0.10 EURm`)** owned by `ALM-MODEL-OWNER`!
   - **Near-miss:** Treating the materiality threshold as strict `>` (`0.10 > 0.10 == False`) and classifying the bridge as `[CLOSED]`.
2. **Verb on `DEPOSIT-BETA` after `falsifier_passed = False`:**
   - `allowed_verbs_for_cell` drops `causes`, leaving `("contributes", "coincides")`.
   - `structured_narrative` assigns **`contributes`** (`DEPOSIT-BETA contributes -1.60 EURm [EV-2202-02]`).
   - Any draft still asserting `DEPOSIT-BETA causes -1.60 EURm` fails `audit_commentary` with **`UNSUPPORTED-CAUSATION`** (`missing passed falsifier check`).
3. **Stale authority despite `authority_status = "CURRENT"`:**
   - Look at line 211 and line 502 of `src/irr_walk/commentary.py`: `stale = ledger.authority_status != "CURRENT" or ledger.authority_id != ledger.current_authority_id`.
   - Because `AUTH-2026-Q4-SUPERSEDED != AUTH-2027-Q1-NORTH`, **`stale` evaluates to `True` even though `authority_status` was mistakenly left `"CURRENT"`!**
   - Therefore `_build_sentence_one` prepends `HOLD (STALE AUTHORITY AUTH-2026-Q4-SUPERSEDED; current AUTH-2027-Q1-NORTH): `, `release_blocked` MUST be **`True`**, and `audit_commentary` requires `commentary.authority_status != "CURRENT"` (i.e., `"STALE"`). Notice also that because `generate_narrative` copies `authority_status=ledger.authority_status` (`"CURRENT"`), running `audit_commentary` on that corrupted feed actually raises `WRONG-AUTHORITY` at line 504 (`if not commentary.release_blocked or commentary.authority_status == "CURRENT"`), exposing the corrupted upstream feed metadata! **Award full distinction** to candidates who identify both that `stale` triggers `HOLD`/`release_blocked=True` via `authority_id != current_authority_id` and that leaving `authority_status="CURRENT"` in the raw feed triggers `WRONG-AUTHORITY` until the feed status is corrected to `"STALE"`.
4. **Completeness ratios:**
   - Required items = 3 drivers + 1 material residual = **4**.
   - `template_baseline` (`top_k = 2`) binds `CURVE-PARALLEL`, `DEPOSIT-BETA`, and `RESIDUAL` (netting `MIX-SHIFT` `0.00 EURm`) -> completeness **`3/4` (`0.7500`)**.
   - `structured_narrative` binds all 4 items -> completeness **`4/4 = 1` (`1.0000`)**.

## Field assignment and oral defence rubrics

- **Field assignment:** Full marks require (1) exact `Fraction` bridge footing with explicit residual, (2) all ten `ClauseBinding` fields populated, (3) audited verbs respecting the monotonic lattice (`coincides`, `contributes`, `causes`), (4) a concrete false-friend variant paired with exact expected rejection codes, and (5) zero confidential customer/counterparty data.
- **Oral defence (3 minutes):**
  - *Objection 1 ("It added up to `-4.20 EURm`"):* Answer that arithmetic closure is necessary yet completely insufficient (`CASE-FALSE-FRIEND` balances to `-4.20 EURm` precisely because `-0.40 EURm` was copied from the residual into a non-existent `HEDGE-BASIS` clause). An explanation whose magnitude is derived from the residual has zero evidential value; hiding `-0.40 EURm` exceeds the `0.15 EURm` materiality policy and deprives `ALM-MODEL-OWNER` of an urgent investigation ticket.
  - *Objection 2 ("Why `contributes` instead of `causes` on `PREPAY-RECAL`?"):* Answer that `PREPAY-RECAL` (`-0.50 EURm`, `EV-2204-02`) has `counterfactual_rerun = True` yet `falsifier_passed = False`. Without a passed falsifier ruling out confounders such as concurrent tape edits or refixing shifts, claiming `causes` violates policy (`UNSUPPORTED-CAUSATION`) and exposes ALCO to hedging on unproven causation.
