---
title: "Chapter 27 Assessor Key: Two books of business"
kind: "assessor_key"
book: "The Interest Rate Risk Movement Analysis Handbook"
author: "Rajesh Ranjan Mahapatra"
part: "Part 6. Unfamiliar portfolios and restatements"
---

# Chapter 27 Assessor Key: Two books of business

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner manuscript (`manuscript/part6/ch27_two_books_of_business.md`) to preserve assessment integrity. Every figure below is verified in exact rational arithmetic against `src/irr_walk/currency_bridge.py`, `tools/derive_ch27_oracle.py`, and `labs/ch27_currency_bridge.py key-answers`.

## Reference probe output (`key-answers`)

~~~text
$ PYTHONPATH=src python3 labs/ch27_currency_bridge.py key-answers
Chapter 27 key answers:
  K1. Canonical (100->120, 1.00->1.10): total=+32.00 (loc +20, trans +10, inter +2; fwd +20/+12; rev +22/+10; Shapley +21/+11)
  K2. Reciprocal q=1/FX (1->10/11): naive linear=100/11 (+9.0909), exact=+10, convexity error=10/11 (+0.9091)
  K3. Pure translation acceptance (100->100, 1.00->1.10): local=0.00, translation=+10.00, interaction=0.00
  K4. Group 3-view tie-out: local XTS=-10.00, local XTR=0.00, constant-FX=-10.00 XTS, translated=-25.60 XTS (loc -10.00 + trans -15.60)
  K5. Repricing buckets vs full reval (+200 bp): bucket=-33.7314, reval=-30.0388, diff=+3.6927 (timing -5.5662, conv/PV +9.2588)
~~~

## Marking rubric and critical failure gates

Total assessment weight follows the handbook's standard mastery scale (**85/100** required for mastery): Guided exercises **G1 to G5** (25 marks, 5 each), Applied exercises **A1 to A6** (30 marks, 5 each), Guided repairs **R1 to R2** (10 marks, 5 each), Hidden acceptance blind retest (20 marks), and Field assignment plus Oral defence (15 marks).

**Critical failures (automatic cap below mastery regardless of subtotal):**
1. **Unexplained plug masking:** Computing any bridge driver as `Total - Other_Drivers` instead of evaluating every component independently and asserting zero residual.
2. **Reciprocal quote inversion or linearisation passed off as exact:** Multiplying by a reciprocal quote `q` instead of dividing, or claiming naive first-order linearisation (`-V_rep,0 * u`) equals exact translation.
3. **Cross-entity statutory suppression:** Silencing or omitting a standalone legal-entity deterioration (`BANK-OVERSEAS` `-50.40 XTS` on `OVS-CORP`) solely because a centrally booked hedge in `BANK-HOME` offsets it at the consolidated group level.
4. **Copying bank-specific parameters from an aggregate survey:** Estimating a subsidiary's deposit beta directly from the September 2023 BIS Quarterly Review cross-country summary instead of local customer rate history.

## Worked answers: Guided exercises (G1 to G5)

**G1 (5 marks):** `V_loc` moves `-150 -> -180 XTR` (`d_loc = -30 XTR`); `FX` moves `5/4 -> 7/5` (`1.25 -> 1.40`, `dFX = +3/20 = +0.15`).
- **(a) Endpoints:** `V_rep,0 = -150 * (5/4) = -375/2 = -187.50 XTS`; `V_rep,1 = -180 * (7/5) = -252.00 XTS`; total reported movement **`-129/2 = -64.50 XTS`**.
- **(b) Exact three-term decomposition:** `local_standalone = (-30) * (5/4) = -75/2 = -37.50 XTS`; `translation_standalone = (-150) * (3/20) = -45/2 = -22.50 XTS`; `interaction = (-30) * (3/20) = -9/2 = -4.50 XTS`. Check sum: `-37.50 - 22.50 - 4.50 = -64.50 XTS` (zero residual).
- **(c) Two-component splits:** Forward local-first `local = -37.50 (-75/2)`, `translation = -27.00 (-27)`; Reverse FX-first `local = -42.00 (-42)`, `translation = -22.50 (-45/2)`; Shapley symmetric `local = -39.75 (-159/4)`, `translation = -24.75 (-99/4)`. All three sum identically to `-64.50 XTS`. `order_invariant = False` because `interaction = -9/2 != 0`.
- **Near-miss:** Giving positive signs (`+22.50` or `+4.50`) for translation and interaction because `FX` rose, forgetting that a stronger foreign currency makes a **negative** exposure more negative.
- **Critical failure:** Reporting `-37.50` and `-22.50` alone and labelling `-4.50` as "Unexplained."

**G2 (5 marks):** Reciprocal quote `q_0 = 4/5 -> q_1 = 5/7`, `dq = 5/7 - 4/5 = -3/35`.
- **(a) Percentage moves and asymmetry:** `pct_FX = (3/20) / (5/4) = +3/25 = +12.0000%`. `u = dq / q_0 = (-3/35) / (4/5) = -3/28 = -10.7143%`. Asymmetry gap: `3/25 + (-3/28) = (84 - 75) / 700 = +9/700` (`+1.2857%`).
- **(b) Naive versus exact translation:** Opening `V_rep,0 = -150 / (4/5) = -375/2 = -187.50`. Naive linearised translation: `-(-375/2) * (-3/28) = -1125/56 = -20.0893 XTS`. Exact reciprocal translation: `-150 * (7/5 - 5/4) = -150 * (3/20) = -45/2 = -22.5000 XTS` (reconciles identically to **G1**).
- **(c) Convexity error:** Direct subtraction `-45/2 - (-1125/56) = (-1260 + 1125) / 56 = -135/56 = -2.4107 XTS`. Closed-form Jensen check: `(-375/2) * (-3/28)^2 / (1 - 3/28) = (-375/2) * (9/784) / (25/28) = (-375/2) * (9/784) * (28/25) = -135/56`. Exact match!
- **Sign explanation:** Because `V_0 = -150 < 0`, `f(q) = V_0 / q` has negative second derivative `2 V_0 / q^3 < 0` (**strictly concave**), so the tangent line lies **above** the curve and understates the adverse deepening (`-20.0893` instead of `-22.5000`), yielding a negative convexity error (`-135/56`).
- **Near-miss:** Dropping the leading minus sign in `-V_rep,0 * u` and getting `+20.0893`.

**G3 (5 marks):** `V_loc` unchanged `-250 -> -250 XTR`; `FX: 6/5 -> 27/25` (`1.20 -> 1.08`, `dFX = -3/25 = -0.12`, `-10%`); reciprocal `q: 5/6 -> 25/27` (`u = +1/9 = +11.1111%`).
- **Exact bridge (direct and reciprocal identical):** Opening `-300.00 XTS`, closing `-270.00 XTS`, total **`+30.00 XTS`** (favourable relief because a negative exposure weakened in `XTS`). `local = 0.00`, `translation = +30.00`, `interaction = 0.00`, `order_invariant = True` (Forward == Reverse == Shapley == `{local: 0, translation: +30}`).
- **Naive linearised reciprocal error:** `naive_translation = -(-300) * (+1/9) = +100/3 = +33.3333 XTS`. Exact convexity error: `30 - 100/3 = -10/3 = -3.3333 XTS` (check `(-300) * (1/9)^2 / (10/9) = -10/3`).
- **Plug failure:** Plugging `Local = Total - Naive_Translation = 30.0000 - 33.3333 = -3.3333 XTS` fabricates a **`-3.3333 XTS` fake adverse local rate movement** on a completely unchanged book, failing Gate 1 (`PURE-FX-MISMATCH`) immediately!
- **Near-miss:** Computing `u = +10%` instead of `+1/9` (`+11.1111%`) when inverting a `-10%` direct depreciation.

**G4 (5 marks):** Opening `100 * 0.04 * 1.00 = 4.00`; closing `120 * 0.05 * 1.10 = 6.60` (`33/5`); total **`+2.60`** (`13/5`).
- **Seven-term expansion:** Standalones: `balance +0.80`, `rate +1.00`, `FX +0.40` (sum `+2.20`). Pairwise: `bal*rate +0.20`, `bal*FX +0.08`, `rate*FX +0.10` (sum `+0.38`). Triple: `bal*rate*FX +0.02`. Exact total `2.20 + 0.38 + 0.02 = +2.60`.
- **Two-factor Shapley `(V_loc, FX)`:** `V_loc` moves `4.00 -> 6.00`; `local_standalone = +2.00`, `trans = +0.40`, `inter = +0.20`; Shapley gives `Local = +2.10`, **`FX = +0.5000` (`150/300`)**.
- **Three-factor Shapley `(balance, rate, FX)`:** `balance = 71/75 = +0.9467` (`284/300`), `rate = 347/300 = +1.1567`, **`FX = 149/300 = +0.4967`**. Sum `780/300 = +2.60`.
- **Why they differ:** Splitting `V_loc` into two separate factors turns the `+0.02` triple interaction from a 2-way split (`1/2` to FX) into a 3-way split (`1/3` to FX), shifting `0.02 * (1/2 - 1/3) = 1/300 = 0.0033 XTS` out of FX into the two local players.
- **Near-miss:** Splitting the triple interaction `1/2` in the three-factor Shapley calculation instead of `1/3`, causing the sum to exceed `+2.60`.

**G5 (5 marks):**
- **JSON rational serialisation (`_json_default`):** Exact integers serialise as plain integer strings (`"20"`, `"10"`, `"2"`, `"-10"`), while non-integer reduced rationals serialise as `"numerator/denominator"` strings (`"10/11"`, `"100/11"`, `"-128/5"`, `"-5903/175"`).
- **Exit code:** `--verify` returns **exit code `2`** whenever `cb.verify()` returns a non-empty list of issues (`CANONICAL-MISMATCH`, `RECIPROCAL-MISMATCH`, `PURE-FX-MISMATCH`, `GROUP-RECON`), halting automated batch workflows.
- **Three independence firewalls in `tools/derive_ch27_oracle.py`:** (1) `derive()` imports zero code from `src/irr_walk/currency_bridge.py` and computes directly from raw CSV/JSON inputs using stdlib `csv`/`json`/`Fraction`; (2) exact reduced-fraction dictionary equality (`stored == fresh`) with zero floating-point tolerance; (3) two-phase `--check` confirming stored `oracle.json` matches fresh derivation BEFORE cross-checking `CurrencyBridge`.
- **Near-miss:** Claiming `derive_ch27_oracle.py` never imports `currency_bridge.py` at all; it deliberately avoids importing it inside `derive()` and imports it ONLY in `main()` under `--check` after `fresh` is already sealed.

## Worked answers: Applied exercises (A1 to A6)

**A1 (5 marks):** `-80 XTR` transfer from `BANK-OVERSEAS` to `BANK-HOME` under `FX: 6/5 -> 27/25` (`1.20 -> 1.08`, `dFX = -0.12`).
- **`OUT (BANK-OVERSEAS)`:** Local `-80 -> 0 XTR` (`d_loc = +80`); reported `-96.00 -> 0.00 XTS` (**total `+96.00`**); `loc = (+80)*(1.20) = +96.00`, `trans = (-80)*(-0.12) = +9.60`, `inter = (+80)*(-0.12) = -9.60`. Sum `96.00 + 9.60 - 9.60 = +96.00`.
- **`IN (BANK-HOME)`:** Local `0 -> -80 XTR` (`d_loc = -80`); reported `0.00 -> -86.40 XTS` (**total `-86.40`**); `loc = (-80)*(1.20) = -96.00`, `trans = 0.00`, `inter = (-80)*(-0.12) = +9.60`. Sum `-96.00 + 0.00 + 9.60 = -86.40`.
- **`GROUP NET`:** Total **`+9.60 XTS`**, `loc = 0.00`, `trans = +9.60`, `inter = 0.00`. Identical to holding `-80 XTR` stationary (`-96.00 -> -86.40`, pure translation `+9.60 XTS`).
- **One-day transit delay (`FX` flat at `1.08` next day):** Day 1 fabricates a phantom **`+96.00 XTS`** group gain (breaking Check 5 with `loc = +96.00`, `inter = -9.60`); Day 2 fabricates a phantom **`-86.40 XTS`** constant-FX group loss (`+96.00 - 86.40 = +9.60` cumulative, but two falsified daily ALCO packs).
- **Near-miss:** Giving `IN` a total of `-96.00` instead of `-86.40` by valuing the incoming closing loan at opening `FX_0 = 1.20`.

**A2 (5 marks):** `OVS-CORP: -200 -> -230 XTR` (`d_loc = -30`), `HDG-CENTRAL-XTR: +40 -> +60 XTR` (`d_loc = +20`), `FX: 1.20 -> 1.32` (`dFX = +0.12`).
- `OVS-CORP`: `-240.00 -> -303.60`, `tot = -63.60` (`loc -36.00 + trans -24.00 + inter -3.60`).
- `HDG-CENTRAL-XTR`: `+48.00 -> +79.20`, `tot = +31.20` (`loc +24.00 + trans +4.80 + inter +2.40`).
- **Combined group pair:** `net d_loc = -10.00 XTR`, `const-FX (local) = -12.00 XTS`, `translation = -19.20 XTS` (unchanged `-160 XTR` net opening stock times `+0.12`), **`interaction = -1.20 XTS`** (`-10 * +0.12`), **`total = -32.40 XTS`**.
- **Governance:** Check 6 (`central_hedge_offsets_overseas_corp`) flips to `False` (`-30 + 20 = -10 != 0`). Non-zero net local movement (`-10 XTR`) reintroduces a `-1.20 XTS` interaction, making the pair order-dependent (`fwd -12.00/-20.40`, `rev -13.20/-19.20`, `shap -12.60/-19.80`). Dual disclosures: host supervisor of `BANK-OVERSEAS` must see full standalone `-30.00 XTR` (`-63.60 XTS`) expansion; parent ALCO of `BANK-HOME` sees the `-10.00 XTR` (`-12.00 XTS` constant-FX) net under-hedge alongside the standalone `+20.00 XTR` (`+31.20 XTS`) swap gain.
- **Near-miss:** Changing combined translation from `-19.20 XTS` when closing `OVS-CORP` moved; translation standalone depends solely on opening stock (`-160 XTR`).

**A3 (5 marks):** Bucket `B6` (`3Y-5Y`, `Gap = +120`, `t_mid = 4`, `t_act = 5`, `r_0 = 5%`, `dr = -200 bp`, `r_1 = 3%`).
- **(a) `deve_bucket`:** `-120 * (4 / 1.05) * (-0.02) = +64/7 = +9.1429`.
- **(b) `deve_reval_mid` (`4Y`):** `120 * (1/1.03^4 - 1/1.05^4) = 120 * (0.88848705 - 0.82270247) = +7.8941`.
- **(c) `deve_reval_act` (`5Y`):** `120 * (1/1.03^5 - 1/1.05^5) = 120 * (0.86260878 - 0.78352617) = +9.4899`.
- **(d) `Timing` (`Reval(act) - Reval(mid)`):** `9.4899 - 7.8941 = +1.5958` (**positive**: longer `5Y` maturity gains MORE under a rate cut).
- **(e) `Conv/PV` (`Reval(mid) - Bucket`):** `7.8941 - 9.1429 = -1.2487` (**negative**: even though positive convexity adds gain on a rate cut, the large opening PV-base omission `120 * 0.8227 = 98.72` vs face `120` still makes the face-value bucket formula overstate the gain at `4Y`!).
- **(f) Total `Diff` (`Reval(act) - Bucket`):** `9.4899 - 9.1429 = +0.3471` (`+1.5958 - 1.2487 = +0.3471`).
- **Sign reversal lesson:** Under `+200 bp` (Figure 27.8), `Timing` was `-1.2879` and `Conv/PV` was `+1.9660`; under `-200 bp`, BOTH signs flip (`+1.5958` and `-1.2487`), and the net difference shrinks from `+0.6781` to `+0.3471`. Any static scaling multiplier breaks immediately when shock direction reverses!
- **Near-miss:** Assuming `Conv/PV` stays positive under `-200 bp` because bond convexity is always positive, forgetting that the PV-base overstatement flips sign on a rate drop (`+9.1429` face linear vs `+7.5218` PV linear; pure convexity is `+0.3723`, while PV-base error is `-1.6211`, net `-1.2487`).

**A4 (5 marks):**
- **(a) Reciprocal quotes relative to `EUR`:** **All three** (`EUR/GBP`, `EUR/USD`, `EUR/INR`) are conventionally quoted as foreign units per `1 EUR`, so all three require exact reciprocal division `V_loc / q`!
- **(b) Schedule 5 EBA `gamma = 0.5` overlay:** Linear economic group `dEVE = -125.00 + 100.00 = -25.00 EUR`. Under EBA `gamma = 0.5`, only `50%` of the positive `USD` currency (`+50.00 EUR`) offsets the `EUR` loss, giving supervisory SOT `dEVE = -125.00 + 50.00 = -75.00 EUR`. Schedule 5 reconciles cleanly: `Economic Net (-25.00) + Regulatory Currency Haircut (-50.00) = Supervisory SOT (-75.00 EUR)`.
- **(c) BIS QR September 2023 boundary:** The BIS survey documents cross-country structural patterns across EME banks (faster pass-through, shorter liability repricing, sovereign bond duration, shallower swap markets) as a stress-testing lens; it provides **zero bank-specific calibration**, so the Indian subsidiary's deposit beta must be estimated from its own historical deposit pricing ledger and registered in the parameter register (critical failure if violated).

**A5 (5 marks):**
- **Three versioned CSV/JSON files:** `fx_rates.csv` (explicit `quote_direction`: `GBP/USD = RECIPROCAL`, `EUR/GBP = DIRECT`, `quote_scale = 1`, exact rational strings), `books.csv` (`GBP` core books, `USD 200m` note, `EUR 100m` HQLA), and `oracle_check.json` (independent standard-library verification file).
- **Four non-negotiable invariants:** (1) exact 3-term bridge (`loc + trans + inter`), (2) exact reciprocal division (`1/q_1 - 1/q_0`) for `GBP/USD`, (3) pure-FX isolation gate (`d_loc = 0 => inter = 0`), (4) single disclosed interaction policy (e.g. forward local-first with materiality disclosure).
- **Two safely deferred global controls:** (1) multi-entity `ENTITY_TRANSFER` transit-break automation, (2) cross-entity `CENTRAL_HEDGE` dual statutory/group mirror scheduling (single legal entity has neither).

**A6 (5 marks):**
- **(a) Plain loan on host holiday:** Baseline `V_rep = V_loc * FX` **remains algebraically exact** (`local = 0.00`, `translation = V_0 * dFX`, `interaction = 0.00`), **PROVIDED** the Chapter 26 calendar flag `HOST_HOLIDAY_CARRY_FORWARD` is stamped so reviewers do not misread a closed holiday market as an active flat session (Condition 5).
- **(b) Cross-currency basis swap with `15 bp` `XCCY` basis move:** **Invalidated** (Condition 1). `V_rep` depends on collateralised cross-currency basis curves and does not factor into `V_loc * FX_spot`. Extension: add explicit `XCCY_BASIS` factor in the counterfactual engine before spot translation or split into two native CSA legs.
- **(c) FX-contingent prepayment mortgages:** **Invalidated** (Condition 2). Local cash flows `V_loc(r, FX)` depend directly on `FX`, breaking separability. Extension: joint `(r, FX)` revaluation isolating the quanto / FX-behavioural trigger under `NONLINEAR_FX_RATE_OPTION`.

## Worked answers: Guided repair lab (R1 to R2)

**R1 (5 marks):** Three distinct defects in `{Open 100.00, Close 131.9987, Local +22.0000, Trans +9.0909, Inter +2.0000, Unexplained -1.0922}`:
1. **Quote truncation (`131.9987` instead of `132.0000`):** Closing reciprocal quote `10/11` was truncated to 4 decimals (`0.9091`), giving `120 / 0.9091 = 131.99868` (error `-0.00132`). Repair: store exact rational `10/11` (or verbatim published rate) so closing equals `132.0000`.
2. **Naive linearised translation (`+9.0909` instead of `+10.0000`):** Used `-V_0 * (dq/q_0) = +100/11`, leaking `+10/11 = +0.9091` convexity error. Repair: use exact `V_0 * (1/q_1 - 1/q_0) = +10.0000`.
3. **Reverse closing-rate local double-count (`+22.0000` alongside `+2.0000` interaction):** Computed `Local = (V_1 - V_0) / q_1 = +22.0000` (which already absorbs the `+2.00` interaction!) and then added `Interaction = +2.0000` a second time, overstating the sum by `+2.0000`! (Check the combined residual in the broken sheet: `31.99868 - (22 + 9.09091 + 2) = 31.99868 - 33.09091 = -1.09223`!) Repair: use opening quote `q_0` for standalone local `(V_1 - V_0) / q_0 = +20.0000`.
- **Repaired exact bridge:** Open `100.00`, Close `132.00`, Total `+32.00`, Local `+20.00`, Translation `+10.00`, Interaction `+2.00`, Unexplained `0.00`.

**R2 (5 marks):**
- **Root cause 1 (`books_sum_equals_ccy_consolidated: False` while `books_sum_equals_entities_sum: True`):** Different entities or books denominated in the exact same currency (`XTR`) translated using **different FX fixing rates** (for instance, `BANK-OVERSEAS` used a 15:00 fixing while `BANK-HOME` used a 17:00 fixing), breaking the Bilinear Additivity Theorem while preserving vertical entity summation. Inspect `fx_rates.csv` / fixing-vintage manifests first.
- **Root cause 2 (`entity_transfer_net_local_zero: False`):** A **one-day cut-off transit break** (one entity booked `XFER-OUT-OVS` on `t_1` while the receiving entity had not booked `XFER-IN-HOME` yet, or booked a mismatched notional), leaving `sum(d_loc) != 0` across `ENTITY_TRANSFER`. Inspect the transfer pairing ledger (`transfer_id` register) and subsidiary posting timestamps.
- **Repair sequence:** (1) Halt publication; (2) enforce one canonical group FX fixing table across all entities for each currency and rerun; (3) reconcile the unpaired `transfer_id` posting date or insert a signed In-Transit Suspense Mirror; (4) re-run `group_views()` and verify all six checks return `True` plus `derive_ch27_oracle.py --check` returns `PASS`.

## Worked answer: Hidden acceptance case (Blind Retest — 20 marks)

Examiner modifications to `data/ch27`: (1) `FX_XTR` depreciates `10%` (`6/5 -> 27/25`, `1.20 -> 1.08`, `dFX = -0.12`, reciprocal `q: 5/6 -> 25/27`); (2) `OVS-CORP` deepens `-200 -> -230 XTR` (`d_loc = -30 XTR`, while `HDG-CENTRAL-XTR` remains `+40 -> +60 XTR`).

**Book-by-book verified table (reported `XTS`):**
- `HOME-MTG` (`BANK-HOME`, `XTS`): `-300.00 -> -315.00` (`tot -15.00 = loc -15.00 + trans 0.00 + inter 0.00`).
- `HOME-DEP` (`BANK-HOME`, `XTS`): `+120.00 -> +125.00` (`tot +5.00 = loc +5.00 + trans 0.00 + inter 0.00`).
- `OVS-CORP` (`BANK-OVERSEAS`, `XTR`): `-240.00 -> -248.40` (`tot -8.40 = loc -36.00 + trans +24.00 + inter +3.60`).
- `OVS-DEP` (`BANK-OVERSEAS`, `XTR`): `+96.00 -> +86.40` (`tot -9.60 = loc 0.00 + trans -9.60 + inter 0.00`).
- `XFER-OUT-OVS` (`BANK-OVERSEAS`, `XTR`): `-60.00 -> 0.00` (`tot +60.00 = loc +60.00 + trans +6.00 + inter -6.00`).
- `XFER-IN-HOME` (`BANK-HOME`, `XTR`): `0.00 -> -54.00` (`tot -54.00 = loc -60.00 + trans 0.00 + inter +6.00`).
- `HDG-CENTRAL-XTR` (`BANK-HOME`, `XTR`): `+48.00 -> +64.80` (`tot +16.80 = loc +24.00 + trans -4.80 + inter -2.40`).

**Exact answers to parts (a) through (g):**
- **(a) Local view (native currency):** `XTS: -180.00 -> -190.00` (move **`-10.00 XTS`**); `XTR: -130.00 -> -140.00` (move **`-10.00 XTR`** — no longer zero!).
- **(b) Constant-FX view (`XTS @ opening FX_0 = 1.20`):** `-336.00 -> -358.00` (`-190 - 140*1.20 = -358`), constant-FX move **`-22.00 XTS`** (`-10.00` domestic + `-12.00` net overseas under-hedge).
- **(c) Translated view (`XTS @ spot FX_1 = 1.08`):** `-336.00 -> -341.20` (`-190 - 140*1.08 = -341.20`), total move **`-5.20 XTS`**, decomposed cleanly as **`local -22.00 + translation +15.60 + interaction +1.20 = -5.20 XTS`** (`-130 * -0.12 = +15.60`, `-10 * -0.12 = +1.20`).
- **(d) Consolidated group two-component splits (NO LONGER order-invariant because `interaction = +1.20 != 0`):**
  - Forward (local-first): `local -22.00`, `translation +16.80`.
  - Reverse (FX-first): `local -20.80`, `translation +15.60`.
  - Shapley (symmetric): `local -21.40`, `translation +16.20`.
- **(e) Entity totals (reported `XTS`):**
  - `BANK-HOME`: `-132.00 -> -179.20` (`tot -47.20 = loc -46.00 + trans -4.80 + inter +3.60`).
  - `BANK-OVERSEAS`: `-204.00 -> -162.00` (`tot +42.00 = loc +24.00 + trans +20.40 + inter -2.40`).
  - Verify vertical sum: `-47.20 + 42.00 = -5.20`; `-46 + 24 = -22`; `-4.80 + 20.40 = +15.60`; `+3.60 - 2.40 = +1.20`.
- **(f) `ENTITY_TRANSFER` group net:** `OUT +60.00` + `IN -54.00` = **`+6.00 XTS`** (`loc 0.00 + trans +6.00 + inter 0.00`), strictly invariant to the transfer!
- **(g) Six reconciliation checks:** Checks 1 to 5 **PASS (`True`)**; **Check 6 (`central_hedge_offsets_overseas_corp`) FAILS (`False`)** because `OVS-CORP (-30) + HDG-CENTRAL-XTR (+20) = -10 XTR != 0`!
- **Executive risk insight (required for full 20 marks):** On the surface, the consolidated translated headline looks calm at **`-5.20 XTS`** (nearly five times smaller than the `-25.60 XTS` headline of the baseline chapter!). In reality, **genuine constant-FX economic risk deteriorated more than twice as fast (`-22.00 XTS` versus `-10.00 XTS`)**, disguised by `+15.60 XTS` of FX depreciation translation relief and `+1.20 XTS` of positive FX interaction. Relying on translated headlines alone would miss a major `-10.00 XTR` unhedged corporate lending surge in `BANK-OVERSEAS`!
- **Near-miss:** Correctly computing `-22.00` and `+15.60` but forgetting the `+1.20` group interaction (still assuming group interaction is `0.00` as in the baseline) and getting `-6.40` instead of `-5.20`.

## Marking notes: Field assignment, oral defence, and handover

- **Field assignment (8 marks):** Award full marks for explicit quote directions (`DIRECT` vs `RECIPROCAL`), exact rational or high-precision zero-plug reconciliation across all three views, explicit handling of bucket-vs-reval or regulatory overlay where applicable, and clean anonymisation. Deduct sharply if any local figure is back-solved from a translated total or if interaction is hidden as an unnamed plug.
- **Oral defence (7 marks):**
  - *Follow-up 1 (`+20/+12` vs `+22/+10`):* Strong candidates state clearly that both bridges are arithmetically exact (`+32.00`), that `+2.00` is a jointly produced cross-factor interaction owned by neither desk causally, and that forward local-first (`+20.00`) is chosen as a **disclosed governance policy** so desk limit tracking ties penny for penny to the constant-FX report, while the workpaper prints `+20 / +10 / +2` openly so nothing is concealed.
  - *Follow-up 2 (why print `-50.40 XTS` for `BANK-OVERSEAS`):* Strong candidates distinguish **economic group consolidation** from **standalone legal-entity solvency and host-regulator jurisdiction** (Chapter 15 + Section 27.10). Because `HDG-CENTRAL-XTR` sits legally inside `BANK-HOME` without a back-to-back internal mirror swap, `BANK-OVERSEAS`'s host supervisor sees an unhedged `-20.00 XTR` deterioration; suppressing standalone visibility risks a silent host-country Pillar 2 breach.
- **Investigation hook:** Confirm candidate links Chapter 27's order-dependent entity interactions (`-3.60` and `+3.60`) and two-factor splits (`+20/+12`, `+22/+10`, `+21/+11`) directly to Chapter 28's four-factor fixed-order versus symmetric Shapley rank-flip challenge.
