# Chapter 27: Two Books of Business

Companion code, lab probes, independent oracle, and tests for **Chapter 27** of *The Interest Rate Risk Movement Analysis Handbook* by Rajesh Ranjan Mahapatra.

## Files Included Here
- `currency_bridge.py`
- `ch27_currency_bridge.py`
- `derive_ch27_oracle.py`
- `test_currency_bridge.py`

## Run From Repository Root
```bash
PYTHONPATH=src python3 labs/ch27_currency_bridge.py key-answers
PYTHONPATH=src python3 tools/derive_ch27_oracle.py --check
PYTHONPATH=src python3 -m pytest -q tests/test_currency_bridge.py
```
