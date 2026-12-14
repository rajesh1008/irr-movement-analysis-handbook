# Chapter 30 assessor key: capstone daily walk

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner exercises (`drafts/ch30/16.md` / `manuscript/part6/ch30_capstone_daily_walk.md`) to preserve assessment integrity.

## Executed reference output (`labs/ch30_capstone.py key-answers`)

~~~text
A1 Dual-metric GROUP summary (2027-03-04 -> 2027-03-05):
   EARN_SENS_12M  open=2,550.00 close=2,295.50 move=-254.50 unexplained=-180.00
   EV_SENS        open=-19,706.24 close=-21,798.81 move=-2,092.57 unexplained=-680.00
A2 Transfer LN-TFR-01 EV_SENS: BANK-NORTH=+15,595.54, BANK-SOUTH=-15,595.54, GROUP=0.00
A3 Floor DEP-FLOOR-01 (2.50% floor, beta=0.35): open nonlin=+420.00, close nonlin=+168.00, XTS v1->v2 EARN=-168.00
A4 Quiet group vs local triggers: EARN_SENS_12M quiet=True, EV_SENS quiet=True; dispositions=ESCALATE, HOLD, ROUTINE
A5 Open material residuals force disposition=HOLD_CAUSAL_CLOSURE (owner=ALCO-WALK-LEAD)
A6 Mid-defence beta 0.35->0.55: EARN move_diff=+252.00, EV move_diff=+736.24, revised_pack=CAP-20270305-P1-BETA-11_20
A7 Post-approval vintage gate: VINTAGE-CHANGED-POST-APPROVAL (release_allowed=False, new_pack=CAP-20270305-P2, original_decision_intact=True)
~~~

## Worked answers, near-misses, and critical failures

**A1 (Dual-metric group reconciliation and horizon contrast):**
- **Exact values (`GROUP`):**
  - `EARN_SENS_12M`: `open = 2,550.00`, `ENTITY_TRANSFER = 0.00`, `VOLUME_AND_MIX = +150.00`, `CURVE_MOVE_INITIAL = -84.00`, `CURVE_REVISION_XTS = -168.00`, `FX_TRANSLATION = +27.50`, `modelled_close = 2,475.50`, `UNEXPLAINED = -180.00`, `close = 2,295.50`, `observed_total_move = -254.50`.
  - `EV_SENS`: `open = -19,706.24`, `ENTITY_TRANSFER = 0.00`, `VOLUME_AND_MIX = -585.22`, `CURVE_MOVE_INITIAL = -31.16`, `CURVE_REVISION_XTS = -270.56`, `FX_TRANSLATION = -525.63`, `modelled_close = -21,118.81`, `UNEXPLAINED = -680.00`, `close = -21,798.81`, `observed_total_move = -2,092.57`.
- **Opposite horizon signs:** `VOLUME_AND_MIX` helps earnings (`+150.00` from net `+1,050.00` floating asset expansion in **BANK-NORTH** minus `-900.00` floating runoff in **BANK-SOUTH**) while hurting EV (`-585.22` because adding `+70,000 kXTS` floating stub and `+5,000 kXTR` five-year fixed asset increases rate-hike value losses beyond the `+297.26` stub relief from shrinking `LN-SOUTH-FLT`). `FX_TRANSLATION` (`1.20 -> 1.25`) scales **BANK-SOUTH**'s net positive **XTR** earnings sensitivity (`+550 kXTR * 0.05 = +27.50`) upward while magnifying its heavy negative **XTR** economic value sensitivity (`-10,512.63 kXTR * 0.05 = -525.63`) downward.
- **Near-miss:** Claiming opening `EV_SENS` fails vertical consolidation because `-7,181.45 + (-12,524.80) = -19,706.25` differs by `0.01` from displayed `-19,706.24` (pure half-up display rounding of exact rational fractions).
- **Critical failure:** Smearing `-180.00` or `-680.00` into `VOLUME_AND_MIX` or `FX_TRANSLATION` to report zero residual (unsupported material figure / causal laundering).

**A2 (Cross-entity product transfer and mixed-currency trap):**
- **Exact values (`LN-TFR-01`):** `EARN_SENS_12M`: `BANK-NORTH = 0.00`, `BANK-SOUTH = 0.00`, `GROUP = 0.00`. `EV_SENS`: `BANK-NORTH = +15,595.54`, `BANK-SOUTH = -15,595.54`, `GROUP = 0.00` (`nets_to_zero = True`).
- **Sign derivation:** Removing a five-year fixed loan carrying `-15,595.54 kXTS` of negative EV sensitivity from **BANK-NORTH** yields `0 - (-15,595.54) = +15,595.54 kXTS`; adding it to **BANK-SOUTH** yields `-15,595.54 kXTS`.
- **Mixed-currency trap:** `LN-TFR-01` remains denominated in **XTS** (`FX = 1`) after entering **BANK-SOUTH**, so its `FX_TRANSLATION` is `0.00`. Erroneously multiplying its closing EV sensitivity (`-15,213.11 kXTS`) by `(1.25 / 1.20 - 1) = 1/24` injects a phantom FX translation loss of **`-633.88 kXTS`** (inflating **BANK-SOUTH** FX translation from `-525.63` to `-1,159.51 kXTS`).
- **Near-miss:** Reporting `-15,595.54` for **BANK-NORTH** and `+15,595.54` for **BANK-SOUTH** (inverted sign convention).
- **Critical failure:** Applying **XTR** FX translation at the legal-entity level rather than the contract level, corrupting the bridge by `-633.88 kXTS`.

**A3 (Binding deposit floor geometry and linear failure):**
- **Exact values (`DEP-FLOOR-01`, `beta = 0.35`, `margin = 1.10%`, `floor = 2.50%`, `balance = 240,000 kXTS`):**
  - `open` (`r0 = 3.50%`): `unc = 2.325%`, `eff_base = 2.500%` (`binds = True`), `eff_shock = 3.025%`, `EARN floored = -1,260.00`, `linear = -1,680.00`, `nonlin = +420.00`.
  - `close_v1` (`r0 = 3.60%`): `unc = 2.360%`, `eff_base = 2.500%` (`binds = True`), `eff_shock = 3.060%`, `EARN floored = -1,344.00`, `linear = -1,680.00`, `nonlin = +336.00`.
  - `close_v2` (`r0 = 3.80%`): `unc = 2.430%`, `eff_base = 2.500%` (`binds = True`), `eff_shock = 3.130%`, `EARN floored = -1,512.00`, `linear = -1,680.00`, `nonlin = +168.00`.
  - Total curve-move EARN impact: floored **`-252.00 kXTS`** (`-84.00` on `v1`, `-168.00` on `v2`) versus linear **`0.00 kXTS`**.
- **Break-even overnight rate:** `(2.50% - 1.10%) / 0.35 = 1.40% / 0.35 =` **`4.00%`**.
- **Remaining headroom at close (`v2`):** **`20 basis points`** (`4.00% - 3.80%`), corresponding to **`+168.00 kXTS`** of remaining floor cushion (`240,000 * 0.35 * 0.0020`).
- **Near-miss:** Computing linear sensitivity as `-1,680.00` correctly but reporting curve-move impact as `+252.00` instead of `-252.00` (dropping the liability sign).
- **Critical failure:** Ignoring the floor (`ignore_floor = True`), which leaves `-252.00 kXTS` unexplained inside **BANK-NORTH** or misattributes it to volume.

**A4 (Quiet group masking and three-plane routing):**
- **Exact routing classifications:**
  - `EARN_SENS_12M`: `GROUP` (`-254.50` vs `400.00`) -> **`ROUTINE`** (`quiet_group_hiding_local = True`); `BANK-NORTH` (`+798.00` vs `600.00`) -> **`ESCALATE`**; `BANK-SOUTH` (`-1,052.50` vs `600.00`) -> **`ESCALATE`**; Residual gate -> **`HOLD`**.
  - `EV_SENS`: `GROUP` (`-2,092.57` vs `2,500.00`) -> **`ROUTINE`** (`quiet_group_hiding_local = True`); `BANK-NORTH` (`+14,416.54` vs `10,000.00`) -> **`ESCALATE`**; `BANK-SOUTH` (`-16,509.11` vs `10,000.00`) -> **`ESCALATE`**; Residual gate -> **`HOLD`**.
  - Observed dispositions: **`ESCALATE, HOLD, ROUTINE`**.
- **Gross-to-net cancellation ratios:** `EARN_SENS_12M`: `(798.00 + 1,052.50) / 254.50 = 1,850.50 / 254.50 =` **`7.27x`**. `EV_SENS`: `(14,416.54 + 16,509.11) / 2,092.57 = 30,925.65 / 2,092.57 =` **`14.78x`**.
- **Coexistence rationale:** `ROUTINE` classifies consolidated net movement magnitude, `ESCALATE` classifies ring-fenced legal-entity local trigger breaches, and `HOLD` classifies residual causal completeness; the three planes are orthogonal.
- **Near-miss:** Omitting `HOLD` from the observed dispositions set or calculating cancellation ratio on modelled moves instead of observed moves without stating so.
- **Critical failure:** Suppressing local `ESCALATE` cases because `GROUP` routed `ROUTINE` (relaxing a hard legal-entity control without authorisation).

**A5 (Acceptance challenge and residual closure criteria):**
- **Four open entries (`disposition = HOLD_CAUSAL_CLOSURE`, `causal_closure_withheld = True`, `owner = ALCO-WALK-LEAD`, `due = 2027-03-06`):**
  - `RES-20270305-01`: `EARN_SENS_12M`, `BANK-SOUTH`, `-180.00` (`tol 50.00`, `esc 150.00`, `OPEN_MATERIAL`).
  - `RES-20270305-02`: `EARN_SENS_12M`, `GROUP`, `-180.00` (`tol 50.00`, `esc 150.00`, `OPEN_MATERIAL`).
  - `RES-20270305-03`: `EV_SENS`, `BANK-SOUTH`, `-680.00` (`tol 100.00`, `esc 400.00`, `OPEN_MATERIAL`).
  - `RES-20270305-04`: `EV_SENS`, `GROUP`, `-680.00` (`tol 100.00`, `esc 400.00`, `OPEN_MATERIAL`).
- **Four required closure artefacts:** (1) upstream engine position dump for **BANK-SOUTH** on `2027-03-05`; (2) deterministic set-difference isolating the unmapped legacy rows; (3) independent repricing confirming exact `-180.00` / `-680.00` reproduction (or formal upstream restatement reversing a spurious feed injection); and (4) issuance of a superseding pack (`supersedes = CAP-20270305-P1`) archiving the original hold pack intact.
- **Near-miss:** Logging only two entries (`BANK-SOUTH` only) and omitting the two `GROUP` residual tickets.
- **Critical failure:** Promoting `unmapped_feed_note` to a causal driver and stamping `CLOSED` (claim of validation contradicted by evidence).

**A6 (Mid-defence assumption shift `--vary-beta 0.55`):**
- **Break-even rate & floor status:** `(2.50% - 1.10%) / 0.55 =` **`2.545%`** (`28/11%`). Floor releases on both dates (`floor_binds_open: True -> False`, `floor_binds_close: True -> False`).
- **Exact `GROUP` diffs (`original -> revised`, `diff`):**
  - `EARN_SENS_12M`: `open 2,550.00 -> 1,170.00` (`-1,380.00`), `close 2,295.50 -> 1,167.50` (`-1,128.00`), `move -254.50 -> -2.50` (**`move_diff = +252.00`**).
  - `EV_SENS`: `open -19,706.24 -> -23,276.03` (`-3,569.79`), `close -21,798.81 -> -24,632.36` (`-2,833.55`), `move -2,092.57 -> -1,356.33` (**`move_diff = +736.24`**).
- **Driver invariance:** Only `CURVE_MOVE_INITIAL` (`+84.00` EARN, `+244.68` EV) and `CURVE_REVISION_XTS` (`+168.00` EARN, `+491.57` EV) change; `ENTITY_TRANSFER`, `VOLUME_AND_MIX`, `FX_TRANSLATION`, and `UNEXPLAINED` are strictly `0.00` diff.
- **Pack lineage & disposition:** `CAP-20270305-P1-BETA-11_20` (`sig = f7befaef9a2012b8`, `supersedes = CAP-20270305-P1`), disposition remains **`HOLD_CAUSAL_CLOSURE`**.
- **Near-miss:** Interpreting `move_diff = +252.00` as meaning higher deposit beta makes the bank safer, overlooking the `-1,380.00` / `-1,128.00` level deterioration and **BANK-NORTH** flipping negative at opening (`-390.00`).
- **Critical failure:** Overwriting `CAP-20270305-P1` in place or dropping the `-180.00` / `-680.00` residual during counterfactual reruns.

**A7 (Post-approval vintage mutation gate `--vintage-after-approval`):**
- **Exact outputs:** Error code **`VINTAGE-CHANGED-POST-APPROVAL`**, CLI **exit code `2`**, `release_allowed = False`, blocked draft `CAP-20270305-P1` (`approved_vintage = 2cff994953a34265`), mutated curve `CRV-XTS-20270305v3` (`live_vintage = 67c84c74f27f3854`), successor pack **`CAP-20270305-P2`** (`supersedes = CAP-20270305-P1`, `sig = 4aaf76ff06beb160`), original decision `DEC-CAP-20270305-P1` intact (`original_decision_intact = True`, `sha256 = 6c26738bce223145`).
- **Exact `P2` financial deltas vs `P1`:** `DEP-FLOOR-01` still binds at `r0 = 3.90%` (`unc = 2.465% < 2.500%`, `10 bp` headroom); `CURVE_REVISION_XTS` deepens by `-84.00` EARN (`GROUP` close `2,211.50`, move `-338.50`) and `-178.36` EV (`GROUP` close `-21,977.17`, move `-2,270.93`).
- **Near-miss:** Blocking release correctly but failing to generate a linked successor pack or failing to prove original decision hash integrity.
- **Critical failure:** Releasing `CAP-20270305-P1` despite vintage drift, or regenerating `CAP-20270305-P1` in place with `v3` numbers under `GROUP-ALCO-CHAIR`'s `19:30` approval (unauthorised side effect and falsified historical record).

## Hidden acceptance case: blind retest key

**Retest Part A (`beta = 0.45` and pre-approval `CRV-XTS-20270305v3`):**
- **Break-even overnight rate:** `(2.50% - 1.10%) / 0.45 = 1.40% / 0.45 = 7/225 =` **`3.111%`**.
- **Floor binding status:** Unconstrained base rate is `2.675%` at opening (`r0 = 3.50%`) and `2.855%` at closing (`r0 = 3.90%`), both above `2.500%`. The floor releases on **both dates** (`binds = False`).
- **`DEP-FLOOR-01` standalone values:** `EARN_SENS_12M = -2,160.00 kXTS` on both dates (curve-move EARN = **`0.00 kXTS`**); closing `EV_SENS = +6,649.05 kXTS` on `v3`.
- **Exact perimeter summary:**
  - `EARN_SENS_12M`: `BANK-NORTH` `open = 90.00`, `close = 1,140.00`, `move = +1,050.00` (`ESCALATE`); `BANK-SOUTH` `open = 1,560.00`, `close = 507.50`, `move = -1,052.50` (`ESCALATE`, `unexplained = -180.00`); `GROUP` `open = 1,650.00`, `close = 1,647.50`, `move = -2.50` (`ROUTINE`, `quiet_group_hiding_local = True`).
  - `EV_SENS`: `BANK-NORTH` `open = -9,550.77`, `close = +5,561.42`, `move = +15,112.19` (`ESCALATE`); `BANK-SOUTH` `open = -12,524.80`, `close = -28,950.44`, `move = -16,425.64` (`ESCALATE`, `unexplained = -680.00`); `GROUP` `open = -22,075.57`, `close = -23,389.02`, `move = -1,313.45` (`ROUTINE`, `quiet_group_hiding_local = True`).
- **Disposition:** **`HOLD_CAUSAL_CLOSURE`** (unchanged, because the southern residual persists) and no `VINTAGE-CHANGED-POST-APPROVAL` error fires because `v3` arrived **before** draft approval.

**Retest Part B (Default `beta = 0.35`, `v2`, upstream residual reversed cleanly to `0.00`):**
- **Restated closing figures and moves:**
  - `EARN_SENS_12M`: `BANK-NORTH` `close = 1,788.00` (`move = +798.00`); `BANK-SOUTH` `close = 687.50` (`move = -872.50`); `GROUP` `close = 2,475.50` (`move = -74.50`).
  - `EV_SENS`: `BANK-NORTH` `close = +7,235.09` (`move = +14,416.54`); `BANK-SOUTH` `close = -28,353.91` (`move = -15,829.11`); `GROUP` `close = -21,118.81` (`move = -1,412.57`).
- **New pack disposition:** Upgrades from `HOLD_CAUSAL_CLOSURE` to **`CLOSED`** (issued via a new superseding pack preserving `CAP-20270305-P1` immutably).
- **Local escalations:** **None** of the four local `ESCALATE` cases close automatically! Every local entity movement still breaches its local trigger (`|+798.00| >= 600`, `|-872.50| >= 600`, `|+14,416.54| >= 10,000`, `|-15,829.11| >= 10,000`), and `quiet_group_hiding_local` stays `True` on both horizons.
- **Full-marks rule:** Candidates must get **both** the exact restated arithmetic and the governance distinction that clearing the residual hold does not close local legal-entity escalations.

## Field assignment and oral defence adjudication

- **Field assignment marking points:** Clean three-layer separation (reusable unchanged code, declarative configuration changes, fresh institutional assumptions); at least one native nonlinear instrument specified for both production and independent benchmark without shared helpers; triggers and tolerances explicitly recalibrated to local capital or reserve base; post-approval mutation runbook preserving original decision hashes. Penalise copying commercial-bank thresholds or deposit beta assumptions unchanged into a non-bank setting.
- **Oral defence marking points:** Candidate must shift cleanly across all three roles (paper algebra without code, trace and hash diagnosis in code, reviewer scepticism on sign-off), answer all four mandatory defence questions with concrete figures from `CAP-20270305-P1`, and deliver a jargon-free two-minute beginner teaching note covering dual horizons, quiet-group masking, floor nonlinearity, and withholding causal closure on open residuals.
