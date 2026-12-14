# Chapter 25 assessor key: Desk adoption

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner exercises (`drafts/ch25/17.md`) to preserve assessment integrity.

## Verified repository key-answers output

~~~text
$ PYTHONPATH=src python3 labs/ch25_adoption.py key-answers
KEY ANSWERS (Chapter 25: Desk adoption)
  Q1 held-out honest cost/resolved pair: rules_only=43.45 XTS, statistical=45.71 XTS, assisted=48.82 XTS, manual=67.28 XTS
  Q2 reopened-denominator flattery (assisted): naive=32.64 vs honest=48.82 XTS (+16.19 XTS / 33.2% understatement); double-counted=42.01 XTS
  Q3 exact cost crossover (assisted vs rules_only): u* = 1/4 (25.00%) at 44.50 XTS/pair
  Q4 exact time crossover (assisted vs rules_only): u* = 7/20 (35.00%) at 22.00 min/pair (660 min/day)
  Q5 reviewer capacity walls (720 min/day, V=30): manual=0%, assisted=40.00% (2/5), statistical=42.86% (3/7), rules_only=45.00% (9/20)
  Q6 rollback & decommission discipline: rollback triggers above u=35% or reopen>15%; decommission of rules_only blocked (FALLBACK-RETENTION-REQUIRED)
~~~

## Grounded exercise answers

**G1 (Regime mix and identical denominators).** All four routes cover the exact `40` pairs `PAIR-001` through `PAIR-040` (`160` rows total): `24` `routine` (`60.0%`), `8` `material_clear` (`20.0%`), `5` `uncertain` (`12.5%`), and `3` `false_friend` (`7.5%`). Under `assisted`, `6` pairs reopen (`15.0%`): three `uncertain` pairs (`PAIR-006`, `PAIR-021`, `PAIR-035`) and all three `false_friend` pairs (`PAIR-011`, `PAIR-025`, `PAIR-038`). Of those six reopened pairs, three still finish unresolved (`correctly_resolved = N`): **`PAIR-011`**, **`PAIR-035`**, and **`PAIR-038`**, leaving `37/40` (`92.5%`) correctly resolved. Dropping `PAIR-011` and `PAIR-035` from `assisted` removes `70` reopened minutes and `2` unresolved failures, breaking set equality (`by_route[rt] != ref_pairs`) and contaminating the comparison against `rules_only`.
- **Near-miss:** Listing only the three unresolved pairs instead of all six reopened pairs, or forgetting `PAIR-025` (reopened across all four routes).
- **Critical failure:** Allowing asymmetric pair exclusion across routes ("dropping broken dates from `assisted` only").

**G2 (Seven-bucket build-up and exact Fraction costs).**
- **`rules_only` (`39` resolved):** Analyst-rate human minutes `510 + 110 + 50 + 50 = 720 min × 2.00 = 1,440.00 XTS`; senior escalation `47 × 3.50 = 164.50 XTS`; compute `80 × 0.25 = 20.00 XTS`; tool fees `40 × 1.75 = 70.00 XTS`. Total cost `1,694.50 XTS` (`3389/2`), divided by `39` = **`3389/78 = 43.45 XTS/pair`**. Total elapsed `80 + 767 + 219 = 1,066 min`, divided by `39` = **`1066/39 = 27.33 min/pair`**.
- **`assisted` (`37` resolved):** Analyst-rate human minutes `284 + 84 + 164 + 95 = 627 min × 2.00 = 1,254.00 XTS`; senior escalation `99 × 3.50 = 346.50 XTS`; compute `184 × 0.25 = 46.00 XTS`; tool fees `40 × 4.00 = 160.00 XTS`. Total cost `1,806.50 XTS` (`3613/2`), divided by `37` = **`3613/74 = 48.82 XTS/pair`**. Total elapsed `184 + 726 + 164 = 1,074 min`, divided by `37` = **`1074/37 = 29.03 min/pair`**.
- `rules_only` finishes `1.70 min/pair` faster end to end because its `2.92 min/pair` lower unattended batch runtime (`2.05` vs `4.97 min/pair`) outweighs `assisted`'s `1.19 min/pair` lower queue delay (`4.43` vs `5.62 min/pair`) while total human time per resolved pair ties (`19.67` vs `19.62`).
- **Near-miss:** Charging tool fees only on `correctly_resolved` (`37 × 4.00`) instead of all `40` attempted pairs (`40 × 4.00`), or pricing senior escalation at `2.00 XTS/min`.
- **Critical failure:** Adding unattended runtime into human labour minutes.

**G3 (Reopened-denominator flattery decomposition).** For `assisted`:
- (a) Naive: `1,305.50 / 40 = 2611/80 = 32.64 XTS/pair` (winner: `assisted`).
- (b) Double-counted: `1,806.50 / 43 = 3613/86 = 42.01 XTS/pair` (winner: `assisted`, ahead of `rules_only` at `42.36`).
- (c) Reopened-inclusive original denominator: `1,806.50 / 37 = 3613/74 = 48.82 XTS/pair` (winner flips to **`rules_only` at `43.45 XTS/pair`**).
- Exact flattery gap: `3613/74 - 2611/80 = 47913/2960 = +16.19 XTS/pair` (`47913/144520 = 33.2%` of full cost).
- Decomposition: **Numerator omission** (`+501.00 / 40 = +12.5250 XTS/pair`, **`77.4%`** of gap) plus **denominator yield loss** (`1,806.50/37 - 1,806.50/40 = +3.6618 XTS/pair`, **`22.6%`** of gap).
- **Near-miss:** Computing flattery percentage over naive cost (`16.19 / 32.64 = 49.6%`) instead of over true cost (`16.19 / 48.82 = 33.2%`) without stating the base explicitly.
- **Critical failure:** Retaining `43` as a valid denominator across `40` calendar pairs.

**G4 (Linear surge equations and exact pairwise crossovers).**
- `manual`: `M(u) = 26 + 20u`, `C(u) = 53.50 + 44.50u`.
- `rules_only`: `M(u) = 15 + 20u`, `C(u) = 33.75 + 43.00u`.
- `statistical`: `M(u) = 12 + 28u`, `C(u) = 29.50 + 60.50u`.
- `assisted`: `M(u) = 8 + 40u`, `C(u) = 22.50 + 88.00u`.
- Exact crossovers:
  - `assisted` vs `rules_only`: **`u*_cost = 1/4 (25.00%)`** at **`44.50 XTS/pair`** (`89/2`); **`u*_time = 7/20 (35.00%)`** at **`22.00 min/pair`** (`660 min/day`).
  - `assisted` vs `statistical`: **`u*_cost = 14/55 (25.45%)`** at **`44.90 XTS/pair`**; **`u*_time = 1/3 (33.33%)`** at **`21.33 min/pair`** (`640 min/day`).
  - `statistical` vs `rules_only`: **`u*_cost = 17/70 (24.29%)`** at **`44.19 XTS/pair`**; **`u*_time = 3/8 (37.50%)`** at **`22.50 min/pair`** (`675 min/day`).
- Strict cost dominance proof: `statistical` beats `rules_only` only for `u < 17/70` (`24.29%`), yet for all `u < 14/55` (`25.45%`), `assisted` beats `statistical`. Since `17/70 < 1/4 < 14/55`, at every `u in [0, 1]` either `assisted` (for `u <= 1/4`) or `rules_only` (for `u >= 1/4`) is strictly cheaper than `statistical`.
- **Near-miss:** Rounding `14/55` or `17/70` prematurely and losing exact tie verification.
- **Critical failure:** Confusing the cost crossover (`25%`) with the time crossover (`35%`).

**G5 (Reviewer capacity walls and 45% stress-day backlog).** Capacity budget `720 / 30 = 24.0 min/pair`:
- `manual`: `(24 - 26)/20 = -1/10` -> clamped to **`0.00%`** (`over_at_u0 = True`).
- `assisted`: `(24 - 8)/40 = 2/5` = **`40.00%`**.
- `statistical`: `(24 - 12)/28 = 3/7` = **`42.86%`**.
- `rules_only`: `(24 - 15)/20 = 9/20` = **`45.00%`**.
- At `u = 0.45`:
  - `manual`: `1,050 min/day`, `145.8%`, `3` reviewers, `330m` backlog, `165.0m` avg delay.
  - `rules_only`: **`720 min/day`**, **`100.0%`**, **`2` reviewers (`extra=False`)**, **`0m` backlog**, **`0.0m` avg delay**.
  - `statistical`: `738 min/day`, `102.5%`, `3` reviewers, `18m` backlog, `9.0m` avg delay.
  - `assisted`: `780 min/day`, `108.3%`, `3` reviewers, `60m` backlog, `30.0m` avg delay.
- Switching savings (`assisted` -> `rules_only`): at `u = 45%`, saves **`60 min/day`** and **`270.00 XTS/day`** (and avoids 3rd reviewer); at `u = 60%`, saves **`150 min/day`** and **`472.50 XTS/day`**.
- **Near-miss:** Reporting fractional reviewers (`2.17`) instead of integer `ceil(780/360) = 3`.
- **Critical failure:** Treating `backlog` as `avg_q_delay` without dividing by `2`, or claiming `assisted` fits inside `720 min` at `u = 45%`.

## Applied exercise answers

**A1 (Tariff sensitivity and zero-tool-fee test).**
- (a) `sr = 5.00`: `C_rules = 35.25 + 46.00u`, `C_assisted = 24.00 + 95.50u` -> `u*_cost = 11.25 / 49.50 = 5/22 = 22.73%` at `45.70 XTS/pair`.
- (b) `an = 3.00`: `C_rules = 47.75 + 61.00u`, `C_assisted = 29.50 + 123.00u` -> `u*_cost = 18.25 / 62.00 = 73/248 = 29.44%` at `65.71 XTS/pair`.
- (c) `tool_a = 0.00`: `C_assisted = 18.50 + 88.00u`, `C_rules = 33.75 + 43.00u` -> `u*_cost = 15.25 / 45.00 = 61/180 = 33.89%` at `48.32 XTS/pair`.
- Even at zero software fee, `u*_cost` (`33.89%`) remains strictly below `u*_time` (`35.00%`) because `assisted` still pays extra compute (`4–6` vs `2` min) and `+3` extra uncertain senior escalation minutes (`6` vs `3` at `3.50 XTS/min`).
- **Near-miss:** Changing `tool_r` to `0.00` as well when the prompt specified changing only `tool_a`.

**A2 (SLA queue-delay penalty).** Adding `queue_delay_min * r_delay / correctly_resolved`:
- At `0.50 XTS/min`: `rules_only = 46.26`, `statistical = 48.28`, `assisted = 51.04`, `manual = 75.97` (`rules_only` wins by `4.78 XTS/pair`).
- At `1.00 XTS/min`: `rules_only = 49.06`, `statistical = 50.84`, `assisted = 53.26`, `manual = 84.67` (`rules_only` still wins by `4.20 XTS/pair`). `assisted` does not overtake `rules_only` because its `1.19 min/pair` queue lead saves only `1.19 XTS/pair` against a `5.38 XTS/pair` starting deficit.

**A3 (Lifecycle gate adjudication).**
1. `SHADOW_TO_PILOT` -> **`HOLD_IN_SHADOW`** (`passed=False`; failed: `reopened_rate 11.0% > 10.0%`).
2. `PILOT_TO_RELEASE` -> **`BLOCK_RELEASE`** (`passed=False`; failed: `honest_net_savings_xts_per_pair -1.20 <= 0`).
3. `ROLLBACK_TRIGGER` -> **`ROLLBACK_TO_RULES_ONLY`** (`passed=False`, `rollback_triggered=True`; failed: `assistant_error_rate 6.0% > 5.0%`).
4. `DECOMMISSION_GATE` -> **`BLOCK_DECOMMISSION`** (`passed=False`; failed: `FALLBACK-RETENTION-REQUIRED: cannot decommission mandatory deterministic fallback route 'rules_only'`).
- **Critical failure:** Approving scenario 4 because `120 >= 60` clean days passed.

**A4 (Volume shift `V = 36`, cap `20.0 min/pair`).**
- `rules_only` (`15 + 20u = 20`): **`u_cap = 5/20 = 1/4 = 25.00%`**.
- `statistical` (`12 + 28u = 20`): **`u_cap = 8/28 = 2/7 = 28.57%`**.
- `assisted` (`8 + 40u = 20`): **`u_cap = 12/40 = 3/10 = 30.00%`**.
- Relative wall ranking inverts because `20.0 min/pair` sits below the `22.0 min/pair` time crossover (`u*_time = 35%`), so both routes hit capacity in the zone where `assisted` still uses fewer minutes. However, all three routes breach capacity well before a `35%–45%` stress day, proving the desk is structurally understaffed for `36` pairs/day and must add reviewer capacity or shorten non-review overhead before selecting a route.

**A5 (Imperfect pair-level pre-router).** With `alpha = 0.10`, `lambda = 0.30`:
- Clear cost: `0.90 × 22.50 + 0.10 × 33.75 = 23.625 XTS/pair` (`189/8`).
- Uncertain cost: `0.70 × 76.75 + 0.30 × 110.50 = 86.875 XTS/pair` (`695/8`).
- At `u = 0.45`: `0.55 × 23.625 + 0.45 × 86.875 = 12.99375 + 39.09375 = 52.0875 XTS/pair` (`52.09 XTS/pair`), beating static `rules_only` (`53.10 XTS/pair`) by `1.01 XTS/pair`.
- Break-even `lambda` at `u = 0.45`, `alpha = 0.10`: set `0.55 × 23.625 + 0.45 × (76.75 + 33.75 * lambda) = 53.10` -> `12.99375 + 34.5375 + 15.1875 * lambda = 53.10` -> `15.1875 * lambda = 5.56875` -> **`lambda = 5.56875 / 15.1875 = 11/30 = 36.67%`**. Any leak rate above `36.67%` makes imperfect Policy C costlier than static `rules_only` at `u = 45%`.

**A6 (Mutual building society sizing, `V = 10`, `2,500` pairs/yr).**
- At `u = 15%`: `manual = 60.18 × 2,500 = 150,450 XTS/yr` (and breaches `240m/day` at `290m/day`); `rules_only = (40.20 + 2.00) × 2,500 = 105,500 XTS/yr` (`180m/day`, `75%` util); `assisted = (35.70 + 20.00) × 2,500 = 139,250 XTS/yr` (`140m/day`).
- At `u = 45%`: `manual = 73.53 × 2,500 = 183,825 XTS/yr` (`350m/day`); `rules_only = (53.10 + 2.00) × 2,500 = 137,750 XTS/yr` (`240m/day`, zero backlog); `assisted = (62.10 + 20.00) × 2,500 = 205,250 XTS/yr` (`260m/day`, over capacity).
- Recommendation: adopt **static `rules_only` 100% of days**, retire `manual` spreadsheets immediately after `60` clean days, and decline `assisted` because amortised governance overhead (`+20.00 XTS/pair`) plus single-manager reopening interruptions outweigh calm-day touch savings at `10` pairs/day.

## Field assignment and oral defence adjudication

- **Field assignment marking points:** Identical paired dates across routes; clean seven-bucket separation (unattended runtime excluded from human capacity); five-day reopen attribution window with mandatory `pair_id` foreign key; explicit flattery delta; integer reviewer capacity walls; reproducible exact rational script. Penalise heavily if reopened tickets are excluded, double-counted, or if `rules_only` is slated for retirement.
- **Oral defence marking points:** Must hit four exact anchors in under two minutes: (1) `32.64` -> `48.82 XTS/pair` (`+16.19 XTS` / `33.2%`) comes from restoring `501.00 XTS` (`+12.53`) of reopened rework/escalation and charging the `37/40` yield denominator (`+3.66`), flipping the winner to `rules_only` (`43.45`); (2) cost crosses at `u*_cost = 25.00%` (`44.50 XTS`) and automated triage literally **increases human desk work above `u*_time = 35.00%`** (`22.00 min/pair`); (3) on a `45%` stress day `assisted` breaks the `720`-minute ceiling (`780m`, 3rd reviewer) while `rules_only` finishes cleanly at `720m`; (4) `rules_only` is protected permanently by `FALLBACK-RETENTION-REQUIRED` so stress days and vendor outages never halt the close.

## Hidden acceptance case: blind retest worked solution

- **Held-out remediation (`PAIR-011` and `PAIR-025` reopened minutes = `0`, `PAIR-011` now `correctly_resolved = Y`):**
  - Each remediated false-friend reopening saves `22 × 2.00 + 10 × 3.50 + 8 × 2.00 = 95.00 XTS` (`40` human minutes), so removing both saves **`190.00 XTS`** and `80` human minutes.
  - New `assisted` total cost = `1,806.50 - 190.00 = 1,616.50 XTS` (`3233/2`); new `correctly_resolved = 38/40` (since `PAIR-035` and `PAIR-038` remain `N`).
  - New `assisted` reopened-inclusive unit cost = **`1,616.50 / 38 = 3233/76 = 42.54 XTS/pair`**, which **legitimately overtakes `rules_only` (`43.45 XTS/pair`) by `0.91 XTS/pair`** under full original-denominator accounting! (Note: if `PAIR-035` were also resolved, `39` would yield `41.45 XTS/pair`; candidates must note carefully that only `PAIR-011` flipped, giving denominator `38`!)
- **Updated crossovers (`sr = 4.50 XTS/min`, `V = 32` pairs/day):**
  - `u*_time` is **tariff- and volume-invariant**: stays **`7/20 = 35.00%`** at `22.00 min/pair` (`704 min/day` at `V = 32`).
  - `u*_cost` with `sr = 4.50`: `C_rules(u) = 34.75 + 45.00u`, `C_assisted(u) = 23.50 + 93.00u` -> `u*_cost = (34.75 - 23.50) / (93.00 - 45.00) = 11.25 / 48.00 = 15/64 = 23.44%` at `45.30 XTS/pair` (`2899/64`).
- **Updated capacity walls (`V = 32`, `720 / 32 = 22.5 min/pair`):**
  - `manual`: **`0.00%`** (`26 > 22.5`).
  - `assisted` (`8 + 40u = 22.5`): `u_cap = 14.5 / 40 = 29/80 = 36.25%`.
  - `rules_only` (`15 + 20u = 22.5`): `u_cap = 7.5 / 20 = 3/8 = 37.50%`.
  - `statistical` (`12 + 28u = 22.5`): `u_cap = 10.5 / 28 = 3/8 = 37.50%` (exact tie with `rules_only`!).
- **Fallback retention verdict:** **`FALLBACK-RETENTION-REQUIRED` DOES NOT CHANGE.** Even though remediated `assisted` now wins the held-out corpus (`42.54` vs `43.45 XTS/pair`), `assisted` still crosses `rules_only` on cost at `23.44%`, still increases human work above `35.00%`, and still hits its capacity wall first (`36.25%` vs `37.50%`), so `rules_only` remains a mandatory protected fallback forever.
- **Critical failure on blind retest:** Recommending decommissioning `rules_only` because `assisted` won the remediated baseline corpus, or using `39` instead of `38` as the denominator when only `PAIR-011` flipped to `Y`.
