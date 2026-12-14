# Part 3 examination: assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner packet (`manuscript/part3/part3_examination.md`) to preserve assessment integrity.

## Assessor key

**Task 1 (25 marks).** Rates are quarterly effective rates so quarterly income equals `balance × rate × fx`. Opening value: `200,000 × 0.030 × 1.00 = 6,000.00`; closing value: `240,000 × 0.036 × 0.90 = 7,776.00`; movement: **+1,776.00**. One-at-a-time effects: balance `+1,200`, rate `+1,200`, FX `−600`, summing to `+1,800` (remainder `−24`). Order-averaged (Shapley) allocations: balance **1,252**, rate **1,252**, FX **−728**, summing to **1,776** exactly. Ranges across the six orders: balance `1,080` to `1,440`, rate `1,080` to `1,440`, FX `−864` to `−600`. **Near-miss:** reporting OAT effects as the decomposition and calling `−24` an error, or checking rounded 4-decimal sums with a tolerance when exact fractions close with zero residual.

**Task 2 (20 marks).** For balance, subsets of `{rate, fx}` are `∅`, `{rate}`, `{fx}`, `{rate, fx}` with weights `1/3, 1/6, 1/6, 1/3` and marginals `1,200, 1,440, 1,080, 1,296`, yielding `400 + 240 + 180 + 432 = 1,252`. Same route gives `1,252` (rate) and `−728` (FX). Order enumeration reveals the path spread across committee orderings; subset weights require `2^n` evaluations and hide individual orders. Neither detects an error in the valuation kernel itself. **Near-miss:** equal `1/4` weights across subsets.

**Task 3 (20 marks).** Slopes at the opening state: balance `0.030`, rate `200,000`, FX `6,000`. Multiplied by moves `+40,000`, `+0.006`, `−0.10`, first-order effects are `+1,200`, `+1,200`, `−600`, total `+1,800`, error `−24` (`1.35%` of movement). Distinguish net cross-factor interaction from curvature:
- On `f(x, y, z) = x + y + z + xy − xz` moving from `(0, 0, 0)` to `(1, 1, 1)`, two non-zero cross-factor interactions (`+1` and `−1`) cancel, so OAT and first-order both total `3` even though interactions are non-zero.
- On `f(x) = x²` moving from `0` to `1`, there is zero cross-factor interaction (only one factor), yet the first-order slope at `0` gives `0` against a movement of `1` purely from own-factor curvature.
Teach net interaction separately from curvature! **Near-miss:** calling `−24` rounding error or claiming that exact OAT closure implies zero interactions.

**Task 4 (15 marks).** Group row: `U = 0`, `D = +4,000`, `T = −5,000`. Entity worsts: `P = −4,000`, `Q = −6,000`, `R = −8,000`, sum **−18,000**; group worst **−5,000** in `T`, diversification gap `+13,000`. Local cases (inclusive `>= 6,000`): `P` in `U` (`+9,000`), `Q` in `U` (`−6,000`), `Q` in `D` (`+7,000`), `R` in `T` (`−8,000`) — four cases. Offsetting pair: `P` and `Q` in `U` (net `+3,000`; `R` brings `U` to `0`). No group trigger fires (`max |group| = 5,000 < 6,000`), and suppressing a group alert must always preserve local cases. **Near-miss:** omitting `Q` in `U` (trigger is inclusive) or reporting `−18,000` as group worst.

**Task 5 (10 marks).** Recommend order-averaged attribution with OAT and residual printed alongside, full manifest, and explicit disclaimer that allocation is a policy rule rather than business causation. Name a concrete change condition (e.g., high factor count requiring seeded sampling with a stopping rule, non-fixed factor grouping, or a kink/floor invalidating linear slopes).

**Oral defence (10 marks).** Order averaging closes unconditionally because every complete order telescopes to the exact movement, and the average of identical totals equals that total. OAT and first-order close only when net interaction and curvature cancel or vanish. Cost is `2^n` cached states (versus `n + 1`) and sensitivity to factor grouping.

**Examiner changes — assessor reference outputs (withheld from learner packet):**
- **Change to a binding floor (`3.2%` quarterly effective floor, opening rate `3.0%` -> effective `3.2%`):**
  - Run `PYTHONPATH=src python3 -m irr_walk interactions data/part3_exam --game floored --orders --linear --oat --shapley`.
  - Opening value `200,000 × 0.032 × 1 = 6,400`, closing `7,776`, movement **+1,376**.
  - Opening slopes at the binding floor: balance slope `0.032` (`× 40,000 = +1,280`), **rate slope `0` below the floor** (`× 0.006 = 0`), FX slope `6,400` (`× −0.10 = −640`). First-order total `640`, error **+736** (`53.5%` of movement).
  - OAT effects: `+1,280`, `+800`, `−640`, total `1,440`, remainder `−64`.
  - Exact order-averaged (Shapley) fractions: balance `3,872/3` (`1,290.67`), rate `2,504/3` (`834.67`), FX `−2,248/3` (`−749.33`). Exact fractions sum to **1,376.00** (`4,128/3`); note that the three 2-decimal rounded displays sum to `1,290.67 + 834.67 − 749.33 = 1,376.01` (1-cent display rounding discrepancy).
  - **Near-miss:** applying the unfloored rate slope of `200,000` (giving `+1,200` on rate instead of `0`), or confusing the base-case FX slope `6,000` with a rate slope.
- **Change to the floor itself (opening rate `3.2%`, right at the `3.2%` floor):**
  - Run `PYTHONPATH=src python3 -m irr_walk interactions data/part3_exam --game on_floor --linear --shapley`.
  - Same opening value (`6,400`), same movement (`+1,376`), and **identical order-averaged allocations** (`3,872/3, 2,504/3, −2,248/3`), because Shapley uses function evaluations rather than local derivatives.
  - Right-hand directional first-order rate slope leaves the floor (`200,000`), yielding rate effect `+800` (total `1,440`, error `−64`), whereas a downward step gives slope `0`. At a kink, first-order sensitivity is undefined without a specified direction.
  - **Near-miss:** claiming the two floored cases have different Shapley allocations because the unfloored opening rates differ.
