#!/usr/bin/env python3
"""Derive the Chapter 29 oracle independently of src/irr_walk/incident_recon.py.

Reads data/ch29 raw JSON fixtures directly, computes exact Fraction EV_SENS valuations for both books and
consolidated group, derives DAG reachability via independent DFS, computes canonical SHA-256 digests,
validates change classification rules, audits the broken reissue register, and checks rollback survival.
Usage: python3 tools/derive_ch29_oracle.py [--check]
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch29"


def _canon(obj):
    if isinstance(obj, F):
        return str(obj.numerator) if obj.denominator == 1 else f"{obj.numerator}/{obj.denominator}"
    if isinstance(obj, dict):
        return {str(k): _canon(v) for k, v in sorted(obj.items())}
    if isinstance(obj, (list, tuple)):
        return [_canon(x) for x in obj]
    return obj


def _sha(obj) -> str:
    txt = json.dumps(_canon(obj), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()


def _pv(balance: F, coupon: F, mat: int, rate: F) -> F:
    acc = F(0)
    for t in range(1, mat + 1):
        cf = balance * coupon + (balance if t == mat else F(0))
        acc += cf / (F(1) + rate) ** t
    return acc


def _ev_sens(book: dict, rate: F, shock_bp: int) -> F:
    sh = F(shock_bp, 10000)
    tot = F(0)
    for p in book["positions"]:
        s = F(1) if p["side"] == "asset" else F(-1)
        b, c, m = F(p["balance"]), F(p["coupon"]), int(p["maturity_years"])
        tot += s * (_pv(b, c, m, rate + sh) - _pv(b, c, m, rate))
    return tot


def _dfs_reach(edges, start):
    adj = {}
    for e in edges:
        adj.setdefault(e["source"], []).append(e["target"])
    seen = set()
    stack = [start]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for nxt in adj.get(cur, []):
            stack.append(nxt)
    return seen


def _classify(c: dict) -> str:
    if c["underlying_exposure_changed"]:
        return "ECONOMIC_CHANGE"
    if c["observation_input_changed"] and c["numeric_values_changed"]:
        return "CORRECTED_OBSERVATION"
    if not c["numeric_values_changed"]:
        return "PRESENTATION_ONLY"
    raise ValueError(f"ambiguous change {c['change_id']}")


def _frac_str(x: F) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def _round2(x: F) -> str:
    n, d = (x * 100).numerator, (x * 100).denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    sign = "-" if r < 0 else ""
    return f"{sign}{abs(r) // 100}.{abs(r) % 100:02d}"


def derive() -> dict:
    pol = json.loads((D / "policy.json").read_text(encoding="utf-8"))
    quotes = {q["quote_id"]: q for q in json.loads((D / "quotes.json").read_text(encoding="utf-8"))}
    dag = json.loads((D / "dag.json").read_text(encoding="utf-8"))
    books = json.loads((D / "books.json").read_text(encoding="utf-8"))
    outputs = json.loads((D / "outputs.json").read_text(encoding="utf-8"))
    changes = json.loads((D / "changes.json").read_text(encoding="utf-8"))
    broken = json.loads((D / "reissue_register_broken.json").read_text(encoding="utf-8"))

    shock_bp = int(pol["shock_bp"])
    fx_xtr = F(pol["fx_rates"]["XTR"])

    q_late = quotes["QT-LATE-5Y"]
    t_arr = dt.datetime.fromisoformat(q_late["arrival_time"])
    t_cut = dt.datetime.fromisoformat(q_late["cutoff_time"])
    minutes_late = int((t_arr - t_cut).total_seconds() // 60)

    r_north_v1 = F(quotes["QT-LATE-5Y"]["original_rate"])
    r_north_v2 = F(quotes["QT-LATE-5Y"]["revised_rate"])
    r_south = F(quotes["QT-XTR-5Y"]["original_rate"])

    north_v1 = _ev_sens(books["BOOK-NORTH-XTS"], r_north_v1, shock_bp)
    north_v2 = _ev_sens(books["BOOK-NORTH-XTS"], r_north_v2, shock_bp)
    south_v1 = _ev_sens(books["BOOK-SOUTH-XTR"], r_south, shock_bp)
    south_v2 = south_v1
    group_v1 = north_v1 + fx_xtr * south_v1
    group_v2 = north_v2 + fx_xtr * south_v2

    vals_v1 = {
        "BOOK-NORTH-XTS": north_v1,
        "BOOK-SOUTH-XTR": south_v1,
        "GROUP-CONSOL-20270211": group_v1,
        "ALCO-PACK-20270211": group_v1,
        "REG-RET-20270211": north_v1,
        "SUB-SOUTH-LOCAL-20270211": south_v1,
    }
    vals_v2 = {
        "BOOK-NORTH-XTS": north_v2,
        "BOOK-SOUTH-XTR": south_v2,
        "GROUP-CONSOL-20270211": group_v2,
        "ALCO-PACK-20270211": group_v2,
        "REG-RET-20270211": north_v2,
        "SUB-SOUTH-LOCAL-20270211": south_v2,
    }

    reached = _dfs_reach(dag["edges"], "QT-LATE-5Y")
    dep_outputs = sorted(o["output_id"] for o in outputs if o["output_id"] in reached)
    unaff_outputs = sorted(o["output_id"] for o in outputs if o["output_id"] not in reached)

    frozen_hashes = {}
    recipient_hashes = {}
    for o in sorted(outputs, key=lambda x: x["output_id"]):
        oid = o["output_id"]
        payload = {
            "output_id": oid,
            "version": "v1",
            "signed_at": o["signed_at"],
            "signed_by": o["signed_by"],
            "source_node": o["source_node"],
            "currency": o["currency"],
            "metric": o["metric"],
            "value": vals_v1[oid],
            "recipients": list(o["recipients"]),
        }
        frozen_hashes[oid] = _sha(payload)
        recipient_hashes[oid] = _sha(list(o["recipients"]))
    freeze_seal = _sha(frozen_hashes)

    broken_reissue = {e["output_id"] for e in broken["entries"] if e["action"] == "REISSUE"}
    broken_missing = sorted(set(dep_outputs) - broken_reissue)

    return {
        "incident_id": pol["incident_id"],
        "late_quote": {
            "quote_id": "QT-LATE-5Y",
            "minutes_after_cutoff": minutes_late,
            "rate_delta_bp": _frac_str((r_north_v2 - r_north_v1) * F(10000)),
        },
        "dag": {
            "dependent_outputs": dep_outputs,
            "unaffected_outputs": unaff_outputs,
        },
        "valuations_exact": {
            k: {
                "v1": _frac_str(vals_v1[k]),
                "v2": _frac_str(vals_v2[k]),
                "delta": _frac_str(vals_v2[k] - vals_v1[k]),
                "v1_2dp": _round2(vals_v1[k]),
                "v2_2dp": _round2(vals_v2[k]),
                "delta_2dp": _round2(vals_v2[k] - vals_v1[k]),
            }
            for k in sorted(vals_v1)
        },
        "freeze": {
            "snapshot_hashes": frozen_hashes,
            "recipient_hashes": recipient_hashes,
            "freeze_seal_sha256": freeze_seal,
        },
        "classifications": {c["change_id"]: _classify(c) for c in changes},
        "broken_register_missing": broken_missing,
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch29/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok_stored = stored == fresh
    print(f"stored oracle equals fresh derivation: {ok_stored}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import incident_recon as ir

    eng = ir.IncidentRecon(D)
    checks = []

    q = eng.late_quote_summary()
    checks.append(("late_quote", q["minutes_after_cutoff"] == fresh["late_quote"]["minutes_after_cutoff"]
                   and _frac_str(q["rate_delta_bp"]) == fresh["late_quote"]["rate_delta_bp"]))

    checks.append(("dag_dependent", eng.dependent_outputs() == fresh["dag"]["dependent_outputs"]))
    checks.append(("dag_unaffected", eng.unaffected_outputs() == fresh["dag"]["unaffected_outputs"]))

    v1 = eng.evaluate_state(use_revised=False)
    v2 = eng.evaluate_state(use_revised=True)
    val_ok = all(
        _frac_str(v1[k]) == spec["v1"]
        and _frac_str(v2[k]) == spec["v2"]
        and _frac_str(v2[k] - v1[k]) == spec["delta"]
        for k, spec in fresh["valuations_exact"].items()
    )
    checks.append(("valuations_exact", val_ok))

    frozen = eng.freeze_v1()
    freeze_ok = (
        frozen["freeze_seal_sha256"] == fresh["freeze"]["freeze_seal_sha256"]
        and {k: s["sha256"] for k, s in frozen["snapshots"].items()} == fresh["freeze"]["snapshot_hashes"]
        and {k: s["recipients_sha256"] for k, s in frozen["snapshots"].items()} == fresh["freeze"]["recipient_hashes"]
    )
    checks.append(("freeze_hashes", freeze_ok))

    # Guard: reissue without freeze must raise UnfrozenHistoryError
    unfrozen_rejected = False
    try:
        eng.execute_reissue(eng.repair_reissue_register(eng.broken_register), frozen_archive=None)
    except ir.UnfrozenHistoryError as exc:
        unfrozen_rejected = exc.code == "UNFROZEN-HISTORY-REJECTED"
    checks.append(("unfrozen_rejected", unfrozen_rejected))

    cls_map = {c["change_id"]: c["category"] for c in eng.classify_all_changes()}
    checks.append(("classifications", cls_map == fresh["classifications"]))

    # Presentation-only edit must never trigger economic restatement
    pres_blocked = False
    try:
        ir.guard_economic_restatement(eng.changes[2])
    except ir.PresentationRestatementError:
        pres_blocked = True
    checks.append(("presentation_blocked", pres_blocked))

    broken_audit = eng.audit_reissue_register(eng.broken_register)
    checks.append((
        "broken_register_audit",
        (not broken_audit["signoff_allowed"])
        and broken_audit["missing_dependent"] == fresh["broken_register_missing"]
        and any(i["code"] == "MISSING-DEPENDENT-REISSUE" for i in broken_audit["issues"]),
    ))

    repaired = eng.repair_reissue_register(eng.broken_register)
    repaired_audit = eng.audit_reissue_register(repaired)
    checks.append((
        "repaired_register_audit",
        repaired_audit["signoff_allowed"]
        and repaired_audit["scheduled_reissue"] == fresh["dag"]["dependent_outputs"],
    ))

    rb = eng.simulate_rollback(frozen)
    checks.append((
        "rollback_survival",
        rb["freeze_seal_intact"]
        and rb["archive_hashes_intact"]
        and rb["recipients_intact"]
        and rb["active_matches_frozen_v1"]
        and rb["post_freeze_seal_sha256"] == fresh["freeze"]["freeze_seal_sha256"],
    ))

    all_ok = ok_stored and all(flag for _, flag in checks)
    for name, flag in checks:
        print(f"  check {name:<25}: {flag}")
    print(f"CH29 ORACLE CHECK: {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
