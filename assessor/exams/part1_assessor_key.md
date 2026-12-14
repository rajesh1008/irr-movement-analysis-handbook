# Part 1 examination: assessor key and adjudication guide

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Separated from the learner packet (`manuscript/part1/part1_examination.md`) to preserve assessment integrity.

## Assessor key

**Task 1.** Previous business date of Tuesday 29 December is Thursday 24 December; skipped are Christmas Day and Boxing Day (substitute) as holidays and the weekend. View A: S14 +6.8 official (known 24 Dec 19:00), restatement +0.15 to S15 +6.95 (known 29 Dec 09:30, for ADJ-1224-01), movement −0.85 to S17 +6.1 official (known 29 Dec 20:50). View B: S15 +6.95 to S17 +6.1, movement −0.85. **Near-miss:** drawing Monday 28 December as a business date with zero movement (half credit).

**Task 2.** Any definitions consistent with Chapters 1 and 5 earn credit; the late adjustment must be defined against the official snapshot of its business date, not against the calendar day. **Near-miss:** "an adjustment received after its effective date" (zero credit for that definition).

**Task 3.** Sequence: Saturday 26 December 11:00, ADJ-1224-01 (+0.15) received; Monday 28 December 15:00, ADJ-1225-01 (−0.1) received, in time for Tuesday because Christmas Day rolls forward; Tuesday 29 December 09:30, S15 restates Christmas Eve by +0.15; 18:30, preliminary S16 +6.3; 20:50, official S17 +6.1. Total since signed pack −0.7 = +0.15 restatement + −0.85 movement. **Critical mistake:** reporting −0.7 as the movement over Christmas.

**Task 4.** The walk author holds the −0.4 until it is tested. Exhibit 2 names three untested transitions (engine version, assumption set, reissue); the Savings desk carries it on L04 (−0.25) and L05 (−0.15) and is the likely recipient once a step isolating the engine and assumption changes is run. **Near-miss:** assigning it to the Savings desk now (half credit: carrying is not ownership).

**Task 5.** Acceptable limitations include: the walk does not say which drivers produced −0.85 (that needs the line ledger of Chapter 4 for 29 December); it uses CAL-XTS only and cannot show the subsidiary; its figures could still be restated. Any one, with the evidence that would remove it, earns credit.

**Oral defence.** The candidate should agree that −0.7 is the change from the signed pack and show that the movement on the bank's current view of Christmas Eve is −0.85; neither figure is wrong, and the pack must show both lines.

**Changed versions for reassessment (assessor reference outputs):**
- **Change of date (`2026-12-24@2026-12-24T21:00:00`):** run `PYTHONPATH=src python3 -m irr_walk close-calendar data/ch05 --walk 2026-12-24@2026-12-24T21:00:00`. The walk is S13 +7.0 to S14 +6.8, movement −0.2, with no restatement because ADJ-1224-01 has not yet arrived.
- **Change of sign:** every cell keeps its magnitude and swaps its sign (the movement becomes a rise in loss of 0.85; the restatement a fall in loss of 0.15); a candidate who also swaps the business dates has confused the sign convention with the clock.
- **Change of party perspective (`data/ch04/cross_border_ledger.json --owners`):** the subsidiary's own ALM explains +0.30; the −0.50 of entity transfers and −0.10 of group hedging are group amounts the subsidiary must take as given; the total remains −0.30.
