# The Interest Rate Risk Movement Analysis Handbook: Table of Contents and Chapter Ledger

Antigravity · Subject-matter expert edition · Book 01 · **Rajesh Ranjan Mahapatra** · AI Practitioner Playbooks series.

Source of truth: docs/commission-brief.md (verbatim, 594 lines). Titles, summaries, depth sequences, work products and acceptance challenges below are copied from the brief. Owner roles, dependencies, per-chapter budgets and teaching locations are authoring decisions; the brief allows budgets to be redistributed within a part.

**Reader outcome.** Explain what changed in earnings exposure and economic value between two reporting dates, down to the unexplained remainder.

**Word rule.** At least 750,000 substantive main-body words, measured by tools/wordcount.py (two independent methods). Part budgets 100,000 / 120,000 / 145,000 / 145,000 / 125,000 / 115,000. Sections of roughly 1,500–3,500 words with natural stopping points; roughly eight to twelve study sessions in a long chapter.

## Part 1. Understanding a movement (budget 100,000 words)

**Labs in this part.** Worked lab: opening walk and starter.py (Ch1, Ch4). Guided repair: pencil bridge with two cancelling wrong drivers, steps removed (Ch4). Independent build: cutoff calendar with holiday gap (Ch5).

**Examination.** After Chapters 1–5: explain the desk decision to a new joiner using a hand trace; examiner changes the date, sign or party from whose perspective the event is recorded; evidence: correct drawing, glossary in the learner's own words, arithmetic or event sequence, named owner and one limitation.

### Chapter 1. A deposit funds a loan

- **Summary.** Draw who pays whom, when each rate resets, and why a desk asks what moved overnight.
- **Depth sequence.** Follow £100 of funding through deposit liability, reserve asset and loan origination. Distinguish the bank's perspective from the depositor's. Show why the principal is excluded from the interest margin.
- **Work product.** Cash-flow sketch. **Acceptance challenge.** Reverse the deposit arrow and identify whose income was misstated.
- **Owner role.** ALM analyst (desk). **Budget.** 20,000 words. **Depends on.** none.
- **Also carries.** Also carries the book's opening exercise (+12 to +9; position -5, curve +2; close +8.6, unexplained -0.4), starter.py, the first one-loan/one-deposit pass at both measures, the first look at Investigation 1 and the perfect-bridge thought experiment, the minimum working records and the reference workflow, and the first daily dual-metric investigation pack.
- **Status.** Written (Session 2); see ledger.

### Chapter 2. Two clocks for rates

- **Summary.** Price one short earnings horizon and discount a longer stream. Predict when the measures can disagree in sign.
- **Depth sequence.** Build two actual cash-flow calendars for a fixed-rate loan and overnight funding. Slide the reporting horizon past the reset. Identify which flows enter earnings and which survive into the value calculation.
- **Work product.** Two-horizon worksheet. **Acceptance challenge.** Show an economic-value movement in a period with unchanged contractual interest.
- **Owner role.** ALM analyst / valuation analyst. **Budget.** 20,000 words. **Depends on.** Ch1.
- **Status.** Written (Session 3): manuscript/part1/ch02_two_clocks.md; see Chapter 2 section ledger. Acceptance challenge met twice (time alone; steepened curve with overnight unchanged) in Section 2.9, plus a third route through the mutual's reset pass-through in Section 2.10.

### Chapter 3. Read a daily risk sheet

- **Summary.** Annotate the entity, currency, scenario, time, model and reference case on one row.
- **Depth sequence.** Convert 0.0025, 0.25 percentage points and 25 basis points. Reconstruct the difference between shock-minus-base and an adverse loss measure. Recover the raw sign from an executive report.
- **Work product.** Annotated metric card. **Acceptance challenge.** Reject a comparison between local-currency and translated cells.
- **Owner role.** Risk reporting analyst. **Budget.** 20,000 words. **Depends on.** Ch1, Ch2.
- **Also carries.** Expert case conference first calculation (Monday 102/109, Tuesday 110/115).
- **Status.** Written (Session 4): manuscript/part1/ch03_daily_risk_sheet.md; see the Chapter 3 section ledger. Acceptance challenge met in Section 3.9 (local against translated rejected; spot-translated pair at two rates rejected and bridged).

### Chapter 4. What counts as a walk

- **Summary.** Reproduce the opening exercise by hand. Locate the evidence hole where a residual remains.
- **Depth sequence.** Label opening, close, comparable cohort and restatement. Partition a tiny ledger by driver ownership. Find two wrong drivers whose errors cancel in a perfectly closing bridge.
- **Work product.** Pencil bridge. **Acceptance challenge.** Generate precisely −0.4 of unallocated change in the opening example.
- **Owner role.** Walk author (ALM analyst). **Budget.** 20,000 words. **Depends on.** Ch1, Ch3.
- **Status.** Written (Session 5): manuscript/part1/ch04_what_counts_as_a_walk.md; see the Chapter 4 section ledger. Acceptance challenge met in Section 4.6 (unallocated −0.4 located on L04 −0.25 and L05 −0.15 between the end of the substitution chain and the reissued close).

### Chapter 5. The close calendar

- **Summary.** Build a timeline for preliminary, official and restated snapshots, including a holiday gap.
- **Depth sequence.** Construct business-date and knowledge-date axes. Compare prior-official with latest-restated opening. Defend which version answers the historical committee's question.
- **Work product.** Cutoff calendar. **Acceptance challenge.** Friday to Monday must honour business dates and late adjustments.
- **Owner role.** Run controller. **Budget.** 20,000 words. **Depends on.** Ch1, Ch4.
- **Also carries.** Thought experiment: the wrong clock (first pass).
- **Status.** Written (Session 5): manuscript/part1/ch05_close_calendar.md; see the Chapter 5 section ledger. Acceptance challenge met in Section 5.6 (Friday 11 to Monday 14 December honours CAL-XTS business dates; late ADJ-1211-01 restates Friday by −0.3; ADJ-1213-01 rolls to Monday in time). Wrong clock first pass in Section 5.10. Part 1 examination: manuscript/part1/part1_examination.md (excluded from count).

## Part 2. Building the two measures (budget 120,000 words)

**Labs in this part.** Worked lab: cash-flow tape and PV schedule with independent oracle (Ch6, Ch10). Guided repair: curve interpolation defect at an off-grid reset (Ch7). Independent build: Investigation 2, deposit beta in a non-parallel shock (Ch8, Ch10).

**Examination.** After Chapters 6–10: rebuild a small case from its raw inputs; examiner replaces one field with an ambiguous label, a late observation or a missing unit; evidence: explicit data contract, preserved exceptions and reconciliation to a separately calculated result. **Status.** Written Session 8: manuscript/part2/part2_examination.md (excluded from the word count), fixtures in data/ch10/exam, test tests/test_part2_examination.py.

### Chapter 6. Positions and cash flows

- **Summary.** Create loan, deposit and hedge schedules with stable keys through partial maturities.
- **Depth sequence.** Amortise one loan. Derive opening principal plus draws less scheduled principal less prepayments. Move a maturity across a weekend and trace the accrual and reporting consequences.
- **Work product.** Cash-flow tape. **Acceptance challenge.** Prove that redemption and removal of a position cannot both count as runoff.
- **Owner role.** Balance-sheet data analyst. **Budget.** 24,000 words. **Depends on.** Ch2, Ch5.
- **Status.** Written Session 6: manuscript/part2/ch06_positions_and_cash_flows.md, Method A 25,934 / Method B 25,541 (budget met).

### Chapter 7. Curves and scenarios

- **Summary.** Build a tiny rate grid and trace a parallel move versus a twist; specify interpolation and units.
- **Depth sequence.** Derive zero factors from two simple instruments and an implied forward from their ratio. Compare interpolating zero rates with interpolating log discounts at an off-grid reset.
- **Work product.** Curve diff. **Acceptance challenge.** Find a significant short-end move under a nearly unchanged average curve.
- **Owner role.** Market data owner. **Budget.** 24,000 words. **Depends on.** Ch2, Ch3.
- **Status.** Written Session 6: manuscript/part2/ch07_curves_and_scenarios.md, Method A 25,256 / Method B 25,127 (budget met).

### Chapter 8. Behavioural assumptions

- **Summary.** Change deposit pass-through and prepayment separately while fixing the portfolio.
- **Depth sequence.** Define deposit beta as a rate change ratio over a specified window. Contrast lag with partial pass-through. Show how mix migration can mimic repricing within a segment.
- **Work product.** Parameter lineage. **Acceptance challenge.** Identify the first output affected when the new beta takes effect a day late.
- **Owner role.** Behavioural model owner. **Budget.** 24,000 words. **Depends on.** Ch6, Ch7.
- **Also carries.** Investigation 2 (part); research lead: BIS QR 2023 on EME bank pass-through.
- **Status.** Written Session 7: manuscript/part2/ch08_behavioural_assumptions.md, Method A 25,355 / Method B 25,102 (budget met). Acceptance challenge met in Section 8.13 (new beta effective a day late: first affected output is the resolved parameter node of the 1 Feb 2027 run, then the rate paths, interest, published sensitivity and walk line; see ledger). Investigation 2 first half in 8.16.

### Chapter 9. The earnings exposure engine

- **Summary.** Recalculate base and shock income on identical positions and isolate timing effects.
- **Depth sequence.** Distinguish contractual spread, reference-rate fixing and internal funds-transfer price. Trace both sides of an internal transfer. Show the conditions for cancellation at group level.
- **Work product.** Scenario pairs. **Acceptance challenge.** With identical base and shock paths verify zero incremental earnings exposure.
- **Owner role.** Earnings risk owner. **Budget.** 24,000 words. **Depends on.** Ch6, Ch7, Ch8.
- **Also carries.** Expert case conference formal model m(x)=NII_shock(x)−NII_base(x).
- **Status.** Written Session 7: manuscript/part2/ch09_earnings_exposure_engine.md, Method A 24,729 / Method B 24,378 (budget met). Acceptance challenge met in Section 9.5 (identical base and shock paths give zero on every line); formal model m(x)=NII_shock(x)-NII_base(x) as EARN_SENS_12M in 9.13; expert case conference residual in 9.14.

### Chapter 10. Economic value sensitivity

- **Summary.** Reprice discounted asset and liability cash flows; compare static and behaviour-dependent cash flows.
- **Depth sequence.** Compute value as discounted receipts less payments on the same horizon convention. Reprice after a discount-only bump and then a cash-flow change. Explain the different questions.
- **Work product.** PV schedule. **Acceptance challenge.** Use an instrument paying after the earnings horizon to test sensitivity separation.
- **Owner role.** Value risk owner. **Budget.** 24,000 words. **Depends on.** Ch6, Ch7, Ch8, Ch9.
- **Also carries.** Investigation 2 (completion); why a generic regulatory EVE cannot certify an internal value sensitivity.
- **Status.** Written Session 8: manuscript/part2/ch10_economic_value_sensitivity.md, Method A 25,672 / Method B 25,308 (budget met; see the Chapter 10 section ledger). Acceptance challenge met in Sections 10.6 and 10.7 (the note NT-0006 pays only after the earnings horizon: earnings sensitivity +0.00 against a value sensitivity of -25,189.33). Investigation 2 completed in 10.15; why a generic externally prescribed value measure cannot certify an internal value sensitivity in 10.16. Part 2 examination written in manuscript/part2/part2_examination.md.

## Part 3. Attributing change (budget 145,000 words)

**Labs in this part.** Worked lab: Investigation 1 in full and the advanced executable case (Ch14). Guided repair: counterfactual manifest with a hash mismatch (Ch13). Independent build: Investigation 3, new portfolio key and duplicate mapping (Ch11).

**Examination.** After Chapters 11–15: implement the mechanism and assess an alternative; examiner moves the example to a boundary where the simple approximation fails; evidence: tested code, independent oracle, error analysis and a reasoned choice of method.

### Chapter 11. Snapshot lineage

- **Summary.** Join prior and current business dates by comparable keys. Audit newly added and removed positions.
- **Depth sequence.** Link a refinanced facility through a successor table. Test split and merged IDs. Show why an inner join understates inception and runoff and why full joins still need uniqueness checks.
- **Work product.** Comparable-population reconciliation. **Acceptance challenge.** Retain entrants even when no prior-day key exists.
- **Owner role.** Data engineer. **Budget.** 29,000 words. **Depends on.** Ch6.
- **Also carries.** Investigation 3.
- **Status.** Written Session 8: manuscript/part3/ch11_snapshot_lineage.md, Method A 31,219 / Method B 30,867 (budget met; see the Chapter 11 section ledger). Acceptance challenge (retain entrants with no prior-day key) in 11.13; Investigation 3 (new portfolio key and duplicate mapping) in 11.16 and 11.17; work product comparable-population reconciliation in 11.14.

### Chapter 12. Exact bridge arithmetic

- **Summary.** Compute additions, runoff, market, assumptions, mapping and residual with signed contributions.
- **Depth sequence.** Build a five-step substitution bridge with frozen positions, curves, FX, assumptions and method. Check telescoping at raw precision. Isolate interactions before choosing display categories.
- **Work product.** Driver ledger. **Acceptance challenge.** Enforce closing-minus-opening equality at unrounded grain.
- **Owner role.** Quant analyst. **Budget.** 29,000 words. **Depends on.** Ch4, Ch9, Ch10, Ch11.
- **Also carries.** Expert case conference: derivation of telescoping and raw residual; research lead: Flaig and Junike 2023.
- **Status.** Written Sessions 8-9: manuscript/part3/ch12_exact_bridge_arithmetic.md, Method A 31,855 / Method B 31,566 (budget met; see the Chapter 12 section ledger). Acceptance challenge (closing minus opening equality at unrounded grain; raw residual exactly zero in all 120 orders) in Sections 12.10 and 12.11; the expert case conference on telescoping in 12.14 and 12.15 (research lead in 12.15: Flaig and Junike, arXiv:2309.07667 v4, opened 13 December 2026, journal version not opened; see E-06). Code: src/irr_walk/bridge.py, tools/derive_ch12_oracle.py --check, labs/ch12_bridge.py.

### Chapter 13. Counterfactual reruns

- **Summary.** Hold all but one factor fixed; explain the difference between a hypothetical driver and an observed input.
- **Depth sequence.** Distinguish impossible hybrid runs from valid interventions. Design a compatible rerun when the old model cannot read the new field. Record the resulting unidentified component.
- **Work product.** Counterfactual manifest. **Acceptance challenge.** Swap only curve version and check every other input hash.
- **Owner role.** Platform engineer. **Budget.** 29,000 words. **Depends on.** Ch12.
- **Status.** Written Session 9: manuscript/part3/ch13_counterfactual_reruns.md, Method A 32,297 / Method B 32,128 (budget met; see the Chapter 13 section ledger). Acceptance challenge (swap only the curve version and check every other input hash) in 13.12, with the deliberate failure in 13.13; guided repair (manifest hash mismatch on the FX slot) in 13.16 and 13.17; impossible hybrids in 13.6 and 13.7, compatible rerun through adapter ADP-S2-TO-S1 in 13.8, unidentified component UNIDENTIFIED-001 in 13.10 and 13.11; hooks: Ch8 register PRM-BETA-IA v1/v2 in 13.14, Ch11 successor table known-at cut-off in 13.15. Code: src/irr_walk/counterfactual.py, tools/derive_ch13_oracle.py --check, labs/ch13_counterfactual.py.

### Chapter 14. Interactions and ordering

- **Summary.** Compare forward and reverse substitution, and a Shapley-style average on a tiny fixture.
- **Depth sequence.** Enumerate all six orders of three factors and average marginal contributions. Compare with a single fixed order. Explain symmetry, computational cost and why attribution still depends on the chosen factors.
- **Work product.** Interaction table. **Acceptance challenge.** Verify exact agreement of order-averaged allocations with the observed total.
- **Owner role.** Quant analyst. **Budget.** 29,000 words. **Depends on.** Ch12, Ch13.
- **Also carries.** Investigation 1 (full); advanced executable case (balance, rate, FX); research practicum (sequential vs full revaluation vs sampled order average).
- **Status.** Written Session 10: manuscript/part3/ch14_interactions_and_ordering.md, Method A 31,872 / Method B 31,668 (budget met; see the Chapter 14 section ledger). Investigation 1 in full in 14.1-14.3; advanced executable case (balance 100 to 120, rate 4% to 5%, FX 1 to 1.10) in 14.4-14.6 and 14.12, teaching oracle and production-style solution in 14.5; acceptance challenge (exact agreement of the order-averaged allocations with the observed total) in 14.7; work product interaction table in 14.8; five-factor book (120 orders, 32 valuations) in 14.14; admissible orders and UNIDENTIFIED-001 in 14.15; research lead reopened (Flaig and Junike, E-06) in 14.16; research practicum in 14.19. Code: src/irr_walk/interactions.py, tools/derive_ch14_oracle.py --check, labs/ch14_interactions.py, data/ch14/games.json.

### Chapter 15. Aggregation traps

- **Summary.** Hide opposing subsidiary movements inside a flat group number, then reveal them with drill-down.
- **Depth sequence.** Create two sub-books whose worst shocks differ. Compare worst aggregate with sum of separate worsts. Identify a scenario switch that changes the headline even when one book is unchanged.
- **Work product.** Entity heat map. **Acceptance challenge.** Identify two offsetting exposures hidden in the consolidated result.
- **Owner role.** Group risk analyst. **Budget.** 29,000 words. **Depends on.** Ch12, Ch14.
- **Also carries.** Investigation 4 (first pass); thought experiment: the motionless group; hidden acceptance case pattern.
- **Status.** Written Session 10: manuscript/part3/ch15_aggregation_traps.md, Method A 33,049 / Method B 32,636 (budget met; see the Chapter 15 section ledger). Depth sequence 15.1-15.5 (worst of the sums -11,930.38 under SCN-PAR-UP-200 against sum of the separate worsts -37,221.21; scenario switch moves the headline to SCN-SHORT-UP-100 with BANK-SOUTH unchanged); work product entity heat map in 15.6; acceptance challenge (two offsetting exposures hidden in the consolidated result) in 15.8-15.9; Ch12 bridge by entity 15.10-15.11; motionless group 15.16; Investigation 4 first pass (twelve days, three routing policies) in 15.17; hidden acceptance case pattern 15.16-15.19. Code: src/irr_walk/aggregation.py, tools/derive_ch15_oracle.py --check, labs/ch15_aggregation.py, data/ch15. Part 3 examination: manuscript/part3/part3_examination.md (excluded; data/part3_exam, tools/derive_part3_exam_oracle.py --check, tests/test_part3_examination.py).

## Part 4. Investigating the daily close (budget 145,000 words)

**Labs in this part.** Worked lab: competing-cause workpaper with a frozen discriminating rerun (Ch18). Guided repair: restatement graph with a missing supersedes edge (Ch19). Independent build: typed issue queue with fingerprints (Ch20).

**Examination.** After Chapters 16–20: investigate a disputed outcome; examiner changes two interacting drivers and provides incomplete or conflicting evidence; evidence: competing hypotheses, a discriminating rerun, quantified residual and a defensible hold or disposition.

### Chapter 16. Baselines for anomaly detection

- **Summary.** Compare fixed materiality to robust rolling statistics; handle sparse segments and breaks in history.
- **Depth sequence.** Estimate a rolling median and median absolute deviation using prior comparable closes only. Handle zero dispersion, month-end seasonality and a genuinely new product without arbitrary infinite scores.
- **Work product.** Alert calibration chart. **Acceptance challenge.** Compare a rare correct signal with a frequent seasonal change.
- **Owner role.** Risk analytics lead. **Budget.** 29,000 words. **Depends on.** Ch5, Ch12.
- **Status.** Written Session 11: manuscript/part4/ch16_baselines_for_anomaly_detection.md, Method A 31,187 / Method B 30,885 (budget met; see the Chapter 16 section ledger). Prior comparable closes only, robust median and scaled MAD; zero dispersion, floors, month-end seasonality, sparse segments, structural breaks and the new product handled without infinite scores; work product alert calibration chart in 16.15; acceptance challenge (a rare correct signal against a frequent seasonal change) in 16.14. Conventions Z-20; engine src/irr_walk/baselines.py, data/ch16, tools/derive_ch16_oracle.py.

### Chapter 17. Desk triage

- **Summary.** Separate a large well-explained change from a small stale-data incident requiring escalation.
- **Depth sequence.** Build an event versus materiality matrix. Compare missed-large-move cost against investigation capacity. Show how a hard source-integrity condition overrides an otherwise low review priority.
- **Work product.** Triage log. **Acceptance challenge.** Route an untrustworthy small movement despite a low statistical score.
- **Owner role.** Desk lead. **Budget.** 29,000 words. **Depends on.** Ch16.
- **Status.** Written Session 11: manuscript/part4/ch17_desk_triage.md, Method A 33,072 / Method B 32,884 (budget met; see the Chapter 17 section ledger). Event versus materiality matrix in 17.5; hard source-integrity condition overriding a low priority in 17.7-17.10 (acceptance challenge: DEP-TERM +3,100.00, score +0.27, routed P1 BLOCKED because CRV-DEP is stale); missed-large-move cost against capacity in 17.11-17.14; work product triage log with hash chain in 17.15-17.17; research practicum 17.20. Conventions Z-21; engine src/irr_walk/triage.py, data/ch17, tools/derive_ch17_oracle.py.

### Chapter 18. Root-cause evidence

- **Summary.** Test two competing explanations by retrieving run manifests and replaying one controlled change.
- **Depth sequence.** Test curve update, deposit migration and code release as competing hypotheses. Specify the frozen rerun and the observable signature that could disprove each.
- **Work product.** Competing-cause workpaper. **Acceptance challenge.** State an observation that would falsify the preferred explanation.
- **Owner role.** Investigating analyst. **Budget.** 29,000 words. **Depends on.** Ch13, Ch17.
- **Also carries.** Expert case conference: competing explanation (deposit beta vs product migration).
- **Status.** Written Session 12: manuscript/part4/ch18_root_cause_evidence.md, Method A 33,127 / Method B 32,868 (budget met; see the Chapter 18 section ledger). Run manifests with four slots (POSITIONS, CURVES, BETA, CODE) compared by content hash 18.3-18.5; frozen rerun swapping exactly one slot and the refused reruns 18.6-18.7; curve update, deposit migration and code release (plus the behavioural register) as competing hypotheses with mechanism, signature and falsifier 18.8-18.10; all 24 orders 18.11 (case S-0129 -> S-0201, movement -408,388.13; H1 curve SUPPORTED 53.6%-63.7%, H2 migration SUPPORTED 41.8%-51.6%, H3 release OPPOSED, H4 register ELIMINATED); residual +118.40 18.13; acceptance challenge (falsifier of H1: the curve-only rerun explains less than half of the movement; not seen on the case, seen on the stale-curve pair) 18.14; work product competing-cause workpaper 18.15; worked lab 18.16; expert case conference (deposit beta vs product migration) 18.17. Conventions Z-22; engine src/irr_walk/rootcause.py, data/ch18, tools/derive_ch18_oracle.py.

### Chapter 19. Data revision and restatement

- **Summary.** Preserve original and revised packs and identify the consumer entitled to each.
- **Depth sequence.** Create a restatement directed graph with a supersedes edge and an immutable original. Follow a one-day correction into tomorrow's opening and determine the affected walk range.
- **Work product.** Restatement ledger. **Acceptance challenge.** Print both versions with the dates when each was available.
- **Owner role.** Run controller / data owner. **Budget.** 29,000 words. **Depends on.** Ch5, Ch11.
- **Also carries.** Thought experiment: the wrong clock (full); research lead: BCBS IRRBB Pillar 2 consultation (status to be checked).
- **Status.** Written Session 12: manuscript/part4/ch19_data_revision_and_restatement.md, Method A 33,053 / Method B 32,769 (budget met; see the Chapter 19 section ledger). Immutable versions with content hashes 19.2; restatement directed graph with supersedes and opens-from edges 19.3; heads as of a moment 19.4; ten validation codes 19.5; five consumer rules and the entitlement matrix 19.6-19.7; a one-day correction followed into tomorrow's opening (opening and closing of the 3rd up 106,600.00, movement unchanged) 19.8; affected walk range by traversal and anchors (2 walks prompt, 4 late) 19.9-19.12; acceptance challenge (both versions of PACK-2027-02-03 printed with produced and available dates) 19.13; work product restatement ledger with digest 19.14; notices 19.15; thought experiment the wrong clock (full) 19.16; guided repair of the missing supersedes edge 19.17; research lead (supervisory consultation on additional guidance, opened at source 13 December 2026: consultative, comments due 9 February 2027, not in force; see E-07) 19.19; practicum 19.20. Conventions Z-23; engine src/irr_walk/restatement.py, data/ch19, tools/derive_ch19_oracle.py.

### Chapter 20. A daily case engine

- **Summary.** Build a typed issue queue with identity, ownership, suppression expiry and human closure.
- **Depth sequence.** Define an issue fingerprint by comparable risk pair, perimeter and incident. Distinguish an ongoing unresolved case from a genuinely new occurrence after repair. Test owner absence.
- **Work product.** Issue state trace. **Acceptance challenge.** Repeat a delivered alert and confirm a single logical case.
- **Owner role.** Control engineer. **Budget.** 29,000 words. **Depends on.** Ch15, Ch17, Ch19.
- **Also carries.** Investigation 4 (routing scored at each level); hidden acceptance case.
- **Status.** Not started.

## Part 5. Producing defensible commentary (budget 125,000 words)

**Labs in this part.** Worked lab: five-document versioned corpus with lexical lookup and metadata filters (Ch21). Guided repair: commentary generator that invents a balancing hedge explanation (Ch22). Independent build: Investigation 5, narrative generator versus templated top-drivers baseline (Ch22–23).

**Examination.** After Chapters 21–25: operate an assisted process under pressure; examiner introduces a stale source, failed dependency, lost receipt or change of authority; evidence: reproducible trace, recovery, human decision record, cost and comparison with a deterministic baseline.

### Chapter 21. Evidence retrieval

- **Summary.** Grant access by entity. Reject a persuasive prior-day explanation with the wrong scenario.
- **Depth sequence.** Index methodology by effective date, product, metric and jurisdiction. Present a valid but inapplicable explanation. Require a structured mismatch and a targeted retrieval request.
- **Work product.** Evidence index. **Acceptance challenge.** Substitute the same product from another entity and require a mismatch.
- **Owner role.** AI practice lead / knowledge owner. **Budget.** 25,000 words. **Depends on.** Ch18, Ch20.
- **Also carries.** Agentic system as a second, testable implementation begins: finite-state baseline, scripted tool user, optional model adapter; expert case conference agent evaluation.
- **Status.** Not started.

### Chapter 22. Commentary generation

- **Summary.** Render driver sentences directly against signed cells and expose residuals in the headline.
- **Depth sequence.** Generate a sentence from driver, amount, sign, unit and evidence ID. Distinguish contributes, coincides and causes. Reject an invented hedge explanation even when its amount balances.
- **Work product.** Auditable commentary. **Acceptance challenge.** Recompute every number in the two-sentence headline.
- **Owner role.** Commentary owner. **Budget.** 25,000 words. **Depends on.** Ch12, Ch21.
- **Also carries.** Investigation 5.
- **Status.** Not started.

### Chapter 23. Alert evaluation

- **Summary.** Score missed material moves, unsupported explanations and reviewer minutes per day on labelled dates.
- **Depth sequence.** Derive precision and recall from a small event ledger. Group repeat alerts by underlying incident. Report currency-weighted misses alongside counts and minutes consumed.
- **Work product.** Case-set scorecard. **Acceptance challenge.** Include ordinary days as well as labelled material incidents.
- **Owner role.** Evaluation lead. **Budget.** 25,000 words. **Depends on.** Ch16, Ch20, Ch22.
- **Also carries.** Benchmark with normal, exception, insufficient-evidence, deadline and approval cases plus a false friend; pass-at-least-once vs pass-every-trial.
- **Status.** Not started.

### Chapter 24. Operating controls

- **Summary.** Simulate cutoff pressure, a stale curve and lost acknowledgement of an escalation.
- **Depth sequence.** Simulate a stale market feed after prechecks but before publication. Bind release to input hashes. Provide an exception path that preserves timely notification of a suspected breach.
- **Work product.** Recovery trace. **Acceptance challenge.** Retain one escalation when the first acknowledgement is lost.
- **Owner role.** Control owner. **Budget.** 25,000 words. **Depends on.** Ch20, Ch23.
- **Also carries.** RCSA-style control workpaper; SR 26-2 scope (footnote 3).
- **Status.** Not started.

### Chapter 25. Desk adoption

- **Summary.** Compare effort per reconciled pair of snapshots under manual, rules-only and assisted runs.
- **Depth sequence.** Calculate minutes per resolved movement including escalations, reruns and follow-up questions. Model a surge in uncertain cases. Identify when automated triage increases work.
- **Work product.** Desk time study. **Acceptance challenge.** Include reopened investigations in the original denominator.
- **Owner role.** Head of ALM. **Budget.** 25,000 words. **Depends on.** Ch23, Ch24.
- **Also carries.** System exercise: rules vs statistical method vs language model; cost per correctly resolved case; reviewer-capacity threshold.
- **Status.** Not started.

## Part 6. Unfamiliar portfolios and restatements (budget 115,000 words)

**Labs in this part.** Worked lab: currency bridge with inverted quote (Ch27). Guided repair: reissue register missing a dependent output (Ch29). Independent build: capstone signed walk (Ch30).

**Examination.** After Chapters 26–30: advise, challenge and teach an unfamiliar institution; examiner switches the charter or jurisdiction and removes a familiar assumption halfway through the defence; evidence: technical dossier, two-minute briefing, dissent note, corrected solution and a reusable lesson.

### Chapter 26. Implausibly quiet day

- **Summary.** Detect a frozen feed even though every movement is zero.
- **Depth sequence.** Construct two flat days with identical amounts and different input timestamps. Add a legitimate holiday and a cached response. Determine which extra evidence is decisive.
- **Work product.** Stale-feed detector. **Acceptance challenge.** Compare a real flat day with repeated snapshots using source evidence.
- **Owner role.** Run controller. **Budget.** 23,000 words. **Depends on.** Ch5, Ch24.
- **Status.** Not started.

### Chapter 27. Two books of business

- **Summary.** Move from a simple lender to a multi-currency group and isolate FX translation.
- **Depth sequence.** Decompose local value times exchange rate into local move, translation and interaction. Repeat with an inverted quote. Show why reversing a currency pair is nonlinear.
- **Work product.** Currency bridge. **Acceptance challenge.** Identify the translation component when local risk is unchanged.
- **Owner role.** Group treasury analyst. **Budget.** 23,000 words. **Depends on.** Ch14, Ch15.
- **Also carries.** Cross-border group transfer; research leads: RBI ALM directions, BIS QR 2023.
- **Status.** Not started.

### Chapter 28. Reviewer's challenge

- **Summary.** Reproduce an explanation with a different driver order and defend the disclosed interaction policy.
- **Depth sequence.** Defend a fixed driver sequence against a symmetric attribution. Show a committee which changes are invariant and which depend on allocations. Retain the dissenting interpretation.
- **Work product.** Method challenge memo. **Acceptance challenge.** Explain why both driver sequences tie but tell different stories.
- **Owner role.** Independent reviewer. **Budget.** 23,000 words. **Depends on.** Ch14, Ch22.
- **Also carries.** Thought experiment: the perfect bridge (full); expert case conference defence (same market hash, altered deposit mapping).
- **Status.** Not started.

### Chapter 29. Incident reconstruction

- **Summary.** Replay an official pack after a late correction and identify the reports that require restatement.
- **Depth sequence.** Draw the incident timeline from late quote to two signed reports. Reissue only dependent outputs. Distinguish economic change, corrected observation and presentation correction.
- **Work product.** Reissue register. **Acceptance challenge.** Follow a restated number through every affected output.
- **Owner role.** Incident lead. **Budget.** 23,000 words. **Depends on.** Ch19, Ch24.
- **Status.** Not started.

### Chapter 30. Capstone daily walk

- **Summary.** Issue a signed synthetic pack for both horizons; defend escalate, hold and routine decisions against unseen changes.
- **Depth sequence.** Hand over an unlabeled mixed portfolio and competing explanations. Require a forecast-free two-date movement analysis, one independent repricing, a residual register and an oral defence of what remains unknown.
- **Work product.** Signed walk. **Acceptance challenge.** Withhold causal closure on an unresolved material residual.
- **Owner role.** Candidate (analyst, engineer and reviewer roles). **Budget.** 23,000 words. **Depends on.** Ch26, Ch27, Ch28, Ch29.
- **Also carries.** Capstone acceptance: two dates, two currencies, two perimeters, curve revision, product transfer, non-linear product; examiner changes snapshot vintage after draft approval; final defence.
- **Status.** Not started.

## Budget check

Sum of chapter budgets: **750,000** words (minimum 750,000: met).

## Cross-book commitments and where they are taught

| Commitment (brief) | Teaching location |
|---|---|
| Opening case: +12 to +9, position −5, curve +2; close +8.6, unexplained −0.4; next evidence | Ch1 (first encounter), Ch4 (pencil bridge), Ch12 (exact arithmetic) |
| starter.py, verbatim, predicted on paper, assertions traced by hand, one assumption varied | Ch1 §1.5 |
| One loan and one deposit, both measures, separate units, horizons and owners | Ch1 §1.4, Ch2, Ch9, Ch10 |
| Why a generic regulatory EVE calculation cannot certify an internal value sensitivity | Ch1 §1.4 (first statement), Ch10 (full) |
| Minimum working records, DDL, parameterised query, oracle, failing variant | Ch1 §1.8, Ch11–12 |
| Reference workflow with validation, rejection and escalation | Ch1 §1.9, Ch20, Ch24 |
| Daily dual-metric investigation pack with reproducible counterfactual and owned residuals | Ch1 §1.10 (first pack), Ch30 (signed capstone pack) |
| Field assignment: approved opening after reissue; reruns vs manual assessment; interaction ownership; signed packs, parameter-change notice, run inventory | Ch1 §1.6 and exercises, Ch5, Ch19 |
| Three settings worked through (domestic retail, cross-border group, mutual) | Ch16–18 (retail residual), Ch27 (cross-border bridges), Ch8/Ch15 (mutual pass-through and option behaviour), release transfer to least similar setting |
| Hidden acceptance case (Bank North +12, Bank South −12, trigger 10) and blind retest | Ch15, Ch20; packet in exercises, disposition in assessor key |
| Research practicum | Ch14 (end-of-part practicum) |
| Investigations 1–5 | 1: Ch1 preview, Ch14; 2: Ch8, Ch10; 3: Ch11; 4: Ch15, Ch20; 5: Ch22–23 |
| Advanced executable case: which desk owns the interaction? | Ch14, Ch27 |
| Expert case conference: risk walk with an unidentified driver | Part I first attempt (Ch3–4); formal model (Ch9, Ch12); investigation and defence (Ch18, Ch21, Ch28) |
| Thought experiments: perfect bridge, motionless group, wrong clock | Ch1/Ch28; Ch15; Ch5/Ch19 |
| Agentic system as a second, testable implementation | Part 5 (Ch21–25) |
| Six examinations, marking scheme (20/20/15/15/15/15, mastery 85/100), final defence | End of each part; back matter |
| Capstone acceptance | Ch30 |

## Chapter 1 section ledger (budget 20,000)

| Section | Title | Session |
|---|---|---|
| 1.1 | The desk at quarter to eight | 2 |
| 1.2 | Following £100: a deposit funds a loan | 2 |
| 1.3 | Who pays whom, and when each rate resets | 2 |
| 1.4 | Two measures from one loan and one deposit | 2 |
| 1.5 | The first bridge: minus five and plus two | 2 |
| 1.6 | The close that moved again | 2 |
| 1.7 | A bridge that ties is not a proof of cause | 2 |
| 1.8 | The records beneath the walk | 2 |
| 1.9 | One auditable workflow | 2 |
| 1.10 | The daily dual-metric investigation pack | 2 |
| 1.11 | The same morning in two other settings | 2 |
| 1.12 | Exercises and field assignment (excluded from count) | 2 |
| 1.13 | Assessor key (excluded from count) | 2 |

## Chapter 2 section ledger (budget 20,000)

| Section | Title | Depth-sequence obligation / artefact | Evidence | Session |
|---|---|---|---|---|
| 2.1 | Two questions asked on the same evening | Two measures, units, horizons, owners; first sign prediction | prose | 3 |
| 2.2 | Dates before rates: the loan's calendar | Actual cash-flow calendar for the fixed-rate loan; month-end rule; ACT/365F; record validation | two-clocks --calendar | 3 |
| 2.3 | The overnight leg: a calendar the contract does not contain | Actual calendar for overnight funding; contractual vs going-concern; past fixings mid-month | --flows; --date 2027-01-15 --calendar | 3 |
| 2.4 | Pricing one short earnings horizon | Price one short earnings horizon; formula with units, boundaries, domain, limit; accrual vs cash false friend | --flows at 2027-01-31; cash-vs-accrual probe | 3 |
| 2.5 | Discounting the longer stream | Discount a longer stream; formula; convexity; par-plus-margin identity | --scenario SCN-PAR-DN-200; margin-identity probe | 3 |
| 2.6 | The two-horizon worksheet | Work product; blank workpaper; pencil gap rule; reviewer's challenge | two-clocks worksheet | 3 |
| 2.7 | Sliding the horizon past the reset | Slide the horizon past the reset; boundary; leap year; reset vs maturity; exact link between clocks | --slide; boundary, reset-vs-maturity, discounted-earnings probes | 3 |
| 2.8 | When the measures disagree in sign | Predict when the measures can disagree in sign; contrary view; experiment design; durations | sign_split worksheet and slide; durations probe | 3 |
| 2.9 | An economic-value movement with nothing contractual changing | Acceptance challenge (twice); carry decomposition; first value-sensitivity walk; stale/ambiguous curve rejections | --compare (two curves); carry probe | 3 |
| 2.10 | The same calendars in two other settings | Mutual fix-end cliff and pass-through; cross-border ACT/360 and translation rejection | mutual worksheet/slide; mutual-beta; ACT/360 worksheet; translate-trap | 3 |
| 2.11 | What the worksheet proves, and what it does not | Assumptions, misuses, code and test families, day-audit debugging habit, connection to Ch3 | prose | 3 |
| 2.12 | Exercises and field assignment (excluded from count) | G1-G4, R1-R2, I1-I3, field assignment | - | 3 |
| 2.13 | Assessor key (excluded from count) | Full answers, marked near-misses, fictional packet with one disagreement, reassessment version | key-answers and term-funding-sweep probes | 3 |

### Chapter 3 section ledger (written Session 4)

| § | Title | Covers | Evidence | Words |
|---|---|---|---|---|
| 3.1 | One row, six questions | Row grain; six facts (entity, currency, scenario, time, model, reference case); first card R01 | risk-sheet listing; --card R01 | 1.6k |
| 3.2 | Entities and currencies | Entities, local/translated/constant-FX bases, rate register, group row | translation probe | 1.8k |
| 3.3 | Units | 0.0025 = 0.25 pp = 25 bp; money scales; mislabel (R16); percent of what | units, mislabel, ratio probes | 1.8k |
| 3.4 | Scenarios | Register; identifier vs size; per-bp scaling (earnings linear, value convex); up vs down | per-bp probe | 1.7k |
| 3.5 | Time | Business date, known-at, horizon; contemporaneous vs restated; sign of a difference | Ch1 as-known probe; --compare R12:R05 | 1.7k |
| 3.6 | Model and reference case | Version change refused or named; reference case and base level | facet-diff; --compare R14:R06 (+ override) | 1.6k |
| 3.7 | Signs | shock-minus-base, adverse loss, floored loss; netting; one-cell sign test | loss-measures probe | 1.7k |
| 3.8 | Executive report backwards | Rounding intervals; CONSISTENT / CONFLICT / NOT RECOVERABLE | --exec | 1.7k |
| 3.9 | Metric card and acceptance challenge | Card spec; local vs translated rejection; FX bridge; decision table; rejection note | --card R11; naive-mix; --fx-bridge | 1.6k |
| 3.10 | Expert case conference: first calculation | Monday 102/109, Tuesday 110/115; sensitivity fell by 2; +6 is not the movement | --conference; conference probe | 1.8k |
| 3.11 | What the sheet proves, and what it does not | Assumptions, misuses, code and tests, six-fact audit, evidence limit, link to Ch4 | pytest count | 1.7k |
| 3.12 | Exercises and field assignment (excluded from count) | G0-G5, R1-R2, I1-I3, field assignment | - | - |
| 3.13 | Assessor key (excluded from count) | Answers, near-misses, fictional packet with one disagreement, reassessment version | key-answers | - |

### Chapter 4 section ledger (written Session 5; Method A 21,068)

| Section | Title | Content | Evidence | Words |
|---|---|---|---|---|
| 4.1 | What a walk is for, and what it is not | Definition; walk vs reconciliation vs attribution | - | 1.5k |
| 4.2 | Reproducing the opening exercise by hand | Squared-paper trace; Decimal vs float (−0.40000000000000036) | float probe | 1.5k |
| 4.3 | Four labels | Opening, close, comparable cohort, restatement | --labels | 1.8k |
| 4.4 | The comparable cohort and the lines beneath the totals | Nine-line ledger; continuing/matured/new/transferred-in; deemed reinvestment | --cohorts | 1.7k |
| 4.5 | The pencil bridge | Cross-footing; column totals; work product | --pencil | 1.7k |
| 4.6 | Locating the evidence hole: precisely −0.4 | Acceptance challenge; L04 −0.25, L05 −0.15; untested transitions | --hole; evidence-ladder | 1.4k |
| 4.7 | Partitioning by driver ownership | Owners; author holds unallocated; cross-border group | --owners | 1.7k |
| 4.8 | Two wrong drivers whose errors cancel | Cutoff snapshot error ±0.3 | --reference | 1.6k |
| 4.9 | The mutual's spreadsheet | Prepayments booked as run-off; plug; sign-flip | --reported; plug, sign-flip | 1.5k |
| 4.10 | Expert case conference | Walk of four cells | conference probe | 1.4k |
| 4.11 | A walk author's procedure | End to end | - | 1.7k |
| 4.12 | How large may a residual be? | Four tolerance sizings, running total | tolerance probe | 1.7k |
| 4.13 | What the pencil bridge proves | Limits; link to Ch5 | pytest | 1.6k |
| 4.14 | Exercises and field assignment (excluded) | Guided, repair, independent, oral, field | - | - |
| 4.15 | Assessor key (excluded) | Answers, near-misses, fictional packet, reassessment | key-answers | - |

### Chapter 5 section ledger (written Session 5; Method A 23,383)

| Section | Title | Content | Evidence | Words |
|---|---|---|---|---|
| 5.1 | What "yesterday" means on a desk | Two trusted facts | - | 1.2k |
| 5.2 | Two axes | Business date vs knowledge time (bitemporal) | --timeline | 1.3k |
| 5.3 | Building the business calendar | CAL-XTS; roll following/preceding | --prev; month probe | 1.6k |
| 5.4 | Three versions of one business date | PRELIM/OFFICIAL/RESTATED; selection rule | --asof | 1.4k |
| 5.5 | Late adjustments and the cutoff | Classification against official known-at; restatement identity | --adjustments; --check | 1.6k |
| 5.6 | Friday to Monday (acceptance challenge) | Two opening views; C−O = (L−O)+(C−L) | --walk; friday-monday | 1.4k |
| 5.7 | The holiday gap | 24 → 29 December; skipped dates | holiday-gap | 1.5k |
| 5.8 | Prior-official against latest-restated | Choosing the opening | --walk | 1.4k |
| 5.9 | The historical committee's question | CMT-2 as known at 10:00 | --committee | 1.5k |
| 5.10 | The wrong clock: first pass | Thought experiment | wrong-clock | 1.3k |
| 5.11 | Missing, duplicated, out-of-order | Loader refusals; coverage | --coverage | 1.6k |
| 5.12 | Two other settings | Mutual month-end; cross-border CAL-XTR | two-calendars; month-end | 1.3k |
| 5.13 | Joining daily walks | Chain rule | chain | 1.5k |
| 5.14 | The cutoff calendar as work product | Template | - | 1.3k |
| 5.15 | Storing two clocks | Data contract; opening query | - | 1.6k |
| 5.16 | What the calendar proves; end of Part 1 | Limits; link to Part 2 | pytest | 1.5k |
| 5.17 | Exercises and field assignment (excluded) | G1-G4, R1-R2, I1-I3, oral, field | - | - |
| 5.18 | Assessor key (excluded) | Answers, near-misses, packet, reassessment | key-answers | - |

Note: several sections are 1.2k-1.4k words, below the brief's 1,500 lower bound; candidates for expansion in an editing pass.

### Chapter 6 section ledger (written Session 6; Method A 25,934)

| Section | Title | Content | Evidence | Words |
|---|---|---|---|---|
| 6.1 | A position, a balance and a cash flow | Position, balance, cash flow | --schedule LN-0001 | 1.7k |
| 6.2 | The portfolio and its source balances | PF-DRB-CH06; source balances; feed check | --feed opening | 1.5k |
| 6.3 | Amortising one loan | Level annuity schedule | amortise | 1.6k |
| 6.4 | Deriving the level instalment | Instalment derivation; unit trap | amortise; plain | 1.6k |
| 6.5 | Opening plus draws less scheduled principal less prepayments | Balance identity | identity; --rollforward | 1.6k |
| 6.6 | Prepayments: recast or reduce term | Recast vs reduce term | recast | 1.6k |
| 6.7 | Stable keys through partial maturities | Stable keys; tape diff | keys; --diff | 1.5k |
| 6.8 | Moving a maturity across a weekend | BDC across a weekend | weekend | 1.5k |
| 6.9 | Accrual and reporting consequences of the weekend | Accrual/reporting consequences; feed B | weekend; --feed feed_b | 1.5k |
| 6.10 | Draws, daily balances and undrawn limits | Revolver daily balances | revolver | 1.6k |
| 6.11 | Hedge schedules: notional steps and late fixings | Hedge notional steps; future-info leak | hedge; --schedule HG-0001 | 1.6k |
| 6.12 | Redemption and removal: the acceptance challenge | Redemption vs removal (acceptance) | exits; --exits double-exit | 1.6k |
| 6.13 | Rollovers, transfers and the walk's vocabulary | Rollovers, transfers, vocabulary | rollover; cross-border | 1.6k |
| 6.14 | The cash-flow tape as work product | Tape data contract | --tape; tape | 1.5k |
| 6.15 | Worked lab: a present-value schedule with an independent oracle | PV schedule; oracle | --pv; pv-schedule; oracle | 1.5k |
| 6.16 | The mutual's mortgage book; what the tape proves | Mutual book; what the tape proves | mutual; pytest | 1.6k |
| 6.17 | Exercises and field assignment (excluded) | G1-G4, R1-R2, I1-I3, oral, field | - | - |
| 6.18 | Assessor key (excluded) | Answers, near-misses, packet, reassessment | key-answers | - |

Every Chapter 6 narrative section is at least 1,500 words (Method A).

### Chapter 7 section ledger (written Session 6; Method A 25,256)

| Section | Title | Content | Evidence | Words |
|---|---|---|---|---|
| 7.1 | What a curve is, and what it is not | Curve as DF function; three confusions | --curve | 1.5k |
| 7.2 | Units: one move, four ways to write it | Units and compounding | units | 1.6k |
| 7.3 | Zero factors from two simple instruments | Two deposits to factors | two-instruments | 1.6k |
| 7.4 | The implied forward from their ratio | Implied forward; pillar invariance | --forward (both methods) | 1.6k |
| 7.5 | The tiny grid: pillar dates, times and factors | Pillar dates, rolls, times | grid | 1.5k |
| 7.6 | Interpolation: zero rates or log discounts | linear_zero vs log_df | interpolate; --at | 1.5k |
| 7.7 | The off-grid reset | HG-0001 off-grid reset | off-grid | 1.5k |
| 7.8 | Guided repair, part one: the as-found projection | Guided repair: as-found (steps removed) | as-found | 1.6k |
| 7.9 | Guided repair, part two: the repair and the test that stays | Guided repair: delegate to curve; test | repair; listings | 1.5k |
| 7.10 | Scenarios: specifying a parallel move | Scenario specification; shock order | --scenario; shock-order | 1.5k |
| 7.11 | A twist traced against the parallel move | Parallel vs twist on the tape | parallel-twist | 1.5k |
| 7.12 | The curve diff and the acceptance challenge | Curve diff; acceptance challenge | --diff; diff | 1.5k |
| 7.13 | Why an average hides a move | Three averages | averages | 1.5k |
| 7.14 | What the short-end move does to earnings and value | Impact on earnings and value | impact | 1.5k |
| 7.15 | Two currencies, a mutual's book and rates below zero | Two currencies, mutual, negative rates | two-currencies; mutual; negative | 1.5k |
| 7.16 | The curve diff as work product; what the chapter proves | Work product; oracle; link to Ch8 | oracle --check; plain | 1.5k |
| 7.17 | Exercises and field assignment (excluded) | G1-G4, R1-R2, I1-I3, oral, field | - | - |
| 7.18 | Assessor key (excluded) | Answers, near-misses, packet, reassessment | key-answers | - |

Every Chapter 7 narrative section is at least 1,500 words (Method A).

### Chapter 8 section ledger (written Session 7; Method A 25,355)

| Section | Title | Method A words |
|---|---|---|
| 8.1 | What the contract does not say | 1624 |
| 8.2 | Reading a rate history | 1556 |
| 8.3 | Deposit beta as a ratio of changes | 1561 |
| 8.4 | The window decides the answer | 1519 |
| 8.5 | Lag and partial pass-through | 1635 |
| 8.6 | From a parameter to a projected rate path | 1578 |
| 8.7 | The floor and the asymmetry it creates | 1551 |
| 8.8 | Mix migration that mimics repricing | 1572 |
| 8.9 | Competing explanations: beta or cohort migration | 1550 |
| 8.10 | Rate-dependent prepayment on a fixed-rate mortgage | 1534 |
| 8.11 | Changing one assumption at a time | 1511 |
| 8.12 | The parameter register and its lineage | 1536 |
| 8.13 | Acceptance challenge: a parameter that arrived a day late | 1509 |
| 8.14 | Fast and slow deposits in an emerging-market-style bank | 1524 |
| 8.15 | A mutual funded by administered savings | 1515 |
| 8.16 | Investigation 2, first half, and what the chapter proves | 1508 |
| 8.17 | Exercises and field assignment | - |
| 8.18 | Assessor key | - |

Every Chapter 8 narrative section is at least 1,500 words (Method A); 8.17 exercises and 8.18 assessor key are excluded.

### Chapter 9 section ledger (written Session 7; Method A 24,729)

| Section | Title | Method A words |
|---|---|---|
| 9.1 | The owner's question | 1505 |
| 9.2 | One loan, two legs | 1549 |
| 9.3 | The inputs and the line table | 1531 |
| 9.4 | Which lines can move at all | 1517 |
| 9.5 | Acceptance challenge: identical paths give zero | 1505 |
| 9.6 | Why both legs must share one path | 1510 |
| 9.7 | Spread, fixing and transfer price | 1502 |
| 9.8 | Both sides of an internal transfer | 1503 |
| 9.9 | When internal transfers cancel at group level | 1551 |
| 9.10 | When within the year the change arrives | 1543 |
| 9.11 | Replacement and the units of a shock | 1501 |
| 9.12 | The repricing gap as a rival method | 1505 |
| 9.13 | The formal model: m(x) and factor switching | 1516 |
| 9.14 | Expert case conference: the driver nobody named | 1503 |
| 9.15 | Scenario pairs as the work product | 1503 |
| 9.16 | The mutual's earnings, and what the chapter proves | 1520 |
| 9.17 | Exercises and field assignment | - |
| 9.18 | Assessor key | - |

Every Chapter 9 narrative section is at least 1,500 words (Method A); 9.17 exercises and 9.18 assessor key are excluded.

### Chapter 10 section ledger (written Session 8; Method A 25,672)

| Section | Title | Method A words |
|---|---|---|
| 10.1 | The value risk owner's question | 1611 |
| 10.2 | One flow, valued by hand | 1649 |
| 10.3 | Receipts less payments: the horizon convention | 1660 |
| 10.4 | The present-value schedule as the work product | 1585 |
| 10.5 | Bridging to the closing-tape value | 1626 |
| 10.6 | The earnings horizon drawn on the value schedule | 1532 |
| 10.7 | Acceptance challenge: an instrument that pays after the earnings horizon | 1589 |
| 10.8 | The discount-only bump | 1549 |
| 10.9 | The cash-flow change | 1520 |
| 10.10 | Two orders and the interaction term | 1552 |
| 10.11 | Two repricings, two questions | 1536 |
| 10.12 | Static against behaviour-dependent flows: the instant-access deposit | 1606 |
| 10.13 | Static against behaviour-dependent flows: prepayment and the mortgage | 1546 |
| 10.14 | Shape, curvature and key rates | 1600 |
| 10.15 | Investigation 2 completed: the deposit beta in a non-parallel shock | 1622 |
| 10.16 | Why a generic measure cannot certify an internal one, the mutual, and the close of Part 2 | 1547 |
| 10.17 | Exercises and field assignment | - |
| 10.18 | Assessor key | - |

Every Chapter 10 narrative section is at least 1,500 words (Method A; minimum 1,520); 10.17 exercises and 10.18 assessor key are excluded.

### Chapter 11 section ledger (written Session 8; Method A 31,219)

| Section | Title | Method A words |
|---|---|---|
| 11.1 | Two dates, one population question | 1634 |
| 11.2 | The snapshot as a record | 1627 |
| 11.3 | What makes a key comparable | 1588 |
| 11.4 | The four joins applied to the pair | 1668 |
| 11.5 | What an inner join understates | 1524 |
| 11.6 | Full joins still need uniqueness checks | 1675 |
| 11.7 | Classifying every row | 1631 |
| 11.8 | Exits that are not maturities: removals and transfers | 1667 |
| 11.9 | Maturity and the calendar | 1642 |
| 11.10 | The successor table: refinancing and rollover | 1683 |
| 11.11 | Split identifiers | 1571 |
| 11.12 | Merged identifiers | 1721 |
| 11.13 | The acceptance challenge: retain the entrants | 1612 |
| 11.14 | The comparable-population reconciliation | 1578 |
| 11.15 | Two sources for one population | 1535 |
| 11.16 | Investigation 3, part one: the new portfolio key | 1577 |
| 11.17 | Investigation 3, part two: the duplicate mapping | 1623 |
| 11.18 | The pair as a link in the Chapter 9 chain | 1596 |
| 11.19 | Governing the lineage | 1631 |
| 11.20 | Exercises and field assignment | - |
| 11.21 | Assessor key | - |

Every Chapter 11 narrative section is at least 1,500 words (Method A; minimum 1,524); 11.20 exercises and 11.21 assessor key are excluded. The front matter (about 700 words) is counted in the chapter total.

### Chapter 12 section ledger (written Session 9; Method A 31,855)

| Section | Title | Method A words |
|---|---|---|
| 12.1 | The identity a bridge must satisfy | 1837 |
| 12.2 | States, factors and frozen inputs | 1678 |
| 12.3 | The valuation behind the bridge | 1733 |
| 12.4 | The gate: no bridge on a population that does not reconcile | 1643 |
| 12.5 | The population step and its lineage classes | 1711 |
| 12.6 | The curve step | 1778 |
| 12.7 | The foreign-exchange step | 1702 |
| 12.8 | The assumption and method steps | 1663 |
| 12.9 | The full five-step bridge and the order it was built in | 1600 |
| 12.10 | Why the steps telescope, at raw precision | 1596 |
| 12.11 | Where the interactions live | 1545 |
| 12.12 | Choosing display categories after the interactions are known | 1550 |
| 12.13 | Expert case conference, part one: the derivation of telescoping | 1554 |
| 12.14 | Expert case conference, part two: the raw residual and what to do with it | 1611 |
| 12.15 | Research lead: Flaig and Junike on one-at-a-time, sequential and averaged decompositions | 1672 |
| 12.16 | Acceptance challenge: closing minus opening at the unrounded grain | 1617 |
| 12.17 | The driver ledger | 1699 |
| 12.18 | Defects the checks catch, and defects they cannot | 1629 |
| 12.19 | Closing the loop with Chapters 4, 9 and 10, and the limits of the model | 1596 |
| 12.20 | Exercises and field assignment | - |
| 12.21 | Assessor key | - |

Every Chapter 12 narrative section is at least 1,500 words (Method A; minimum 1,545); the exercises and assessor key sections are excluded. The front matter (about 1,000 words) is counted in the chapter total.

### Chapter 13 section ledger (written Session 9; Method A 32,297)

| Section | Title | Method A words |
|---|---|---|
| 13.1 | A hypothetical driver is not an observed input | 1704 |
| 13.2 | Slots, versions and the manifest | 1586 |
| 13.3 | What a hash promises: canonical rows against raw bytes | 1671 |
| 13.4 | The valid intervention: swap one slot, rerun, record | 1553 |
| 13.5 | Reading the effect: baselines, direction and what a swap does not say | 1550 |
| 13.6 | Impossible hybrids, part one: states that no one published | 1626 |
| 13.7 | Impossible hybrids, part two: the reader that cannot read the input | 1725 |
| 13.8 | The compatible rerun: running the old reader through a declared adapter | 1657 |
| 13.9 | One factor at a time across the whole cube of interventions | 1544 |
| 13.10 | The unidentified component: what the old reader cannot see | 1704 |
| 13.11 | The compatible bridge: six lines and an exact zero | 1608 |
| 13.12 | Acceptance challenge: swap only the curve version and check every other input hash | 1662 |
| 13.13 | When more than one slot moves: failing the check on purpose | 1540 |
| 13.14 | Register versions as inputs: the behavioural parameter that arrived later | 1820 |
| 13.15 | Lineage tables as versioned inputs: replaying with the knowledge of a given hour | 1729 |
| 13.16 | Guided repair, part one: a manifest whose foreign exchange hash no longer matches | 1725 |
| 13.17 | Guided repair, part two: restore the file, verify, rerun, record | 1632 |
| 13.18 | The independent oracle and the tests that keep the controls honest | 1657 |
| 13.19 | Governance, ownership and the hand-off to Chapter 14 | 1645 |
| 13.20 | Exercises and field assignment | - |
| 13.21 | Assessor key | - |

Every Chapter 13 narrative section is at least 1,500 words (Method A; minimum 1,540); the exercises and assessor key sections are excluded. The front matter (about 1,000 words) is counted in the chapter total.

### Chapter 14 section ledger (written Session 10; Method A 31,872)

| Section | Title | Method A words |
|---|---|---|
| 14.1 | Two orders, two answers: Investigation 1, the pencil bridge | 1607 |
| 14.2 | Both bridges tie: what a tie proves and what it does not | 1586 |
| 14.3 | One-at-a-time effects and the unexplained remainder | 1611 |
| 14.4 | The advanced executable case: a pencil bridge for balance, rate and exchange rate | 1628 |
| 14.5 | The teaching oracle and the production-style solution, on two fixtures | 1583 |
| 14.6 | Averaging the six orders: the order-averaged allocation | 1563 |
| 14.7 | Acceptance challenge: exact agreement of the order-averaged allocations with the observed total | 1579 |
| 14.8 | The work product: the interaction table | 1707 |
| 14.9 | Symmetry, null factors and efficiency: what the average guarantees | 1574 |
| 14.10 | Computing with subsets: the weight formula, cached reuse and the cost of every order | 1638 |
| 14.11 | Why attribution still depends on the chosen factors | 1552 |
| 14.12 | Which desk owns the interaction? Policies, ranges and the limits of causal language | 1633 |
| 14.13 | Kinks, floors and hedges: where a single order misleads most | 1595 |
| 14.14 | The five-factor book: 120 orders, 32 valuations and the table that matters | 1688 |
| 14.15 | Orders that cannot be run: admissibility, the unidentified component and a restricted average | 1652 |
| 14.16 | Research lead reopened: what Flaig and Junike say, what the book reproduces and what it does not | 1644 |
| 14.17 | Chaining sub-intervals: why a movement can be allocated twice and not agree | 1576 |
| 14.18 | Sampling orders: seeded draws, standard errors and a stopping rule tied to the decision | 1566 |
| 14.19 | The research practicum: sequential, full revaluation and a sampled order average, with a decision memo, a critique and an independent reproduction | 1756 |
| 14.20 | Exercises and field assignment | - |
| 14.21 | Assessor key | - |

Every Chapter 14 narrative section is at least 1,500 words (Method A; minimum 1,552); the exercises and assessor key sections are excluded. The front matter (about 1,100 words) is counted in the chapter total.

### Chapter 15 section ledger (written Session 10; Method A 33,049)

| Section | Title | Method A words |
|---|---|---|
| 15.1 | What a group figure is made of: perimeter, entities and the proof that they add | 1539 |
| 15.2 | The entity-by-scenario matrix: four scenarios, two entities and a group row that ties | 1616 |
| 15.3 | The worst of the sums against the sum of the worsts | 1790 |
| 15.4 | Why the worst is not additive: gross, net and the functions that do not sum | 1602 |
| 15.5 | A scenario switch that moves the group headline while one entity is untouched | 1596 |
| 15.6 | The entity heat map: the work product, its unit of shading and what it must never hide | 1863 |
| 15.7 | Drill-down: from an entity cell to its positions, and offsets inside the entity | 1594 |
| 15.8 | The acceptance challenge: two offsetting exposures hidden in the consolidated result | 1572 |
| 15.9 | A pack that passes: the review checks, a group-only pack that fails and the acceptance note | 1765 |
| 15.10 | The bridge by entity: five factors, two banks and a tie to the raw ledger | 1646 |
| 15.11 | Successions across entities: the same value counted as leaving and arriving | 1589 |
| 15.12 | Moving one position between entities: what the group sees and what each bank sees | 1763 |
| 15.13 | Rounding: displayed figures that do not add and cents that do not agree | 1686 |
| 15.14 | When every entity improves and the group falls: ratios, mix and the order average | 1662 |
| 15.15 | Manifests for entities and the group: re-performing a figure and finding which entity moved | 1645 |
| 15.16 | The thought experiment of the motionless group: would you silence the alert? | 1640 |
| 15.17 | Investigation 4, first pass: replaying twelve days and scoring the routing at each level | 1728 |
| 15.18 | The boundary, the trigger and the analyst's capacity: pricing the choice of 10 | 1639 |
| 15.19 | A routing policy for a group, its limits and the hand-off to Part 4 | 1960 |
| 15.20 | Exercises and field assignment | - |
| 15.21 | Assessor key | - |

Every Chapter 15 narrative section is at least 1,500 words (Method A; minimum 1,539); the exercises and assessor key sections are excluded. The front matter (about 1,100 words) is counted in the chapter total.

### Chapter 16 section ledger (written Session 11; Method A 31,187)

| Section | Title | Method A words |
|---|---|---|
| 16.1 | The fixed materiality threshold and its two failures | 1644 |
| 16.2 | What counts as a comparable close | 1594 |
| 16.3 | The median and the median absolute deviation, by hand | 1549 |
| 16.4 | Why the scale constant is 1.4826 | 1567 |
| 16.5 | Choosing a window length | 1576 |
| 16.6 | Masking: how an outlier hides the next one | 1595 |
| 16.7 | Zero dispersion: when the spread is nothing | 1644 |
| 16.8 | Floors: an absolute minimum and a relative one | 1652 |
| 16.9 | Month-end seasonality: comparing like with like | 1649 |
| 16.10 | Testing a seasonal declaration | 1537 |
| 16.11 | Sparse segments and the lookback limit | 1610 |
| 16.12 | Structural breaks: when the history stops being comparable | 1596 |
| 16.13 | New products: no history, no score | 1561 |
| 16.14 | The acceptance challenge: a rare correct signal and a frequent seasonal change | 1572 |
| 16.15 | The alert calibration chart | 1577 |
| 16.16 | Choosing a threshold with the cost of a miss stated | 1535 |
| 16.17 | What no threshold can find | 1515 |
| 16.18 | The oracle and the tests | 1538 |
| 16.19 | The baseline in a retail bank: segments, governance and the hand-off to triage | 1569 |
| 16.20 | Exercises and field assignment | - |
| 16.21 | Assessor key | - |

Every Chapter 16 narrative section is at least 1,500 words (Method A; minimum 1,515); the exercises and assessor key sections are excluded. The front matter (about 1,100 words) is counted in the chapter total.

### Chapter 17 section ledger (written Session 11; Method A 33,072)

| Section | Title | Method A words |
|---|---|---|
| 17.1 | Two items on the evening of 1 February | 1550 |
| 17.2 | What triage is for | 1518 |
| 17.3 | Materiality bands | 1521 |
| 17.4 | Four event classes | 1541 |
| 17.5 | The event versus materiality matrix | 1582 |
| 17.6 | When an event explains a movement | 1615 |
| 17.7 | Hard conditions on the source feeds | 1596 |
| 17.8 | A flat feed is not a stale feed | 1566 |
| 17.9 | The acceptance challenge: an untrustworthy small movement | 1583 |
| 17.10 | One escalation per failing feed | 1569 |
| 17.11 | A review queue with a capacity | 1581 |
| 17.12 | The cost of a missed incident against the capacity to investigate | 1571 |
| 17.13 | Three rankings compared | 1526 |
| 17.14 | A surge: when every review takes twice as long | 1594 |
| 17.15 | The triage log | 1571 |
| 17.16 | The chain and the tampered entry | 1769 |
| 17.17 | Who may close what | 1582 |
| 17.18 | The oracle and the tests | 1825 |
| 17.19 | The triage in a smaller institution, and the hand-off to investigation | 1552 |
| 17.20 | Research practicum: how much do the settings matter? | 1777 |
| 17.21 | Exercises and field assignment | - |
| 17.22 | Assessor key | - |

Every Chapter 17 narrative section is at least 1,500 words (Method A; minimum 1,518); the exercises and assessor key sections are excluded. The front matter (about 1,100 words) is counted in the chapter total.

### Chapter 18 section ledger (written Session 12; Method A 33,127)

| Section | Title | Method A words |
|---|---|---|
| 18.1 | The item that came back | 1550 |
| 18.2 | What a root cause is, and what counts as evidence for one | 1716 |
| 18.3 | Run manifests: what a run read | 1577 |
| 18.4 | Comparing two manifests: what changed and what did not | 1539 |
| 18.5 | Eliminating a hypothesis by manifest alone | 1597 |
| 18.6 | The frozen rerun: swap exactly one slot | 1629 |
| 18.7 | Reruns that must be refused | 1569 |
| 18.8 | Hypothesis H1: the refreshed curve, its mechanism and its signature | 1690 |
| 18.9 | Hypothesis H2: deposit migration, conservation and the cohort table | 1724 |
| 18.10 | Hypothesis H3: the weekend release and the null rerun | 1617 |
| 18.11 | Sharing out the movement: all twenty-four orders | 1532 |
| 18.12 | Verdicts: support, partial support and opposition | 1574 |
| 18.13 | The residual: what the four slots do not explain | 1560 |
| 18.14 | Acceptance challenge: state what would prove the preferred explanation wrong | 1573 |
| 18.15 | The competing-cause workpaper | 1754 |
| 18.16 | Worked lab: the frozen discriminating rerun | 1653 |
| 18.17 | Expert case conference: deposit beta against product migration | 1609 |
| 18.18 | Was the migration caused by rates? Rank correlation, timing and the limits of the claim | 1517 |
| 18.19 | The independent oracle and the tests | 1547 |
| 18.20 | A smaller institution, the hand-off to restatement, and a research practicum | 1541 |
| 18.21 | Exercises and field assignment | - |
| 18.22 | Assessor key | - |

Every Chapter 18 narrative section is at least 1,500 words (Method A; minimum 1,517); the exercises and assessor key sections are excluded. The front matter (about 1,100 words) is counted in the chapter total.

### Chapter 19 section ledger (written Session 12; Method A 33,053)

| Section | Title | Method A words |
|---|---|---|
| 19.1 | The morning after: one error, six decisions, two versions | 1553 |
| 19.2 | The original is immutable | 1611 |
| 19.3 | The restatement graph: supersedes and opens-from edges | 1517 |
| 19.4 | Heads: the current version as of a moment, and the refusal to guess | 1518 |
| 19.5 | Validating a ledger before anyone reads it | 1579 |
| 19.6 | Five consumers, five rules: who is entitled to which version | 1553 |
| 19.7 | The entitlement matrix: what changes when a correction lands | 1518 |
| 19.8 | Tomorrow's opening: the walk identity across versions | 1699 |
| 19.9 | Propagation: following a correction forward through the chain | 1612 |
| 19.10 | Anchors: how the position of a re-anchored pack decides the range | 1669 |
| 19.11 | Effects on each walk: opening, closing and movement | 1522 |
| 19.12 | The affected range and why a sum of movements telescopes | 1570 |
| 19.13 | Acceptance challenge: print both versions with the dates each was available | 1602 |
| 19.14 | The restatement ledger: the work product of the chapter | 1540 |
| 19.15 | Who must be told: notices derived from the entitlement rules | 1604 |
| 19.16 | Thought experiment: the wrong clock | 1721 |
| 19.17 | Guided repair: the missing supersedes edge | 1700 |
| 19.18 | The independent oracle and the tests | 1580 |
| 19.19 | Research lead: a supervisory consultation, its status checked at the source | 1591 |
| 19.20 | Practicum: how far does a one-day correction travel, and other institutions | 1672 |
| 19.21 | Exercises and field assignment | - |
| 19.22 | Assessor key | - |

Every Chapter 19 narrative section is at least 1,500 words (Method A; minimum 1,517); the exercises and assessor key sections are excluded. The front matter (about 1,100 words) is counted in the chapter total.

## Inter-chapter dependency graph

~~~mermaid
graph TD
  C1 --> C2
  C1 --> C3
  C2 --> C3
  C1 --> C4
  C3 --> C4
  C1 --> C5
  C4 --> C5
  C2 --> C6
  C5 --> C6
  C2 --> C7
  C3 --> C7
  C6 --> C8
  C7 --> C8
  C6 --> C9
  C7 --> C9
  C8 --> C9
  C6 --> C10
  C7 --> C10
  C8 --> C10
  C9 --> C10
  C6 --> C11
  C4 --> C12
  C9 --> C12
  C10 --> C12
  C11 --> C12
  C12 --> C13
  C12 --> C14
  C13 --> C14
  C12 --> C15
  C14 --> C15
  C5 --> C16
  C12 --> C16
  C16 --> C17
  C13 --> C18
  C17 --> C18
  C5 --> C19
  C11 --> C19
  C15 --> C20
  C17 --> C20
  C19 --> C20
  C18 --> C21
  C20 --> C21
  C12 --> C22
  C21 --> C22
  C16 --> C23
  C20 --> C23
  C22 --> C23
  C20 --> C24
  C23 --> C24
  C23 --> C25
  C24 --> C25
  C5 --> C26
  C24 --> C26
  C14 --> C27
  C15 --> C27
  C14 --> C28
  C22 --> C28
  C19 --> C29
  C24 --> C29
  C26 --> C30
  C27 --> C30
  C28 --> C30
  C29 --> C30
~~~
