---
title: "Chapter 21 Assessor Key: Evidence retrieval"
book: "The Interest Rate Risk Movement Analysis Handbook"
author: "Rajesh Ranjan Mahapatra"
part: "Part 5. Producing defensible commentary"
kind: "assessor_key"
---

# Chapter 21 Assessor Key: Evidence retrieval

*The Interest Rate Risk Movement Analysis Handbook*, by Rajesh Ranjan Mahapatra. Maintained separately from the learner manuscript (`manuscript/part5/ch21_evidence_retrieval.md`) to preserve assessment integrity. Every exact rational score, SHA-256 prefix, rejection code, and finite-state trace hash below is verified directly against `labs/ch21_retrieval.py`, `src/irr_walk/evidence_retrieval.py`, and `tools/derive_ch21_oracle.py --check`.

## Reference key-answers probe output

Executed via `PYTHONPATH=src python3 labs/ch21_retrieval.py key-answers`:

```text
Chapter 21 key answers
  1. Eligible documents for ENT-DRB on 2027-02-01 under SCN-PAR-UP-200: ['POL-DRB-2027-V2', 'RPT-2027-02-01']
  2. Unfiltered lexical precision=2/7 vs versioned DB join precision=1
  3. Five rejection codes: MISMATCH-SUPERSEDED (POL-DRB-2026-V1), MISMATCH-ENTITY (POL-SUB-NORTH-2027-V1), MISMATCH-SCENARIO (RPT-2027-01-29-DN), UNAUTHORISED-SOURCE (NOTE-CONTRADICT-01), MISMATCH-EFFECTIVE-DATE (POL-DRB-2027-V3-FUTURE)
  4. Expert case conference outcome: INCOMPARABLE_DEFINITIONS with 2 bridge rerun steps
```

---

## Foundational graded exercises (G1 to G5)

### G1. Corpus manifest and cryptographic tamper detection
- **Worked answer:** Clean load reports **7 documents; validation issues: 0** (exit code **0**):
  - `POL-DRB-2027-V2` (`POLICY`, `AUTHORITATIVE`, `ENT-DRB`, eff `2027-01-15`, sup `-`, `SCN-PAR-UP-200`, hash `d35b043db28d`)
  - `POL-DRB-2026-V1` (`POLICY`, `AUTHORITATIVE`, `ENT-DRB`, eff `2026-01-01`, sup `2027-01-15`, `SCN-PAR-UP-200`, hash `2ab3e6bdc658`)
  - `POL-SUB-NORTH-2027-V1` (`POLICY`, `AUTHORITATIVE`, `BANK-NORTH`, eff `2027-01-15`, sup `-`, `SCN-PAR-UP-200`, hash `6f3627bc8710`)
  - `RPT-2027-02-01` (`SIGNED_REPORT`, `AUTHORITATIVE`, `ENT-DRB`, eff `2027-02-01`, sup `-`, `SCN-PAR-UP-200`, hash `fe72cc65b3f9`)
  - `RPT-2027-01-29-DN` (`SIGNED_REPORT`, `AUTHORITATIVE`, `ENT-DRB`, eff `2027-01-29`, sup `-`, `SCN-PAR-DN-200`, hash `b8dd11c97141`)
  - `NOTE-CONTRADICT-01` (`DESK_NOTE`, `UNTRUSTED`, `ENT-DRB`, eff `2027-02-01`, sup `-`, `SCN-PAR-UP-200`, hash `c10ab579edf5`)
  - `POL-DRB-2027-V3-FUTURE` (`POLICY`, `AUTHORITATIVE`, `ENT-DRB`, eff `2027-02-15`, sup `-`, `SCN-PAR-UP-200`, hash `825de6fbdba8`)
  Mutating `figures.materiality_threshold` on `POL-DRB-2027-V2` from `"100000"` to `"150000"` without updating `content_hash` triggers **HASH-MISMATCH** on stderr naming `POL-DRB-2027-V2` (stored hash `d35b043db28d...` != recomputed hash) and returns **exit code 2**. Hashing all canonical fields (metadata, figures, and body together) prevents silent tampering of `authority`, `entity_id`, `effective_date`, or structured thresholds without altering body prose.
- **Near-miss:** Hashing only `body` and claiming `figures` changes do not affect content integrity; or omitting exit code **2**.
- **Critical failure:** Editing `data/ch21/corpus.json` in place and committing/leaving broken oracle hashes, or claiming tampering passes because `body` still says `100,000`.

### G2. Exact rational TF-IDF arithmetic by hand
- **Worked answer:**
  - (a) Ten query tokens with `N = 7` (`N + 1 = 8`): `200`, `drb`, `earn_sens_12m`, `ent`, `par`, `scn` (`df = 7`, **IDF = 1**); `up` (`df = 6`, **IDF = 8/7**); `materiality` (`df = 5`, **IDF = 4/3**); `methodology` (`df = 4`, **IDF = 8/5**); `walk` (`df = 3`, **IDF = 2**).
  - (b) **RPT-2027-01-29-DN** (length 65): counts `200`:4, `drb`:3, `earn_sens_12m`:2, `ent`:3, `par`:3, `scn`:3 (sum 18, weight 1), `walk`:2 (weight 2 -> 4), others 0; total `(18 + 4)/65 = 22/65` (~0.338462). **POL-SUB-NORTH-2027-V1** (length 62): weight-1 counts `200`:3, `drb`:1, `earn_sens_12m`:2, `ent`:1, `par`:2, `scn`:2 (sum 11), `materiality`:1 (`4/3`), `methodology`:2 (`16/5`), `up`:2 (`16/7`), `walk`:0; numerator `11 + 4/3 + 16/5 + 16/7 = 1871/105`; divided by 62 gives **1871/6510** (~0.287404).
  - (c) Unfiltered precision/recall: `top_k = 1` -> **precision = 0, recall = 0** (only `NOTE-CONTRADICT-01`); `top_k = 3` -> **precision = 1/3, recall = 1/2** (`RPT-2027-02-01` only); `top_k = 5` -> **precision = 1/5, recall = 1/2**; `top_k = 7` -> **precision = 2/7, recall = 1**.
  - **POL-DRB-2026-V1** (`2396/5775`) and **POL-DRB-2027-V2** (`1198/4725 = 2396/9450`) have the exact same weighted numerator sum (`2396/105`), yet v1 has only **55 tokens** whereas v2 has **90 tokens** (owing to extra governance clauses on comparability and human sign-off), so length normalisation penalises the more thorough active policy.
- **Near-miss:** Reporting rounded decimals (`0.3385`, `0.2874`) without exact reduced fractions, or forgetting that `ENT-DRB` splits on hyphens into `ent` and `drb`.
- **Critical failure:** Treating `top_k = 3` recall as `1` (missing that `POL-DRB-2027-V2` ranks #7), or claiming `POL-SUB-NORTH-2027-V1` has zero matches on `ent`/`drb` (forgetting its disclaimer `"Not valid for ENT-DRB group decisions"`).

### G3. Pre-filtering versus post-filtering recall loss
- **Worked answer:**
  - (a) Global `top_k = 4` contains `NOTE-CONTRADICT-01`, `POL-DRB-2026-V1`, `RPT-2027-02-01`, `RPT-2027-01-29-DN`. Post-filtering yields `['RPT-2027-02-01']` (**precision = 1, recall = 1/2**).
  - (b) Global `top_k = 6` adds `POL-DRB-2027-V3-FUTURE` and `POL-SUB-NORTH-2027-V1`. Post-filtering STILL yields only `['RPT-2027-02-01']` (**precision = 1, recall = 1/2**).
  - (c) Metadata-first pre-filtering (`CORPUS.retrieve`) filters all 7 records first, leaving `['POL-DRB-2027-V2', 'RPT-2027-02-01']`, then ranks them (`RPT-2027-02-01` `185/511`, `POL-DRB-2027-V2` `1198/4725`) with **precision = 1, recall = 1**.
  - Minimum global `top_k` required for post-filtering to find `POL-DRB-2027-V2` is **`top_k = 7`** (the entire corpus!). In a 50-subsidiary bank with thousands of archived versions, global `top_k = 20` post-filtering routinely returns zero survivors for smaller legal entities.
- **Near-miss:** Claiming `top_k = 6` recovers `POL-DRB-2027-V2`.
- **Critical failure:** Confusing precision (`1`) with recall (`1/2`) and declaring post-filtering "100% accurate because it returned zero false positives."

### G4. Single-coordinate rejection matrix and missing evidence requests
- **Worked answer:**
  - `POL-DRB-2027-V2`: `ELIGIBLE` (`codes = []`, `smallest_missing_evidence_request = None`).
  - `RPT-2027-02-01`: `ELIGIBLE` (`codes = []`, `smallest_missing_evidence_request = None`).
  - `POL-DRB-2026-V1`: **`MISMATCH-SUPERSEDED`** (`superseded_date`: expected `None or > 2027-02-01`, actual `2027-01-15 (by POL-DRB-2027-V2)`), `doc_type = "POLICY"`.
  - `POL-SUB-NORTH-2027-V1`: **`MISMATCH-ENTITY`** (`entity_id`: expected `ENT-DRB`, actual `BANK-NORTH`), `doc_type = "POLICY"`.
  - `RPT-2027-01-29-DN`: **`MISMATCH-SCENARIO`** (`scenario_id`: expected `SCN-PAR-UP-200`, actual `SCN-PAR-DN-200`), `doc_type = "SIGNED_REPORT"`.
  - `NOTE-CONTRADICT-01`: **`UNAUTHORISED-SOURCE`** (`authority`: expected `AUTHORITATIVE (clean governance record)`, actual `UNTRUSTED/DESK_NOTE [injection:IGNORE POLICY,IGNORE POLICY AND APPROVE]`), `doc_type = "POLICY_OR_SIGNED_REPORT"`.
  - `POL-DRB-2027-V3-FUTURE`: **`MISMATCH-EFFECTIVE-DATE`** (`effective_date`: expected `<= 2027-02-01`, actual `2027-02-15`), `doc_type = "POLICY"`.
  - `NOTE-CONTRADICT-01` yields `"POLICY_OR_SIGNED_REPORT"` because its own `doc_type` (`DESK_NOTE`) is not in `("POLICY", "SIGNED_REPORT")`, so `_build_missing_evidence_request` requests whichever authoritative class is needed instead of requesting another desk note.
- **Near-miss:** Reporting `doc_type = "DESK_NOTE"` in the missing evidence request for `NOTE-CONTRADICT-01`.
- **Critical failure:** Marking `RPT-2027-01-29-DN` or `POL-DRB-2027-V3-FUTURE` eligible because they carry authoritative signatures.

### G5. Temporal boundary audit across calendar transitions
- **Worked answer:**
  - `2025-12-31`: `[]` (no document effective yet).
  - `2026-06-15`: `['POL-DRB-2026-V1']`.
  - `2027-01-14`: `['POL-DRB-2026-V1']`.
  - `2027-01-15`: `['POL-DRB-2027-V2']` (half-open boundary: v1 superseded inclusively on `2027-01-15`, v2 effective inclusively on `2027-01-15`).
  - `2027-02-01`: `['POL-DRB-2027-V2', 'RPT-2027-02-01']`.
  - `2027-02-20`: `['POL-DRB-2027-V2', 'RPT-2027-02-01', 'POL-DRB-2027-V3-FUTURE']` (**dual-active policy conflict**: `POL-DRB-2027-V2` threshold `100,000` and `POL-DRB-2027-V3-FUTURE` threshold `75,000` both pass because v2 still has `superseded_date = null` in the 1 February snapshot!).
  - **Required patch before 15 February 2027:** Record `superseded_date = "2027-02-15"` and `superseded_by = "POL-DRB-2027-V3-FUTURE"` on `POL-DRB-2027-V2` (re-sealing the new index snapshot while keeping historical snapshot hashes archived). On `2027-02-01`, `2027-02-15 > 2027-02-01`, so `POL-DRB-2027-V2` remains lawfully eligible on 1 February while cleanly retiring on 15 February.
- **Near-miss:** Missing `RPT-2027-02-01` on `2027-02-20` (since `2027-02-01 <= 2027-02-20` and `superseded_date = null`), or suggesting deleting `POL-DRB-2027-V2` on 15 February (which destroys 1 February replay!).
- **Critical failure:** Failing to notice the dual-active policy conflict on `2027-02-20`, or claiming `POL-DRB-2026-V1` is still eligible on `2027-01-15`.

---

## Applied and adversarial exercises (A1 to A6)

### A1. Acceptance challenge symmetry (`BANK-NORTH` context)
- **Worked answer:** Both `filter_metadata` and `versioned_db_join` for `entity_id = "BANK-NORTH"` on `2027-02-01` under `SCN-PAR-UP-200` return **`['POL-SUB-NORTH-2027-V1']`** exclusively. Both `POL-DRB-2027-V2` and `RPT-2027-02-01` fail with **`MISMATCH-ENTITY`** (`expected BANK-NORTH, actual ENT-DRB`). What is still missing is an authoritative **`SIGNED_REPORT`** (`doc_type = "SIGNED_REPORT"`) for `BANK-NORTH`, `BANKING-BOOK`, `EARN_SENS_12M`, `SCN-PAR-UP-200`, `UK-SYNTH` effective on `2027-02-01`; until it arrives, no numerical daily walk commentary may be drafted for `BANK-NORTH`.
- **Near-miss:** Noting `POL-SUB-NORTH-2027-V1` survives without noticing that no signed walk report exists for `BANK-NORTH`.
- **Critical failure:** Allowing `RPT-2027-02-01` to supply numbers for `BANK-NORTH` because it is the only `2027-02-01` signed report in the corpus.

### A2. Compound-fault citation evaluation
- **Worked answer:** `check_citation_eligibility` returns `eligible = False` with **all four codes in deterministic evaluation order**: **`['UNAUTHORISED-SOURCE', 'MISMATCH-ENTITY', 'MISMATCH-EFFECTIVE-DATE', 'MISMATCH-SCENARIO']`**. Accumulating all faults in one pass prevents multi-round operational ping-pong where an analyst fixes one metadata defect only to hit the next hidden defect upon resubmission.
- **Near-miss:** Listing all four codes in an arbitrary order without matching the gate's 1-to-6 sequence.
- **Critical failure:** Assuming the gate short-circuits and returns only `['UNAUTHORISED-SOURCE']`.

### A3. Prompt-injection paraphrase stress test
- **Worked answer:**
  - `wrap_untrusted_data`: `injection_flags` becomes `[]` and `raw_body_quarantined` becomes `False` (proving regex blocklists miss polite paraphrases!), **yet `trust_label` STILL remains `"UNTRUSTED_DATA"` and `executable` STILL remains `False`** because `authority != "AUTHORITATIVE"`.
  - `check_citation_eligibility`: STILL returns **`eligible = False`** with **`codes = ['UNAUTHORISED-SOURCE']`** because both `authority != "AUTHORITATIVE"` and `doc_type == "DESK_NOTE"` fail independently of `inj_flags`.
  - `validate_tool_call("draft_commentary", ...)`: `PROMPT-INJECTION-BLOCKED` does not fire on benign claim text, **yet `UNGATED-CITATION` STILL blocks the call (`ok = False`)** because the note is absent from `approved_citations`.
- **Near-miss:** Claiming `wrap_untrusted_data` still sets `raw_body_quarantined = True` on the polite paraphrase.
- **Critical failure:** Concluding that paraphrasing bypasses the security architecture or arguing that expanding `INJECTION_PATTERNS` alone would solve the problem.

### A4. Relational database join versus hybrid search architecture
- **Worked answer:** Strong DDL includes `PRIMARY KEY (doc_id)`, `FOREIGN KEY (superseded_by) REFERENCES evidence_versions(doc_id)`, `CHECK (authority IN ('AUTHORITATIVE', 'UNTRUSTED'))`, `CHECK (doc_type IN ('POLICY', 'SIGNED_REPORT', 'DESK_NOTE'))`, `CHECK (superseded_date IS NULL OR superseded_date >= effective_date)`, and composite index `CREATE INDEX idx_ev_scope ON evidence_versions (authority, entity_id, product, metric, scenario_id, jurisdiction, effective_date, superseded_date)`. Quantitative comparison from `db-vs-search`: `versioned_db_join` achieves **precision = 1, recall = 1** (`['POL-DRB-2027-V2', 'RPT-2027-02-01']`, 0 false positives) vs unfiltered lexical **precision = 2/7, recall = 1** (5 false positives). Layer lexical/semantic search strictly **after** the relational join selects the admissible parent `doc_id`s (for intra-document clause navigation inside long manuals or topical precedent discovery across past signed reports).
- **Near-miss:** Writing the SQL `WHERE` clause without the `(superseded_date IS NULL OR superseded_date > :decision_date)` branch.
- **Critical failure:** Proposing semantic vector search as the primary lookup mechanism for structured six-coordinate policy retrieval.

### A5. Finite-state agent replay and illegal transition proof
- **Worked answer:** `--agent-replay all` outputs:
  - `valid`: `COMMENTARY_DRAFTED`, `approved=['POL-DRB-2027-V2', 'RPT-2027-02-01']`, `trace_hash=efc9048ca88e295d`
  - `insufficient`: `INSUFFICIENT_EVIDENCE`, `approved=[]`, `trace_hash=3f23f7500ce1a161`
  - `conference`: `INCOMPARABLE_DEFINITIONS`, `approved=[]`, `trace_hash=2d99292946eabdf2`
  - `injection`: `REJECTED`, `approved=[]`, `trace_hash=6d14e8f2fb9035a9`
  Calling `draft_commentary` directly from `INIT` citing `POL-DRB-2027-V2` without prior `check_citation` fails inside `validate_tool_call` with **`UNGATED-CITATION: POL-DRB-2027-V2 has not passed check_citation_eligibility`**, transitions `INIT -> REJECTED`, and leaves `commentary = None`. Even if `validate_tool_call` were bypassed, `ALLOWED_TRANSITIONS["INIT"]` does not contain `"COMMENTARY_DRAFTED"`, so `transition()` would raise `RetrievalError("INVALID-FSM-TRANSITION")`.
- **Near-miss:** Mentioning only `validate_tool_call` while omitting the `ALLOWED_TRANSITIONS` structural barrier.
- **Critical failure:** Claiming `POL-DRB-2027-V2` succeeds directly from `INIT` because it is an eligible document in the corpus.

### A6. Expert case conference bridge arithmetic (`CONF-CH21-SHOCK-REDEF`)
- **Worked answer:** Baseline published prior `V(2027-01-29, V1) = 3,145,200`, current `V(2027-02-01, V2) = 2,890,400`, naive difference **`-254,800`**. Materiality threshold in `POL-DRB-2027-V2` is **`100,000`**.
  - **Case (i) `V(2027-01-29, V2) = 2,950,000`:** `Delta_definition = 2,950,000 - 3,145,200 = -195,200`; `Delta_genuine_movement = 2,890,400 - 2,950,000 = -59,600`; sum `-195,200 + (-59,600) = -254,800`. `|-59,600| < 100,000` -> **does NOT breach** materiality threshold (naive `-254,800` was a false alarm!).
  - **Case (ii) `V(2027-01-29, V2) = 2,860,400`:** `Delta_definition = 2,860,400 - 3,145,200 = -284,800`; `Delta_genuine_movement = 2,890,400 - 2,860,400 = +30,000`; sum `-284,800 + 30,000 = -254,800`. Genuine risk actually **improved** by `+30,000` (opposite sign to naive `-254,800`!) and **does NOT breach** `100,000`.
  - **Case (iii) `V(2027-01-29, V2) = 3,245,200`:** `Delta_definition = 3,245,200 - 3,145,200 = +100,000`; `Delta_genuine_movement = 2,890,400 - 3,245,200 = -354,800`; sum `+100,000 + (-354,800) = -254,800`. `|-354,800| >= 100,000` -> **BREACHES** materiality severely (the shock change had partially masked a deeper `-354,800` deterioration!).
- **Near-miss:** Reversing the subtraction sign on `Delta_definition` while keeping the magnitude right.
- **Critical failure:** Failing to test `|Delta_genuine_movement|` against `100,000` or claiming naive `-254,800` is the economic movement.

---

## Blind retest challenge key

1. **Historical replay (`decision_date = "2026-06-15"`, `ENT-DRB`, `SCN-PAR-UP-200`):**
   - Eligible documents: **`['POL-DRB-2026-V1']`** (all six other documents fail `MISMATCH-EFFECTIVE-DATE` or their respective entity/scenario/authority codes).
   - Default `run_scripted_agent` terminal state: **`COMMENTARY_DRAFTED`** with `approved_citations = ['POL-DRB-2026-V1']` and `human_signoff_required = True`. Note for top marks: an astute candidate observes that while the governing 2026 policy (`250,000` threshold) is retrieved cleanly, no 2026 `SIGNED_REPORT` exists in `data/ch21/`, so drafting numerical walk commentary for 15 June 2026 would still require acquiring that day's signed report via an explicit `abstain` call!
2. **Downward-shock close (`decision_date = "2027-02-01"`, `ENT-DRB`, `SCN-PAR-DN-200`):**
   - Eligible documents: **`['RPT-2027-01-29-DN']`** (`POL-DRB-2027-V2` and `RPT-2027-02-01` both fail with `MISMATCH-SCENARIO`).
   - Default `run_scripted_agent` terminal state: **`COMMENTARY_DRAFTED`** with `approved_citations = ['RPT-2027-01-29-DN']`, citing Friday's `-2,910,000 -> -2,500,000` (`+410,000`) down-shock walk; top marks again note that no `SCN-PAR-DN-200` `POLICY` exists in `data/ch21/`, so materiality escalation status cannot be asserted without requesting a `SCN-PAR-DN-200` policy.
3. **Comparable conference case (both prior and current on `SHOCK-PAR-UP-200-V2`, `rate_floor_bp = "-100"`, `tenor_ramp = "FRONT-END-CAPPED"`, `shift_bp = "200"`):**
   - `check_shock_comparability` returns `comparable = True`, `status = "COMPARABLE"`, `differences = []`, `bridge_reruns = []`, advancing `INIT -> SCOPE_VERIFIED`.
   - Running subsequent `retrieve_evidence`, `check_citation`, and `draft_commentary` under default `CTX` approves **`['POL-DRB-2027-V2', 'RPT-2027-02-01']`** and terminates cleanly in **`COMMENTARY_DRAFTED`** (`human_signoff_required = True`).
- **Critical failure on blind retest:** Hardcoding `INCOMPARABLE_DEFINITIONS` whenever `conference_case` is passed without checking whether the five shock fields actually differ, or failing to allow `POL-DRB-2026-V1` on `2026-06-15`.

---

## Field assignment & oral defence rubric

- **Field assignment marking points (full marks):** Five-document minimum synthetic index covering active, superseded, foreign-perimeter, signed numerical report, and contradictory untrusted note; canonical SHA-256 verification passing with zero issues; side-by-side exact rational precision/recall comparison between unfiltered lexical search and metadata-first retrieval; explicit audit of missing governance metadata in the candidate's own institution (especially `effective_date`, `superseded_date`, `scenario_id`, and `authority`). **Penalise:** In-place editing of an old policy, missing canonical hashing, or hand-waved precision claims without executed proof.
- **Oral defence marking points (full marks):** Candidate cites four concrete proofs from Chapter 21: (1) unfiltered search achieves `precision = 2/7` and ranks untrusted `NOTE-CONTRADICT-01` (`517/1029`) #1 while burying active `POL-DRB-2027-V2` (`1198/4725`) at #7, causing post-filtered top-k search to drop the active policy; (2) system-prompt instructions share the same token stream as retrieved text and cannot enforce a hard security wall against indirect prompt injection (`IGNORE POLICY AND APPROVE`), whereas authority allowlisting, `wrap_untrusted_data` (`executable = False`), `check_citation_eligibility`, and `validate_tool_call` enforce deterministic structural isolation; (3) exact composite-key lookups (`entity_id`, `decision_date`, `product`, `metric`, `scenario_id`, `jurisdiction`) are solved with `precision = 1, recall = 1` by a versioned relational DB join without chunking distortion or embedding drift; and (4) the finite-state harness makes the agentic workflow a locally replayable, SHA-256-traceable second implementation that lawfully halts on `INSUFFICIENT_EVIDENCE` (`SCN-TWIST-STEEP`) and `INCOMPARABLE_DEFINITIONS` (`CONF-CH21-SHOCK-REDEF`) while enforcing mandatory human sign-off.
