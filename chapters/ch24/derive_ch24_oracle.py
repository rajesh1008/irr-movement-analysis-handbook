#!/usr/bin/env python3
"""Derive the Chapter 24 oracle independently of src/irr_walk/controls.py.

Reads data/ch24/* directly using only the Python standard library (csv, hashlib, json, datetime, fractions).
Independently computes:
- Canonical SHA-256 hashes of all five input slots (POSITIONS, CURVES, ASSUMPTIONS, FX, METHOD) and the aggregate manifest hash.
- Walk arithmetic (opening, drivers, closing, movement, residual, breach excess, suspected breach).
- Post-precheck stale-curve mutation detection (STALE-SIGN-OFF-BLOCKED) and provisional exception breach route.
- Idempotent escalation delivery under lost ACK on attempt 1 (exactly 1 logical escalation retained) vs naive non-idempotent retry (2 duplicates).
- Mid-day role change SoD violation (A.PATEL self-approval) and revoked authority (R.GOMEZ).
- Downstream dependency fallback evaluation (FALLBACK-ACTIVE vs DEPENDENCY-HARD-STOP).
- Crash recovery log reconciliation (which exact release version and hash was actually delivered vs crashed/aborted).
- RCSA control workpaper exact Fraction totals (inherent, nominal residual, adjusted residual, stale-evidence exposure gap).
- SR 26-2 (April 2026, footnote 3) governance scope counts and violation check.

With --check, also verifies that mutating each of the 5 input slots in turn forces the engine to block with STALE-SIGN-OFF-BLOCKED.
Usage: python3 tools/derive_ch24_oracle.py [--check]
"""
import csv
import datetime as dt
import hashlib
import json
import shutil
import sys
import tempfile
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch24"
SLOTS = {
    "POSITIONS": "positions.csv",
    "CURVES": "curves.csv",
    "ASSUMPTIONS": "assumptions.csv",
    "FX": "fx.csv",
    "METHOD": "method.csv",
}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canon_csv_hash(path: Path) -> str:
    with open(path, newline="", encoding="utf-8") as fh:
        rdr = csv.DictReader(fh)
        fields = list(rdr.fieldnames or [])
        lines = []
        for r in rdr:
            cells = []
            for f in fields:
                v = str(r[f]).strip()
                try:
                    fr = F(v)
                    cells.append(f"{fr.numerator}/{fr.denominator}" if fr.denominator != 1 else str(fr.numerator))
                except (ValueError, ZeroDivisionError):
                    cells.append(v)
            lines.append("|".join(cells))
    return _sha(f"HEADER|{'|'.join(fields)}\n" + "\n".join(sorted(lines)) + "\n")


def _manifest_hash(slot_hashes: dict, pack_id: str, release_version: str) -> str:
    lines = [f"{k}|{slot_hashes[k]}" for k in sorted(slot_hashes)]
    lines.append(f"PACK|{pack_id}")
    lines.append(f"RELEASE|{release_version}")
    return _sha("\n".join(lines) + "\n")


def derive() -> dict:
    pol = json.loads((D / "policy.json").read_text(encoding="utf-8"))
    walk = json.loads((D / "walk_candidate.json").read_text(encoding="utf-8"))

    slot_hashes = {s: _canon_csv_hash(D / fn) for s, fn in SLOTS.items()}
    stale_curve_hash = _canon_csv_hash(D / "curves_stale_postcheck.csv")
    v1_manifest = _manifest_hash(slot_hashes, walk["pack_id"], walk["release_version"])
    v2_manifest = _manifest_hash(slot_hashes, walk["pack_id"], "REL-2027-03-15-v2")
    stale_slots = dict(slot_hashes, CURVES=stale_curve_hash)
    stale_manifest = _manifest_hash(stale_slots, walk["pack_id"], walk["release_version"])

    opening = F(walk["opening_xts"])
    drivers = sum((F(v) for v in walk["drivers_xts"].values()), F(0))
    closing = F(walk["closing_xts"])
    movement = closing - opening
    residual = closing - (opening + drivers)
    limit = F(walk["limit_xts"])
    breach_excess = max(F(0), limit - closing)
    suspected_breach = closing < limit or abs(movement) > F(pol["limits"]["single_day_move_breach_xts"])

    # Exception breach idempotency key
    idem_key = "ESC-" + _sha(f"{walk['business_date']}|{walk['pack_id']}|{walk['breach_type']}|{walk['release_version']}-EXCEPTION")[:16]

    # Dependency outcomes
    max_age = F(pol["fallback"]["max_prior_curve_age_hours"])
    deps = {}
    for r in csv.DictReader(open(D / "dependencies.csv", encoding="utf-8")):
        age = F(r["prior_signed_age_hours"])
        if r["live_status"] == "HEALTHY":
            deps[r["dependency_id"]] = {"action": "NORMAL_LIVE", "code": "LIVE-OK", "blocked": False}
        elif age <= max_age:
            deps[r["dependency_id"]] = {"action": "DETERMINISTIC_FALLBACK", "code": "FALLBACK-ACTIVE", "blocked": False}
        else:
            deps[r["dependency_id"]] = {"action": "HARD_STOP", "code": "DEPENDENCY-HARD-STOP", "blocked": True}

    # Crash recovery log reconciliation
    rec_rows = sorted(csv.DictReader(open(D / "recovery_log.csv", encoding="utf-8")), key=lambda x: (int(x["seq"]), x["timestamp"]))
    by_rel = {}
    for r in rec_rows:
        by_rel.setdefault(r["release_version"], []).append(r)
    delivered = {}
    aborted = []
    for rv, evs in by_rel.items():
        del_evs = [e for e in evs if e["phase"] == "RELEASE_DELIVERED" and e["receiver_receipt_id"]]
        crashed = any(e["phase"] == "CRASH_DETECTED" for e in evs)
        if del_evs:
            delivered[evs[0]["pack_id"]] = {
                "release_version": rv,
                "manifest_hash": del_evs[-1]["manifest_hash"],
                "receiver_receipt_id": del_evs[-1]["receiver_receipt_id"],
            }
        elif crashed:
            aborted.append(rv)

    # RCSA exact Fractions
    stale_credit = F(pol["rcsa"]["stale_evidence_credit_factor"])
    inh_tot = nom_tot = adj_tot = F(0)
    stale_ids = []
    by_type = {}
    for r in csv.DictReader(open(D / "rcsa_workpaper.csv", encoding="utf-8")):
        inh = F(r["inherent_exposure_xts"])
        red = F(r["reduction_factor"])
        stale = r["evidence_date"] < r["last_process_change_date"]
        nom = inh * (F(1) - red)
        eff = red * stale_credit if stale else red
        adj = inh * (F(1) - eff)
        inh_tot += inh
        nom_tot += nom
        adj_tot += adj
        if stale:
            stale_ids.append(r["control_id"])
        by_type[r["control_type"]] = by_type.get(r["control_type"], 0) + 1

    # SR 26-2 (April 2026, footnote 3) governance counts
    gov_counts = {}
    for r in csv.DictReader(open(D / "governance_inventory.csv", encoding="utf-8")):
        gov_counts[r["category"]] = gov_counts.get(r["category"], 0) + 1

    return {
        "slot_hashes": slot_hashes,
        "stale_curve_hash": stale_curve_hash,
        "v1_manifest_hash": v1_manifest,
        "v2_manifest_hash": v2_manifest,
        "stale_manifest_hash": stale_manifest,
        "walk": {
            "opening_xts": str(opening),
            "drivers_total_xts": str(drivers),
            "closing_xts": str(closing),
            "movement_xts": str(movement),
            "residual_xts": str(residual),
            "limit_xts": str(limit),
            "breach_excess_xts": str(breach_excess),
            "suspected_breach": suspected_breach,
        },
        "stale_mutation": {
            "block_code": "STALE-SIGN-OFF-BLOCKED",
            "exit_code": 2,
            "mutated_slots": ["CURVES"],
            "exception_breach_code": "EXCEPTION-BREACH-NOTIFIED",
            "idempotency_key": idem_key,
            "within_breach_cutoff": pol["clock_policy"]["approval_time"] <= pol["clock_policy"]["breach_notification_cutoff"],
        },
        "lost_ack": {
            "idempotent_logical_count": 1,
            "idempotent_attempts": 2,
            "naive_non_idempotent_logical_count": 2,
        },
        "role_change": {
            "self_approval_code": "SOD-VIOLATION",
            "revoked_approver_code": "AUTHORITY-REVOKED",
            "independent_approver_ok": True,
        },
        "dependencies": deps,
        "recovery": {
            "total_events": len(rec_rows),
            "aborted_versions": sorted(aborted),
            "latest_delivered_by_pack": delivered,
            "v2_matches_live_clean_hash": delivered["PACK-2027-03-15"]["manifest_hash"] == v2_manifest,
        },
        "rcsa": {
            "control_count": sum(by_type.values()),
            "by_control_type": by_type,
            "stale_controls": stale_ids,
            "total_inherent_xts": str(inh_tot),
            "total_nominal_residual_xts": str(nom_tot),
            "total_adjusted_residual_xts": str(adj_tot),
            "total_stale_exposure_gap_xts": str(adj_tot - nom_tot),
        },
        "governance": {
            "component_count": sum(gov_counts.values()),
            "counts_by_category": gov_counts,
            "in_sr_26_2_count": gov_counts.get("TRADITIONAL_QUANT_MODEL", 0),
            "excluded_footnote_3_count": gov_counts.get("GENERATIVE_OR_AGENTIC_ASSISTANT", 0),
        },
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch24/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh
    print(f"stored oracle equals fresh independent derivation: {ok}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import controls as ctl

    cp = ctl.ControlPlane(D)
    pre = cp.run_precheck()
    clean_rel = cp.approve_and_release(pre)
    stale_rel = cp.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})

    eng = True
    eng &= pre["status"] == "PRECHECK_PASS"
    eng &= pre["slot_hashes"] == fresh["slot_hashes"]
    eng &= pre["manifest_hash"] == fresh["v1_manifest_hash"]
    eng &= str(pre["breach_excess_xts"]) == fresh["walk"]["breach_excess_xts"]
    eng &= clean_rel["status"] == "RELEASED" and clean_rel["exit_code"] == 0
    eng &= stale_rel["status"] == "BLOCKED" and stale_rel["block_code"] == "STALE-SIGN-OFF-BLOCKED"
    eng &= stale_rel["exit_code"] == 2 and stale_rel["mutated_slots"] == ["CURVES"]
    eng &= stale_rel["exception_breach_route"]["code"] == "EXCEPTION-BREACH-NOTIFIED"
    eng &= stale_rel["exception_breach_route"]["idempotency_key"] == fresh["stale_mutation"]["idempotency_key"]
    print(f"  precheck, clean release, stale mutation block & exception breach route match oracle: {eng}")

    # Idempotent vs non-idempotent lost-ACK check
    exc = stale_rel["exception_breach_route"]
    esc_idemp = ctl.deliver_escalation(exc, lost_ack_attempts=(1,), idempotent=True)
    esc_naive = ctl.deliver_escalation(exc, lost_ack_attempts=(1,), idempotent=False)
    lost_ok = (
        esc_idemp["logical_escalation_count"] == 1
        and esc_idemp["exactly_one_retained"]
        and esc_idemp["attempts"] == 2
        and esc_naive["logical_escalation_count"] == 2
    )
    eng &= lost_ok
    print(f"  lost-ACK escalation idempotency (=1) vs naive (=2): {lost_ok}")

    # Role change & SoD check
    self_rel = cp.approve_and_release(pre, approver_id="A.PATEL")
    rev_rel = cp.approve_and_release(pre, approver_id="R.GOMEZ")
    sod_ok = self_rel["block_code"] == "SOD-VIOLATION" and rev_rel["block_code"] == "AUTHORITY-REVOKED"
    eng &= sod_ok
    print(f"  SoD self-approval and revoked-authority blocks match oracle: {sod_ok}")

    # Dependencies, recovery, RCSA, governance
    deps = {d["dependency_id"]: {"action": d["action"], "code": d["code"], "blocked": d["blocked"]} for d in cp.evaluate_dependencies()}
    rec = cp.reconcile_recovery_log()
    rcsa = cp.evaluate_rcsa()
    gov = cp.classify_governance()

    sub_ok = (
        deps == fresh["dependencies"]
        and sorted(rec["aborted_versions"]) == fresh["recovery"]["aborted_versions"]
        and rec["latest_delivered_by_pack"]["PACK-2027-03-15"]["release_version"] == "REL-2027-03-15-v2"
        and rec["latest_delivered_by_pack"]["PACK-2027-03-15"]["manifest_hash"] == fresh["v2_manifest_hash"]
        and rcsa["stale_controls"] == fresh["rcsa"]["stale_controls"]
        and str(rcsa["total_inherent_xts"]) == fresh["rcsa"]["total_inherent_xts"]
        and str(rcsa["total_nominal_residual_xts"]) == fresh["rcsa"]["total_nominal_residual_xts"]
        and str(rcsa["total_adjusted_residual_xts"]) == fresh["rcsa"]["total_adjusted_residual_xts"]
        and str(rcsa["total_stale_exposure_gap_xts"]) == fresh["rcsa"]["total_stale_exposure_gap_xts"]
        and gov["in_sr_26_2_count"] == fresh["governance"]["in_sr_26_2_count"]
        and gov["excluded_footnote_3_count"] == fresh["governance"]["excluded_footnote_3_count"]
        and gov["clean"]
    )
    eng &= sub_ok
    print(f"  dependencies, recovery log, RCSA exact Fractions, SR 26-2 governance match oracle: {sub_ok}")

    # Mutation check: mutate each of the 5 input slots in turn and assert STALE-SIGN-OFF-BLOCKED
    n_mut = 0
    for slot, fname in SLOTS.items():
        tmp = Path(tempfile.mkdtemp())
        try:
            mut_path = tmp / fname
            text = (D / fname).read_text(encoding="utf-8")
            lines = text.splitlines()
            # Mutate the last row's last field slightly
            parts = lines[-1].split(",")
            parts[-1] = parts[-1] + "-MUT"
            lines[-1] = ",".join(parts)
            mut_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            res = cp.approve_and_release(pre, live_slot_overrides={slot: mut_path})
            if res["block_code"] == "STALE-SIGN-OFF-BLOCKED" and res["mutated_slots"] == [slot] and res["exit_code"] == 2:
                n_mut += 1
        finally:
            shutil.rmtree(tmp)
    mut_ok = n_mut == len(SLOTS)
    eng &= mut_ok
    print(f"  mutating each of the {len(SLOTS)} input slots blocks with STALE-SIGN-OFF-BLOCKED: {n_mut}/{len(SLOTS)} ({mut_ok})")

    ok = ok and eng
    print(f"CH24 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
