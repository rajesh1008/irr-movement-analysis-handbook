#!/usr/bin/env python3
"""Derive the Chapter 20 oracle independently of src/irr_walk/case_engine.py.

Reads data/ch20/policy.json, alerts.json, investigation4.json, event_log.jsonl, and data/hidden_case/author_case_packet.json
directly. Computes 5-tuple incident fingerprints via hashlib.sha256, deduplication counts, recurrence occurrence IDs,
two-level routing outcomes with exact Decimal arithmetic, hash-chain verification over the JSONL log, and control outcomes
(expired suppression re-arming, absent owner escalation, absent approver deputy routing, automated closure rejection).

Usage: python3 tools/derive_ch20_oracle.py [--check]
"""
import hashlib
import json
import sys
import tempfile
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D20 = ROOT / "data" / "ch20"
HIDDEN = ROOT / "data" / "hidden_case" / "author_case_packet.json"
GENESIS = "0" * 64


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fp(comparable_pair, perimeter, incident_type, source_version, consumer):
    key = "|".join([comparable_pair, perimeter, incident_type, source_version, consumer])
    h = sha(key)
    return key, h


def cid_of(fp_hash: str, occ: int) -> str:
    return f"CASE-{fp_hash[:10].upper()}-O{occ:02d}"


def verify_jsonl(path: Path):
    lines = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    prev = GENESIS
    ok = True
    for i, rec in enumerate(lines, start=1):
        if rec["seq"] != i or rec["prev_hash"] != prev:
            ok = False
        body = {
            "seq": rec["seq"],
            "event_type": rec["event_type"],
            "timestamp": rec["timestamp"],
            "payload": rec["payload"],
            "prev_hash": rec["prev_hash"],
        }
        if sha(canon(body)) != rec["event_hash"]:
            ok = False
        prev = rec["event_hash"]
    return ok, len(lines), prev


def derive():
    pol = json.loads((D20 / "policy.json").read_text(encoding="utf-8"))
    alerts = json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))
    inv4 = json.loads((D20 / "investigation4.json").read_text(encoding="utf-8"))
    hidden = json.loads(HIDDEN.read_text(encoding="utf-8"))

    # 1. Independently collapse alerts by 5-tuple fingerprint
    by_fp = {}
    for a in alerts:
        key, h = fp(a["comparable_pair"], a["perimeter"], a["incident_type"], a["source_version"], a["consumer"])
        entry = by_fp.setdefault(h, {
            "fingerprint_key": key,
            "fingerprint_hash": h,
            "case_id_o1": cid_of(h, 1),
            "case_id_o2": cid_of(h, 2),
            "notice_count": 0,
            "receipt_ids": [],
            "signed_delta": str(F(a["signed_delta"])),
            "incident_type": a["incident_type"],
            "consumer": a["consumer"],
        })
        if a["receipt_id"] not in entry["receipt_ids"]:
            entry["receipt_ids"].append(a["receipt_id"])
            entry["notice_count"] += 1

    # 2. Independently compute Investigation 4 two-level routing
    moves = {k: Decimal(str(v)) for k, v in sorted(inv4["local_moves"].items())}
    lt = Decimal(str(inv4["local_trigger"]))
    gt = Decimal(str(inv4["group_trigger"]))
    g_delta = sum(moves.values(), Decimal(0))
    g_status = "suppressed" if inv4.get("suppress_group_alert") else ("raised" if abs(g_delta) >= gt else "below_trigger")
    inv4_local = []
    for ent, d in moves.items():
        if abs(d) >= lt:
            key, h = fp(f"{inv4['business_date']}:{inv4['group_id']}:{ent}", ent, "LOCAL-OFFSET-BREACH", inv4["source_version"], inv4["consumer"])
            inv4_local.append({
                "entity_id": ent,
                "signed_delta": str(d),
                "case_id": cid_of(h, 1),
                "fingerprint_hash": h,
                "group_bridge_ref": f"GB-{inv4['group_id']}",
                "preserved_when_group_suppressed": True,
            })

    # 3. Independently evaluate hidden_case packet
    h_moves = {k: Decimal(str(v)) for k, v in sorted(hidden["local_moves"].items())}
    h_lt = Decimal(str(hidden["local_trigger"]))
    h_delta = sum(h_moves.values(), Decimal(0))
    h_local = sorted(ent for ent, d in h_moves.items() if abs(d) >= h_lt)

    # 4. Independently verify event_log.jsonl chain
    log_ok, log_len, log_tip = verify_jsonl(D20 / "event_log.jsonl")

    # 5. Control expectations
    rst1_fp = fp("PACK-2027-02-02:F-0202v1->F-0202v2", "GROUP", "RESTATEMENT-NOTICE", "F-0202v2", "SUPERVISORY-RETURN")[1]
    rst2_fp = fp("PACK-2027-02-09:F-0209v1->F-0209v2", "GROUP", "RESTATEMENT-NOTICE", "F-0209v2", "SUPERVISORY-RETURN")[1]

    return {
        "morning_alert_case_count": len(by_fp),
        "morning_total_case_count": len(by_fp) + len(inv4_local),
        "dedup_rst001": {
            "case_id": cid_of(rst1_fp, 1),
            "recurrence_case_id": cid_of(rst1_fp, 2),
            "notice_count": by_fp[rst1_fp]["notice_count"],
            "receipt_ids": by_fp[rst1_fp]["receipt_ids"],
            "signed_delta": by_fp[rst1_fp]["signed_delta"],
        },
        "rst002": {
            "case_id": cid_of(rst2_fp, 1),
            "notice_count": by_fp[rst2_fp]["notice_count"],
            "signed_delta": by_fp[rst2_fp]["signed_delta"],
        },
        "alert_cases": {v["case_id_o1"]: v for v in sorted(by_fp.values(), key=lambda x: x["case_id_o1"])},
        "investigation4": {
            "bridge_id": f"GB-{inv4['group_id']}",
            "group_delta": str(g_delta),
            "group_alert_status": g_status,
            "local_trigger": str(lt),
            "local_cases": inv4_local,
        },
        "hidden_case": {
            "case_id": hidden["case_id"],
            "group_delta": str(h_delta),
            "local_entities": h_local,
            "local_count": len(h_local),
        },
        "event_log": {
            "chain_valid": log_ok,
            "event_count": log_len,
            "tip_hash": log_tip,
        },
        "controls": {
            "desk_lead": pol["desk_lead"],
            "deputy_approver": pol["deputy_approver"],
            "automated_closure_allowed": pol["automated_closure_allowed"],
            "automated_closure_code": "AUTOMATED-CLOSURE-FORBIDDEN",
            "owner_absent_code": "OWNER-ABSENT-ESCALATED",
            "approver_absent_code": "APPROVER-ABSENT-BLOCKED",
            "suppression_rearm_code": "SUPPRESSION-EXPIRED-REARMED",
        },
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D20 / "oracle.json").write_text(json.dumps(fresh, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch20/oracle.json")
        return 0

    stored = json.loads((D20 / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh
    print(f"stored oracle equals a fresh derivation: {ok}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import case_engine as ce

    eng = ce.load_morning_engine(D20)
    replayed = ce.CaseEngine.replay_log(D20 / "policy.json", D20 / "event_log.jsonl")

    checks = []
    # 1. Queue count & dedup
    c1 = (
        len(eng.cases) == fresh["morning_total_case_count"]
        and eng.cases[fresh["dedup_rst001"]["case_id"]]["notice_count"] == 2
        and eng.cases[fresh["dedup_rst001"]["case_id"]]["occurrence"] == 1
        and eng.cases[fresh["dedup_rst001"]["case_id"]]["receipt_ids"] == fresh["dedup_rst001"]["receipt_ids"]
    )
    checks.append(("deduplication & morning case count", c1))

    # 2. Investigation 4 two-level routing preservation
    gb = eng.group_bridges["GB-GRP"]
    c2 = (
        gb["signed_delta"] == "0"
        and gb["alert_status"] == "suppressed"
        and len(gb["local_case_ids"]) == 2
        and sorted(eng.cases[cid]["perimeter"] for cid in gb["local_case_ids"]) == ["BANK-NORTH", "BANK-SOUTH"]
        and all(eng.cases[cid]["status"] == "OPEN" for cid in gb["local_case_ids"])
    )
    checks.append(("Investigation 4 local cases preserved under suppressed group", c2))

    # 3. Crash/restart replay restores exact state & hash chain
    c3 = (
        eng.last_hash == fresh["event_log"]["tip_hash"]
        and replayed.last_hash == eng.last_hash
        and replayed.state_hash() == eng.state_hash()
        and not replayed.verify_invariants()
    )
    checks.append(("crash/restart replay & hash chain exact match", c3))

    # 4. Tampered log detected
    with tempfile.TemporaryDirectory() as td:
        tampered = Path(td) / "tampered.jsonl"
        lines = (D20 / "event_log.jsonl").read_text(encoding="utf-8").splitlines()
        rec0 = json.loads(lines[0])
        rec0["payload"]["alert"]["signed_delta"] = "999999"
        lines[0] = json.dumps(rec0, sort_keys=True, separators=(",", ":"))
        tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")
        ok_t, issues_t, _ = ce.CaseEngine.verify_log(tampered)
        c4 = (not ok_t) and any(code == "HASH-CHAIN-BROKEN" for code, _ in issues_t)
    checks.append(("tampered JSONL event log rejected with HASH-CHAIN-BROKEN", c4))

    # 5. Automated closure forbidden + human closure + recurrence -> occurrence=2
    rst_cid = fresh["dedup_rst001"]["case_id"]
    auto_rejected = False
    try:
        replayed.close_case(rst_cid, "AUTO-BOT", "AUTOMATED", "EV-001", "auto fix", True, "2027-02-04T09:00:00")
    except ce.CaseEngineError as exc:
        auto_rejected = exc.code == "AUTOMATED-CLOSURE-FORBIDDEN"
    replayed.close_case(rst_cid, "R.MAHA-REVIEWER", "HUMAN", "EV-RST001-SIGNED", "resubmission verified", True, "2027-02-04T09:05:00")
    rec_alert = dict(json.loads((D20 / "alerts.json").read_text(encoding="utf-8"))[0])
    rec_alert["receipt_id"] = "RCPT-2027-02-05-RECUR"
    rec_alert["delivered_at"] = "2027-02-05T09:00:00"
    res_rec = replayed.ingest_alert(rec_alert)
    c5 = (
        auto_rejected
        and replayed.cases[rst_cid]["status"] == "CLOSED"
        and res_rec["case"]["case_id"] == fresh["dedup_rst001"]["recurrence_case_id"]
        and res_rec["case"]["occurrence"] == 2
    )
    checks.append(("automated closure rejected, human closure succeeds, recurrence opens O02", c5))

    # 6. Suppression expiry, owner absent escalation, approver absent deputy routing
    sup_cid = fresh["rst002"]["case_id"]
    replayed.suppress_case(sup_cid, "R.MAHA-REVIEWER", "HUMAN", "2027-02-10T10:00:00", "awaiting curve confirmation", "2027-02-10T09:00:00")
    rearmed = replayed.evaluate_expirations("2027-02-10T10:00:00")
    own_res = replayed.ingest_alert({
        "receipt_id": "RCPT-OWN-ABS",
        "comparable_pair": "2027-02-10:SME-LOAN",
        "perimeter": "GROUP",
        "incident_type": "TRIAGE-REVIEW",
        "source_version": "CRV-2027-02-10",
        "consumer": "DAILY-WALK",
        "severity": "P2",
        "signed_delta": "45000",
        "delivered_at": "2027-02-10T10:05:00",
        "owner": "ABSENT-OWNER-1",
    })
    rel = replayed.request_release(sup_cid, "IRR-ANALYST-1", "HEAD-OF-ALM", "2027-02-10T10:10:00", roster_override={"HEAD-OF-ALM": "ABSENT"})
    c6 = (
        len(rearmed) == 1
        and rearmed[0]["case_id"] == sup_cid
        and rearmed[0]["status"] == "OPEN"
        and own_res["case"]["owner"] == fresh["controls"]["desk_lead"]
        and "OWNER-ABSENT-ESCALATED" in own_res["case"]["control_flags"]
        and rel["blocked"] is True
        and rel["code"] == "APPROVER-ABSENT-BLOCKED"
        and rel["routed_to"] == fresh["controls"]["deputy_approver"]
    )
    checks.append(("expired suppression re-arms, absent owner escalates, absent approver routes to deputy", c6))

    for label, passed in checks:
        print(f"  {label}: {passed}")
    all_ok = ok and all(p for _, p in checks)
    print(f"CH20 ORACLE CHECK: {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
