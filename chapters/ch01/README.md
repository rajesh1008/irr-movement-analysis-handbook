# Chapter 1: A Deposit Funds a Loan

Companion code, lab probes, independent oracle, and tests for **Chapter 1** of *The Interest Rate Risk Movement Analysis Handbook* by Rajesh Ranjan Mahapatra.

## Files Included Here
- `starter.py`
- `engine.py`
- `workflow.py`
- `dual_metric.py`
- `lab1.py`
- `advanced_interaction.py`
- `derive_oracle.py`
- `sql_oracle_check.py`
- `test_ch01_four_corners.py`

## Run From Repository Root
```bash
python3 starter.py
PYTHONPATH=src python3 tools/derive_oracle.py --check
PYTHONPATH=src python3 -m pytest -q tests/test_ch01_four_corners.py
```
