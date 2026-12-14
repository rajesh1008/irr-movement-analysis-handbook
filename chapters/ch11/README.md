# Chapter 11: Snapshot Lineage

Companion code, lab probes, independent oracle, and tests for **Chapter 11** of *The Interest Rate Risk Movement Analysis Handbook* by Rajesh Ranjan Mahapatra.

## Files Included Here
- `lineage.py`
- `ch11_lineage.py`
- `derive_ch11_oracle.py`
- `test_lineage.py`

## Run From Repository Root
```bash
PYTHONPATH=src python3 labs/ch11_lineage.py key-answers
PYTHONPATH=src python3 tools/derive_ch11_oracle.py --check
PYTHONPATH=src python3 -m pytest -q tests/test_lineage.py
```
