# Chapter 29: Incident Reconstruction

Companion code, lab probes, independent oracle, and tests for **Chapter 29** of *The Interest Rate Risk Movement Analysis Handbook* by Rajesh Ranjan Mahapatra.

## Files Included Here
- `incident_recon.py`
- `ch29_incident.py`
- `derive_ch29_oracle.py`
- `test_incident_recon.py`

## Run From Repository Root
```bash
PYTHONPATH=src python3 labs/ch29_incident.py key-answers
PYTHONPATH=src python3 tools/derive_ch29_oracle.py --check
PYTHONPATH=src python3 -m pytest -q tests/test_incident_recon.py
```
