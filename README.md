# The Interest Rate Risk Movement Analysis Handbook — Companion Code Repository

Author: **Rajesh Ranjan Mahapatra** · AI Practitioner Playbooks, Book 01

Complete, zero-dependency Python standard-library companion code, SQL schemas, deterministic synthetic fixtures, **1,192+ unit and regression tests**, **30 independent domain oracles**, and separated assessor keys organised chapter by chapter across all **30 chapters** and **6 applied examinations**.

## Quick Start
```bash
python3 starter.py
PYTHONPATH=src python3 -m pytest -q
PYTHONPATH=src python3 -m irr_walk walk data/opening_case/walk_open.json --trace
```

## Chapterwise Code Map

| Chapter | Title | Folder | Engine, Lab & Oracle |
|---|---|---|---|
| 01 | A Deposit Funds a Loan | [`chapters/ch01/`](chapters/ch01/) | `starter.py`, `engine.py`, `workflow.py`, `dual_metric.py` ... |
| 02 | Two Clocks for Rates | [`chapters/ch02/`](chapters/ch02/) | `two_clocks.py`, `ch02_two_clocks.py`, `derive_ch02_oracle.py`, `test_two_clocks.py` |
| 03 | Read a Daily Risk Sheet | [`chapters/ch03/`](chapters/ch03/) | `risk_sheet.py`, `ch03_risk_sheet.py`, `derive_ch03_oracle.py`, `test_risk_sheet.py` |
| 04 | What Counts as a Walk | [`chapters/ch04/`](chapters/ch04/) | `walk_ledger.py`, `ch04_walk_ledger.py`, `derive_ch04_oracle.py`, `test_walk_ledger.py` |
| 05 | The Close Calendar | [`chapters/ch05/`](chapters/ch05/) | `close_calendar.py`, `ch05_close_calendar.py`, `derive_ch05_oracle.py`, `test_close_calendar.py` |
| 06 | Positions and Cash Flows | [`chapters/ch06/`](chapters/ch06/) | `cash_flows.py`, `ch06_cash_flows.py`, `derive_ch06_oracle.py`, `test_cash_flows.py` |
| 07 | Curves and Scenarios | [`chapters/ch07/`](chapters/ch07/) | `curves.py`, `ch07_curves.py`, `derive_ch07_oracle.py`, `test_curves.py` |
| 08 | Behavioural Assumptions | [`chapters/ch08/`](chapters/ch08/) | `behaviour.py`, `ch08_behaviour.py`, `derive_ch08_oracle.py`, `test_behaviour.py` |
| 09 | The Earnings Exposure Engine | [`chapters/ch09/`](chapters/ch09/) | `earnings.py`, `ch09_earnings.py`, `derive_ch09_oracle.py`, `test_earnings.py` |
| 10 | Economic Value Sensitivity | [`chapters/ch10/`](chapters/ch10/) | `value.py`, `ch10_value.py`, `derive_ch10_oracle.py`, `test_value.py` |
| 11 | Snapshot Lineage | [`chapters/ch11/`](chapters/ch11/) | `lineage.py`, `ch11_lineage.py`, `derive_ch11_oracle.py`, `test_lineage.py` |
| 12 | Exact Bridge Arithmetic | [`chapters/ch12/`](chapters/ch12/) | `bridge.py`, `ch12_bridge.py`, `derive_ch12_oracle.py`, `test_bridge.py` |
| 13 | Counterfactual Reruns | [`chapters/ch13/`](chapters/ch13/) | `counterfactual.py`, `ch13_counterfactual.py`, `derive_ch13_oracle.py`, `test_counterfactual.py` |
| 14 | Interactions and Ordering | [`chapters/ch14/`](chapters/ch14/) | `interactions.py`, `ch14_interactions.py`, `derive_ch14_oracle.py`, `test_interactions.py` |
| 15 | Aggregation Traps | [`chapters/ch15/`](chapters/ch15/) | `aggregation.py`, `ch15_aggregation.py`, `derive_ch15_oracle.py`, `derive_part3_exam_oracle.py` ... |
| 16 | Baselines for Anomaly Detection | [`chapters/ch16/`](chapters/ch16/) | `baselines.py`, `ch16_baselines.py`, `derive_ch16_oracle.py`, `test_baselines.py` |
| 17 | Desk Triage | [`chapters/ch17/`](chapters/ch17/) | `triage.py`, `ch17_triage.py`, `derive_ch17_oracle.py`, `test_triage.py` |
| 18 | Root-Cause Evidence | [`chapters/ch18/`](chapters/ch18/) | `rootcause.py`, `ch18_rootcause.py`, `derive_ch18_oracle.py`, `test_rootcause.py` |
| 19 | Data Revision and Restatement | [`chapters/ch19/`](chapters/ch19/) | `restatement.py`, `ch19_restatement.py`, `derive_ch19_oracle.py`, `test_restatement.py` |
| 20 | A Daily Case Engine | [`chapters/ch20/`](chapters/ch20/) | `case_engine.py`, `ch20_case_engine.py`, `derive_ch20_oracle.py`, `test_case_engine.py` |
| 21 | Evidence Retrieval | [`chapters/ch21/`](chapters/ch21/) | `evidence_retrieval.py`, `ch21_retrieval.py`, `derive_ch21_oracle.py`, `test_evidence_retrieval.py` |
| 22 | Commentary Generation | [`chapters/ch22/`](chapters/ch22/) | `commentary.py`, `ch22_commentary.py`, `derive_ch22_oracle.py`, `test_commentary.py` |
| 23 | Alert Evaluation | [`chapters/ch23/`](chapters/ch23/) | `alert_eval.py`, `ch23_alert_eval.py`, `derive_ch23_oracle.py`, `test_alert_eval.py` |
| 24 | Operating Controls | [`chapters/ch24/`](chapters/ch24/) | `controls.py`, `ch24_controls.py`, `derive_ch24_oracle.py`, `test_controls.py` |
| 25 | Desk Adoption | [`chapters/ch25/`](chapters/ch25/) | `adoption.py`, `ch25_adoption.py`, `derive_ch25_oracle.py`, `test_adoption.py` |
| 26 | Implausibly Quiet Day | [`chapters/ch26/`](chapters/ch26/) | `quiet_day.py`, `ch26_quiet_day.py`, `derive_ch26_oracle.py`, `test_quiet_day.py` |
| 27 | Two Books of Business | [`chapters/ch27/`](chapters/ch27/) | `currency_bridge.py`, `ch27_currency_bridge.py`, `derive_ch27_oracle.py`, `test_currency_bridge.py` |
| 28 | Reviewer's Challenge | [`chapters/ch28/`](chapters/ch28/) | `method_challenge.py`, `ch28_challenge.py`, `derive_ch28_oracle.py`, `test_method_challenge.py` |
| 29 | Incident Reconstruction | [`chapters/ch29/`](chapters/ch29/) | `incident_recon.py`, `ch29_incident.py`, `derive_ch29_oracle.py`, `test_incident_recon.py` |
| 30 | Capstone Daily Walk | [`chapters/ch30/`](chapters/ch30/) | `capstone.py`, `ch30_capstone.py`, `derive_ch30_oracle.py`, `test_capstone.py` |
