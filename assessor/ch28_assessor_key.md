---
kind: assessor_key
chapter: 28
title: "Chapter 28. Reviewer's challenge: assessor key and adjudication guide"
book: "The Interest Rate Risk Movement Analysis Handbook"
author: "Rajesh Ranjan Mahapatra"
---

# Chapter 28. Reviewer's challenge: assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Kept separate from the chapter narrative (`manuscript/part6/ch28_reviewers_challenge.md`) to preserve assessment integrity. Every benchmark figure below derives from `data/ch28`, `src/irr_walk/method_challenge.py`, and `tools/derive_ch28_oracle.py`.

## Executed reference output (`labs/ch28_challenge.py key-answers`)

~~~text
$ PYTHONPATH=src python3 labs/ch28_challenge.py key-answers
Chapter 28 key answers:
  K1. Fixed vs Shapley tie to +140.00 yet flip #1 driver: curve (+60) -> volume (199/3 = +66.3333)
  K2. Invariance: ORDER_INVARIANT=['carry'] (carry=-12 in all 24 orders); ORDER_DEPENDENT=['volume', 'curve', 'behaviour']
  K3. Incompatible hybrid state: 3/6 admissible orders, admissible avg distorts position by -2/3 (70/3 vs 24), unidentified model+curve residual = +33
  K4. DissentRegister: 2 recorded entries preserved verbatim; silent overwrite raises DissentOverwriteError
  K5. Perfect Bridge: all 3 cases tie to 0.00 residual yet 0 are causally valid (necessary=True, sufficient=False)
  K6. Conference Defence: identical market SHA-256 (a632f89c3bcf), 0.00 economic move under MAP-V1 & MAP-V2, -45.00 is 100% mapping shift -> REJECT_ECONOMIC_RISK_CLAIM
~~~

## Guided exercises (worked answers, near-misses, and critical failures)

**G1 (Reversed fixed sequence `['behaviour', 'curve', 'volume', 'carry']`).**
- **Exact worked solution:** Start at `v({}) = 100`. Step 1 (`behaviour`): `v({behaviour}) = 120`, delta **+20.00**. Step 2 (`curve`): `v({behaviour, curve}) = 168`, delta `168 - 120` = **+48.00**. Step 3 (`volume`): `v({behaviour, curve, volume}) = 252`, delta `252 - 168` = **+84.00**. Step 4 (`carry`): `v(all) = 240`, delta `240 - 252` = **-12.00**. Sum = `20 + 48 + 84 - 12 = +140.00` (exact endpoint tie). Ranking by `|effect|`: `['volume', 'curve', 'behaviour', 'carry']` (`#1 volume = +84.00`, `#2 curve = +48.00`, `#3 behaviour = +20.00`, `#4 carry = -12.00`). Compared with house fixed order (`#1 curve +60`, `#2 volume +50`), reversing the sequence puts `volume` at its exact permutation ceiling (`+84.00`) and `behaviour` at its exact permutation floor (`+20.00`), matching symmetric Shapley's ranking (`volume > curve > behaviour > carry`) while widening the `volume - curve` gap from `+11.00` (Shapley) to `+36.00`.
- **Near-miss:** Computing `volume` at `+70` instead of `+84` by forgetting that `behaviour` (`1.2`) has already transitioned before `volume` (`50 * 1.4 * 1.2 = 84`, rather than `50 * 1.4 = 70`).
- **Critical failure:** Allowing `carry` to differ from `-12.00` when moved to the last slot, or failing to close to `+140.00`.

**G2 (Möbius dividends and Shapley reconstruction).**
- **Exact worked solution:** From Table 28.1:
  - `Delta({curve, volume}) = v({volume, curve}) - v({volume}) - v({curve}) + v({}) = 210 - 150 - 140 + 100 = +20`.
  - `Delta({behaviour, volume}) = 180 - 150 - 120 + 100 = +10`.
  - `Delta({behaviour, curve}) = 168 - 140 - 120 + 100 = +8`.
  - `Delta({behaviour, curve, volume}) = 252 - 210 - 180 - 168 + 150 + 140 + 120 - 100 = +4`.
  - `Delta({carry, curve, volume}) = 198 - 138 - 128 - 210 + 88 + 150 + 140 - 100 = 0`.
  - Singletons: `carry = -12`, `volume = +50`, `curve = +40`, `behaviour = +20`.
  - Shapley via `sum_{i in T} Delta(T) / |T|`:
    - `carry = -12 / 1 = -12`.
    - `volume = 50 + 20/2 + 10/2 + 4/3 = 65 + 4/3 = 199/3` (`+66.3333`).
    - `curve = 40 + 20/2 + 8/2 + 4/3 = 54 + 4/3 = 166/3` (`+55.3333`).
    - `behaviour = 20 + 10/2 + 8/2 + 4/3 = 29 + 4/3 = 91/3` (`+30.3333`).
  - `carry` has `spread == 0` across all 24 permutations because every cross-factor dividend containing `carry` equals `0`, so its marginal contribution `v(S union {carry}) - v(S)` equals `-12` identically for all 8 subsets `S`.
- **Near-miss:** Dividing the triple dividend `+4` by `4` (number of total factors) instead of `3` (size of coalition `{behaviour, curve, volume}`), yielding `66` instead of `199/3`.
- **Critical failure:** Summing dividends with all positive signs instead of alternating inclusion-exclusion signs `(-1)^(|T|-|R|)`.

**G3 (Incompatible hybrid state `CH28-HYBRID-INFEASIBLE`).**
- **Exact worked solution:** Six permutations of `['position', 'model', 'curve']`:
  - **Inadmissible (3/6):** `['position', 'curve', 'model']` (hits `{'curve', 'position'}`), `['curve', 'position', 'model']` (hits `{'curve'}`), `['curve', 'model', 'position']` (hits `{'curve'}`). All 3 raise `InfeasibleHybridStateError`.
  - **Admissible (3/6):**
    1. `['position', 'model', 'curve']`: `position = 120 - 100 = +20`, `model = 132 - 120 = +12`, `curve = 168 - 132 = +36`.
    2. `['model', 'position', 'curve']`: `model = 110 - 100 = +10`, `position = 132 - 110 = +22`, `curve = 168 - 132 = +36`.
    3. `['model', 'curve', 'position']`: `model = 110 - 100 = +10`, `curve = 140 - 110 = +30`, `position = 168 - 140 = +28`.
  - **Admissible-only average:** `position = (20+22+28)/3 = 70/3` (`+23.3333`), `model = (12+10+10)/3 = 32/3` (`+10.6667`), `curve = (36+36+30)/3 = 34` (`+34.0000`). Sum = `+68.00`.
  - **Atomic-block feasible Shapley:** `position = ((120-100) + (168-140))/2 = (20+28)/2 = +24.00`; `model+curve = ((140-100) + (168-120))/2 = (40+48)/2 = +44.00`. Sum = `+68.00`.
  - **Exact bias from admissible-only averaging:** `position` bias = `70/3 - 24 = -2/3` (`-0.6667`); `model` bias relative to identifiable old-curve model avg (`+11.00`) = `32/3 - 11 = -1/3`; spurious windfall to `curve` = `+1.00` (`34 - 33`).
  - **Within-block decomposition of `+44.00`:** Identifiable `model` avg = `((110-100) + (132-120))/2 = +11.00`; **unidentified within-block residual = `44 - 11 = +33.00`**.
- **Near-miss:** Computing atomic-block Shapley accurately (`24`, `44`) but calling `+33.00` "pure curve effect" rather than an unidentified `curve + (model, curve)` residual.
- **Critical failure:** Treating the 3-order admissible average (`70/3`, `32/3`, `34`) as an unbiased full Shapley decomposition or inventing fake values for `v({curve})`.

**G4 (Immutable `DissentRegister`).**
- **Exact worked solution:** Four runtime barriers: (1) duplicate `entry_id` rejected in `record()` with `DissentOverwriteError`, (2) `overwrite()` unconditionally raises `DissentOverwriteError`, (3) `delete()` unconditionally raises `DissentOverwriteError`, and (4) `@dataclass(frozen=True)` on `DissentEntry` and `ResolutionRecord` plus immutable `tuple` storage for `resolutions` raises `FrozenInstanceError` on attribute mutation. Compliant call for `DIS-2027-02`:
  `reg.reconsider("DIS-2027-02", evidence_cited="ALCO Pack v2 replaced admissible-only average with atomic-block Shapley (position +24.00, model+curve +44.00) and flagged +33.00 within-block residual as unidentified.", resolved_by="ALCO Chair", resolved_at="2027-02-20T10:15:00")`.
  The two fields asserted byte-for-byte identical at runtime are `dissenting_interpretation` and `falsifiable_evidence_required`.
- **Near-miss:** Listing only `overwrite()` and `delete()` while omitting duplicate `record()` and `@dataclass(frozen=True)`.
- **Critical failure:** Suggesting editing `dissenting_interpretation` to reflect the updated status or passing blank `evidence_cited`.

**G5 (Thought Experiment: The Perfect Bridge).**
- **Exact worked solution:** All three cases open at `100.00`, close at `240.00`, total `+140.00`:
  - `PB-1-PLUGGED`: `-12 + 50 + 45.5 + 56.5 = +140.00`, residual `0.00`. Peak error `14.50` (`+14.50` on `behaviour`, `-14.50` plugged into `curve`; L1 gross error `29.00`). Control: **anti-plugging independent coalition repricing** (every driver line must come directly from `v(S_k) - v(S_{k-1})`, never `total - sum(others)`).
  - `PB-2-ORDER-SPIN`: `-12 + 50 + 60 + 42 = +140.00`, residual `0.00`. Peak L-infinity distortion vs Shapley = `49/3 = 16.3333` on `volume` (L1 vs Shapley = `49/3 + 14/3 + 35/3 = 98/3 = 32.6667`). Control: **symmetric Shapley benchmark + `[min, max]` permutation bounds disclosure + ex-ante policy**.
  - `PB-3-CANCELLING-ERRORS`: `-12 + 50 + 60 + 60 - 18 = +140.00`, residual `0.00`. Gross L1 error = `|+18.00| + |-18.00| = 36.00`. Control: **granular sub-book / legal-entity L1 reconciliation + independent trade-blotter spot repricing**.
  - Logical proof: causal validity requires exact arithmetic closure (`C => R`, so `zero_residual_necessary = True`), while three constructive zero-residual counterexamples with `causally_valid = False` prove `R =/=> C` (`zero_residual_sufficient = False`).
- **Near-miss:** Reporting `18.00` instead of `36.00` for `PB-3-CANCELLING-ERRORS` without noting the distinction between single-leg error (`18.00`) and gross L1 attribution error (`36.00`).
- **Critical failure:** Classifying `PB-2-ORDER-SPIN` as causally valid simply because it contains no coding error, or claiming zero residual guarantees causal accuracy.

**G6 (Expert Case Conference valuation and concurrent-movement paths).**
- **Exact worked solution:** `shock_bp = 200`, `dr = 1/50 = 0.02`.
  - Base case (`FIXED-ASSETS` `3,600 * 5Y`, `DEP-SIGHT` `3,000`): `dEVE_assets = -3,600 * 5 * 0.02 = -360.00`. Under `MAP-V1` (`eff_dur = (3/5)*5 = 3.00Y`), `dEVE_dep = +3,000 * 3 * 0.02 = +180.00`, net **`-180.00`**. Under `MAP-V2` (`eff_dur = (9/20)*5 = 2.25Y`), `dEVE_dep = +3,000 * 2.25 * 0.02 = +135.00`, net **`-225.00`**.
  - Concurrent-movement extension (`DEP-SIGHT` rises `3,000 -> 3,400` simultaneously with `MAP-V1 -> MAP-V2`):
    - `V(P0, MAP-V1) = -180.00`, `V(P1, MAP-V1) = -360 + 3,400 * 3.00 * 0.02 = -156.00`.
    - `V(P0, MAP-V2) = -225.00`, `V(P1, MAP-V2) = -360 + 3,400 * 2.25 * 0.02 = -207.00`.
    - Reported mixed-basis move = `-207 - (-180) = -27.00`.
    - **Path 1 (`MAP-V1` common basis):** Economic move = `-156 - (-180) = +24.00`; mapping shift at `T1` = `-207 - (-156) = -51.00`; sum = `-27.00`.
    - **Path 2 (`MAP-V2` common basis):** Restatement at `T0` = `-225 - (-180) = -45.00`; economic move = `-207 - (-225) = +18.00`; sum = `-27.00`.
    - Exact cross-term (`balance_growth * duration_shift * dr`) = `400 * (-0.75) * 0.02 = -6.00`. Symmetric Shapley midpoint: economic = `+21.00`, mapping restatement = `-48.00`.
- **Near-miss:** Inverting the sign of `dEVE_dep` (making rising rates hurt liabilities instead of reducing liability PV, yielding `-540` instead of `-180`).
- **Critical failure:** Attributing `-27.00` entirely to economic risk or failing to reconcile `economic + mapping_shift == -27.00`.

## Applied exercises (marking criteria)

**A1 (Flip-threshold `dc*`).**
- **Exact solution:** Under house order `['carry', 'volume', 'curve', 'behaviour']`, `volume` gets `50 * 1 * 1 = +50`, while `curve` gets `150 * dc * 1 = 150 * dc`. Thus `curve > volume` iff `150 * dc > 50`, i.e., **`dc* = 1/3`** (`curve_1 > 4/3 = 1.3333...`). At `dc = 1/3`, fixed order has an exact tie (`volume = 50`, `curve = 50`), and for any `dc > 1/3` (such as `dc = 0.4` in `CH28-ATTRIBUTION-FLIP`), `curve` overtakes `volume`. Meanwhile under symmetric Shapley at `dc = 1/3`, standalone `volume = 50 > standalone curve = 100/3 = 33.3333`, and `volume` also earns a larger interaction with `behaviour` (`+5` vs `+10/3`), so Shapley puts `volume` decisively ahead (`50 + 25/3 + 5 + 10/9 = 580/9 = 64.4444` vs `curve = 100/3 + 25/3 + 10/3 + 10/9 = 415/9 = 46.1111`, a **+18.3333** lead for `volume`!). In fact, symmetric Shapley only lets `curve` overtake `volume` when `dc > 1/2` (`curve_1 > 1.5`), leaving the entire region `1/3 < dc < 1/2` as a guaranteed rank-flip zone!
- **Near-miss:** Setting `100 * dc = 50` (`dc* = 0.5`), forgetting that `curve` moves *after* `volume = 150` in the house fixed sequence.

**A2 (Partial-identification stress completions).**
- **Exact solution:**
  - **Completion A** (`Delta({model, curve}) = 0`, `Delta({pos, model, curve}) = 0`): requires `v({curve}) = v({model, curve}) - v({model}) + v({}) = 140 - 110 + 100 = 130`, and `v({curve, position}) = 168 - 132 + 120 = 156` (wait: check `v({curve, position}) - v({curve}) = 156 - 130 = 26`, so `Delta({position, curve}) = 156 - 120 - 130 + 100 = +6`, and triple dividend `168 - 140 - 156 - 132 + 120 + 110 + 130 - 100 = 0`). Exact 3-player Shapley via Möbius (`pos=20`, `mod=10`, `crv=30`, `pos*mod=2`, `pos*crv=6`, `mod*crv=0`, triple=`0`): **`position = 20 + 1 + 3 = +24.00`, `model = 10 + 1 = +11.00`, `curve = 30 + 3 = +33.00`**.
  - **Completion B** (`v({curve}) = 100`, `v({curve, position}) = 120`): Möbius dividends become `pos=20`, `mod=10`, `crv=0`, `pos*mod=2`, `pos*crv=0`, `mod*crv=30`, triple=`168 - 140 - 120 - 132 + 120 + 110 + 100 - 100 = +6`. Exact 3-player Shapley: **`position = 20 + 1 + 0 + 6/3 = +23.00`, `model = 10 + 1 + 15 + 2 = +28.00`, `curve = 0 + 0 + 15 + 2 = +17.00`**. (Sum = `23 + 28 + 17 = +68`.)
  - Notice: across identical observed feasible states, `model` swings from `+11.00` to `+28.00` (`+17.00` swing) and `curve` swings from `+33.00` to `+17.00` (`-16.00` swing)!
- **Critical failure:** Claiming `model` and `curve` stay invariant across completions A and B.

**A3 (Bypassing naive hash gates).**
- **Exact solution:** **False negative:** editing `core_share` from `3/5` to `9/20` directly in-place inside the database row still named `"MAP-V1"` keeps `hash("MAP-V1") == hash("MAP-V1")`, allowing a `-45.00` mapping shift through as economic risk. **False positive:** exporting identical market quotes with reordered JSON keys (`{"10Y":...,"1Y":...}` vs `{"1Y":...,"10Y":...}`) or added whitespace alters raw-file SHA-256 even though zero quotes changed, triggering spurious alerts. **Fix:** `hashlib.sha256(json.dumps(normalised_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()` over full parameter contents with exact rational string normalisation.

**A4 (Method Challenge Memo lab) & A5 (Standalone permutation script).**
- **Marking points for A4:** All 7 sections present; exact JSON paths cited (e.g., `compare.shapley_effects.volume = "199/3"`, `hybrid.unidentified_residual = "33"`, `conference.market_hash_t0 = "a632f89c3bcf..."`); exact `CONDITIONAL_PASS_WITH_DISSENT` vs `HARD_BLOCK` separation; repeating-fraction rounding footnote included (`+139.9999` vs exact `420/3 = +140`).
- **Marking points for A5:** Zero imports from `src/irr_walk`; counts exactly `12` orders for `['curve', 'volume', 'behaviour', 'carry']`, `8` orders for `['volume', 'curve', 'behaviour', 'carry']`, and `4` orders for `['volume', 'behaviour', 'curve', 'carry']`; confirms exact `Fraction` mean of `curve - volume` across all 24 orders equals `-11`.

## Hidden acceptance case: blind retest (complete worked solution)

**Part (a): Modified `attribution_case.json` with `volume_1 = 130` (`dv = +30`, `dc = +0.4`, `db = +0.2`, `carry_delta = -12`).**
- **Opening:** `100`. **Closing:** `-12 + 130 * (14/10) * (12/10) = -12 + 130 * (168/100) = -12 + 218.4 = 206.4` (`1032/5`). **Total movement:** `+106.4` (`532/5`).
- **Möbius dividends:**
  - Singletons: `carry = -12`, `volume = 30`, `curve = 40`, `behaviour = 20` (standalone sum = `+78`).
  - Pairs: `(curve, volume) = 30 * 0.4 = +12`; `(behaviour, volume) = 30 * 0.2 = +6`; `(behaviour, curve) = 100 * 0.4 * 0.2 = +8`. All `carry` cross-terms = `0`.
  - Triple: `(behaviour, curve, volume) = 30 * 0.4 * 0.2 = 2.4` (`12/5`).
  - Check sum: `-12 + 30 + 40 + 20 + 12 + 6 + 8 + 2.4 = +106.4` (`532/5`).
- **House fixed order `['carry', 'volume', 'curve', 'behaviour']`:**
  - `carry = -12.00`
  - `volume = +30.00`
  - `curve = 40 + 12 = +52.00`
  - `behaviour = 20 + 6 + 8 + 2.4 = +36.40` (`182/5`)
  - Fixed ranking by `|effect|`: `['curve', 'behaviour', 'volume', 'carry']` -> **`#1 = curve (+52.00)`**, and **`#2 = behaviour (+36.40)`** ahead of `volume (+30.00)`!
- **Exact symmetric Shapley:**
  - `carry = -12` (`-12.0000`)
  - `volume = 30 + 12/2 + 6/2 + (12/5)/3 = 39 + 4/5 = 199/5` (`+39.8000`)
  - `curve = 40 + 12/2 + 8/2 + 4/5 = 50 + 4/5 = 254/5` (`+50.8000`)
  - `behaviour = 20 + 6/2 + 8/2 + 4/5 = 27 + 4/5 = 139/5` (`+27.8000`)
  - Check sum: `-60/5 + 199/5 + 254/5 + 139/5 = 532/5 = +106.4000`.
  - Shapley ranking by `|effect|`: `['curve', 'volume', 'behaviour', 'carry']` -> **`#1 = curve (+50.8000)`**, **`#2 = volume (+39.8000)`**, **`#3 = behaviour (+27.8000)`**.
- **Blind-retest insight (what earns full marks):**
  - `top_driver_flipped` is now **`False`** (`curve` is `#1` under BOTH methods because standalone `curve = +40` now beats standalone `volume = +30`!).
  - **HOWEVER**, `ranking_flipped` is STILL **`True`**! The `#2` and `#3` drivers **invert**: house fixed order puts `behaviour (+36.40)` ahead of `volume (+30.00)` because `behaviour` moved last and absorbed `+16.40` of interactions, whereas symmetric Shapley puts `volume (+39.80)` decisively ahead of `behaviour (+27.80)` by `+12.00`!
  - `carry` (`-12`) remains the sole `ORDER_INVARIANT` driver (`spread = 0`).
- **Near-miss:** Seeing `top_driver_flipped == False` and falsely claiming `ranking_flipped == False` without checking the `#2` versus `#3` swap between `behaviour` and `volume`!

**Part (b): Modified `conference_case.json` (`MAP-V2`: `core_share = 9/20`, `core_duration_years = 20/3`).**
- **Effective deposit duration under modified `MAP-V2`:** `(9/20) * (20/3) + (11/20) * 0 = 3.00` years, identically equal to `MAP-V1`'s effective duration (`3.00` years)!
- **Downside EVE sensitivities (`+200 bp`):** `MAP-V1 = -180.00`; modified `MAP-V2 = -360 + 3,000 * 3.00 * 0.02 = -180.00`. Reported move = **`0.00`**, economic move under `MAP-V1` = **`0.00`**, mapping shift on `+200 bp` parallel shock = **`0.00`**.
- **Hash gate verdict (what earns full marks):** `mapping_hash_v2 != mapping_hash_v1` **STILL FIRES** because the canonical parameter dictionary changed (`core_share` changed from `3/5` to `9/20` and `core_duration_years` changed from `5` to `20/3`)! Even though the two changes cancelled cleanly under a **linear parallel duration approximation**, they do **NOT** cancel under non-parallel curve twists (steepener/flattener shocks between `5Y` and `6.67Y`), convexity, or liquidity runoff horizons! Therefore `CTRL-COMMON-MAPPING-HASH-GATE` **must still detect the mapping hash change, trigger mandatory parallel valuation across the full regulatory scenario grid (including steepener/flattener and short-rate shocks), and route the parameter edit through formal Model Risk governance** rather than ignoring it just because the parallel `+200 bp` headline move happened to equal `0.00`!
- **Critical failure:** Concluding that `CTRL-COMMON-MAPPING-HASH-GATE` stays silent because the parallel `+200 bp` move equals `0.00`, which violates the exact Perfect Bridge principle (`PB-3-CANCELLING-ERRORS`) inside parameter governance.

## Oral defence rubric (3 minutes, 30 marks)

1. **Objection 1 (10 marks: Fixed vs Shapley):** Must cite exact `+140.00` tie, `+20.00` `volume * curve` interaction capture pushing `curve` (`+60`) past `volume` (`+50`) even though standalone `volume (+50) > curve (+40)` and Shapley puts `volume (199/3 = +66.33)` ahead of `curve (166/3 = +55.33)` by `+11.00`; must commit to pre-committed policy + Table 28.9 bounds disclosure + `DIS-2027-01`.
2. **Objection 2 (10 marks: Hybrid `+33.00` residual):** Must explain why `old_model` cannot price `new_curve`, cite `3/6` admissible orders, quantify the exact `-2/3` bias imposed on unconstrained `position` (`70/3` vs `24`), and defend atomic-block Shapley (`position +24`, `model+curve +44` = `+11` identifiable model + `+33` unidentified residual) + `DIS-2027-02`.
3. **Objection 3 (10 marks: Overnight `-45.00` hedge pressure):** Must reject immediate economic hedging (`REJECT_ECONOMIC_RISK_CLAIM`), cite matching market (`a632f89c3bcf97dd`) and position (`2f6674289c836855`) SHA-256 digests, cite `0.00` economic move under both `MAP-V1` and `MAP-V2`, isolate `-45.00` as `3,000 * 0.75Y * 200 bp` duration drop from `MAP-V1 -> MAP-V2`, and distinguish immediate overnight economic risk (false) from planned committee-approved restatement rebalancing under `CTRL-COMMON-MAPPING-HASH-GATE`.
