"""Chapter 20: a daily case engine (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Turns daily triage findings (Chapter 17), two-level routing breaches (Chapter 15 / Investigation 4), and restatement
notices (Chapter 19) into a typed, deterministic, append-only issue queue.

Every logical case is identified by a stable incident fingerprint:
    (comparable_pair, perimeter, incident_type, source_version, consumer)
Repeating an identical delivered alert collapses into one logical case (occurrence=1, incrementing notice_count and
retaining every delivery receipt ID). Recurrence after verified human closure with an evidence receipt opens a genuinely
new logical occurrence (occurrence=2, distinct case_id).

Governance controls enforced unconditionally:
- Two-level routing preserves local investigations even when the group alert is suppressed.
- Suppression windows expire deterministically and automatically re-arm and re-alert.
- Missing or absent owners escalate to the desk lead (OWNER-ABSENT-ESCALATED).
- Absent approvers block release (APPROVER-ABSENT-BLOCKED) and route to the named deputy approver.
- Delayed receipts arriving out-of-order are handled idempotently without duplicating cases.
- Crash/restart replays from the append-only SHA-256 hash-chained JSONL event log restore the exact queue state.
- Automated closure is strictly forbidden (AUTOMATED-CLOSURE-FORBIDDEN, CLI exit 2); only a named human reviewer
  with a verified fix and an evidence receipt may close a case.

All arithmetic uses exact Fraction/Decimal types. Timestamps are ISO-8601 strings in one bank timezone, compared as text.
Synthetic throughout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import baselines as bl
from . import routing as rt

fmt = bl.fmt
GENESIS_HASH = "0" * 64
FINGERPRINT_FIELDS = ("comparable_pair", "perimeter", "incident_type", "source_version", "consumer")
SEVERITY_RANK = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
AUTOMATED_PREFIXES = ("AUTO", "BOT", "SYSTEM", "CRON", "AGENT", "SCHEDULER")


class CaseEngineError(ValueError):
    """Raised when a governance control, schema invariant, or log chain check rejects an operation."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _canon_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def exact_str(val: Any) -> str:
    """Normalise numeric input to an exact Fraction string (or integer string when denominator == 1)."""
    f = F(str(val))
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


def make_fingerprint(
    comparable_pair: str,
    perimeter: str,
    incident_type: str,
    source_version: str,
    consumer: str,
) -> Tuple[str, str]:
    """Return (canonical_key, sha256_hex) for the 5-tuple incident fingerprint."""
    parts = (
        str(comparable_pair).strip(),
        str(perimeter).strip(),
        str(incident_type).strip(),
        str(source_version).strip(),
        str(consumer).strip(),
    )
    if not all(parts):
        raise CaseEngineError("INVALID-FINGERPRINT", f"all five fingerprint fields must be non-empty: {parts}")
    key = "|".join(parts)
    return key, sha256_text(key)


def make_case_id(fp_hash: str, occurrence: int) -> str:
    return f"CASE-{fp_hash[:10].upper()}-O{occurrence:02d}"


def _event_hash(seq: int, event_type: str, timestamp: str, payload: Mapping[str, Any], prev_hash: str) -> str:
    body = {
        "seq": seq,
        "event_type": event_type,
        "timestamp": timestamp,
        "payload": payload,
        "prev_hash": prev_hash,
    }
    return sha256_text(_canon_json(body))


def _is_human_actor(actor: str, actor_type: str, policy: Mapping[str, Any]) -> bool:
    at = str(actor_type or "").strip().upper()
    ac = str(actor or "").strip()
    if not ac or at != "HUMAN":
        return False
    upper = ac.upper()
    if any(upper.startswith(p) for p in AUTOMATED_PREFIXES):
        return False
    allowed = set(policy.get("allowed_human_reviewers", []))
    return (not allowed) or (ac in allowed)


def load_policy(source: Path | str | Mapping[str, Any]) -> Dict[str, Any]:
    if isinstance(source, Mapping):
        return json.loads(_canon_json(dict(source)))
    p = Path(source)
    if p.is_dir():
        p = p / "policy.json"
    return json.loads(p.read_text(encoding="utf-8"))


class CaseEngine:
    """Deterministic daily case queue backed by an append-only SHA-256 hash-chained event log."""

    def __init__(self, policy: Path | str | Mapping[str, Any]):
        self.policy: Dict[str, Any] = load_policy(policy)
        self.events: List[Dict[str, Any]] = []
        self.cases: Dict[str, Dict[str, Any]] = {}
        self.case_order: List[str] = []
        self.fp_history: Dict[str, List[str]] = {}
        self.receipt_index: Dict[str, str] = {}  # receipt_id -> case_id
        self.group_bridges: Dict[str, Dict[str, Any]] = {}
        self.last_hash: str = GENESIS_HASH

    # ------------------------------------------------------------------ event log mechanics
    def _append_event(self, event_type: str, timestamp: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        seq = len(self.events) + 1
        prev = self.last_hash
        eh = _event_hash(seq, event_type, timestamp, payload, prev)
        ev = {
            "seq": seq,
            "event_type": event_type,
            "timestamp": timestamp,
            "payload": payload,
            "prev_hash": prev,
            "event_hash": eh,
        }
        self.events.append(ev)
        self.last_hash = eh
        return ev

    def save_log(self, path: Path | str) -> str:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = [_canon_json(ev) for ev in self.events]
        p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return self.last_hash

    @staticmethod
    def verify_log_records(records: List[Dict[str, Any]]) -> Tuple[bool, List[Tuple[str, str]], str]:
        issues: List[Tuple[str, str]] = []
        prev = GENESIS_HASH
        for expected_seq, rec in enumerate(records, start=1):
            seq = rec.get("seq")
            if seq != expected_seq:
                issues.append(("SEQ-GAP", f"expected seq {expected_seq}, got {seq}"))
            if rec.get("prev_hash") != prev:
                issues.append(("HASH-CHAIN-BROKEN", f"seq {expected_seq}: prev_hash mismatch"))
            want = _event_hash(
                int(rec.get("seq", -1)),
                str(rec.get("event_type", "")),
                str(rec.get("timestamp", "")),
                rec.get("payload", {}),
                str(rec.get("prev_hash", "")),
            )
            if rec.get("event_hash") != want:
                issues.append(("HASH-CHAIN-BROKEN", f"seq {expected_seq}: event_hash mismatch"))
            prev = str(rec.get("event_hash", ""))
        return (len(issues) == 0), issues, prev

    @classmethod
    def load_log_file(cls, log_path: Path | str) -> List[Dict[str, Any]]:
        raw = Path(log_path).read_text(encoding="utf-8").splitlines()
        out = []
        for idx, line in enumerate(raw, start=1):
            s = line.strip()
            if not s:
                continue
            try:
                out.append(json.loads(s))
            except json.JSONDecodeError as exc:
                raise CaseEngineError("CORRUPT-LOG", f"line {idx}: {exc}") from exc
        return out

    @classmethod
    def verify_log(cls, log_path: Path | str) -> Tuple[bool, List[Tuple[str, str]], str]:
        records = cls.load_log_file(log_path)
        return cls.verify_log_records(records)

    @classmethod
    def replay_log(cls, policy: Path | str | Mapping[str, Any], log_path: Path | str) -> "CaseEngine":
        records = cls.load_log_file(log_path)
        ok, issues, _ = cls.verify_log_records(records)
        if not ok:
            code, msg = issues[0]
            raise CaseEngineError(code, msg)
        eng = cls(policy)
        for rec in records:
            eng._apply_event(rec)
        if eng.last_hash != (records[-1]["event_hash"] if records else GENESIS_HASH):
            raise CaseEngineError("HASH-CHAIN-BROKEN", "replayed final hash diverges from log")
        return eng

    def _apply_event(self, ev: Dict[str, Any]) -> None:
        et = ev["event_type"]
        ts = ev["timestamp"]
        p = ev["payload"]
        if et == "ALERT_INGESTED":
            self.ingest_alert(dict(p["alert"]), _replay_ts=ts)
        elif et == "ROUTE_EVALUATED":
            self.ingest_two_level_routing(
                group_id=p["group_id"],
                local_moves=p["local_moves"],
                local_trigger=p["local_trigger"],
                group_trigger=p["group_trigger"],
                suppress_group_alert=p["suppress_group_alert"],
                business_date=p["business_date"],
                timestamp=ts,
                source_version=p["source_version"],
                consumer=p["consumer"],
                receipt_prefix=p.get("receipt_prefix", "RCPT-ROUTE"),
            )
        elif et == "CASE_SUPPRESSED":
            self.suppress_case(
                case_id=p["case_id"],
                actor=p["actor"],
                actor_type=p["actor_type"],
                suppressed_until=p["suppressed_until"],
                reason=p["reason"],
                at=ts,
            )
        elif et == "SUPPRESSION_CHECK":
            self.evaluate_expirations(at=ts)
        elif et == "RELEASE_REQUESTED":
            self.request_release(
                case_id=p["case_id"],
                requested_by=p["requested_by"],
                approver=p.get("approver"),
                at=ts,
                roster_override=p.get("roster_override"),
            )
        elif et == "RELEASE_APPROVED":
            self.approve_release(
                case_id=p["case_id"],
                approver=p["approver"],
                actor_type=p["actor_type"],
                evidence_receipt=p["evidence_receipt"],
                at=ts,
            )
        elif et == "DELAYED_RECEIPT":
            self.record_delayed_receipt(
                case_id=p["case_id"],
                receipt_id=p["receipt_id"],
                delivered_at=p["delivered_at"],
                recorded_at=ts,
            )
        elif et == "CASE_CLOSED":
            self.close_case(
                case_id=p["case_id"],
                actor=p["actor"],
                actor_type=p["actor_type"],
                evidence_receipt=p["evidence_receipt"],
                fix_summary=p["fix_summary"],
                fix_verified=p["fix_verified"],
                at=ts,
            )
        else:
            raise CaseEngineError("UNKNOWN-EVENT", f"cannot replay unknown event_type {et}")

    # ------------------------------------------------------------------ state introspection
    def active_case_for_fp(self, fp_hash: str) -> Optional[Dict[str, Any]]:
        for cid in reversed(self.fp_history.get(fp_hash, [])):
            c = self.cases[cid]
            if c["status"] != "CLOSED":
                return c
        return None

    def next_occurrence(self, fp_hash: str) -> int:
        prev = self.fp_history.get(fp_hash, [])
        if not prev:
            return 1
        return max(self.cases[cid]["occurrence"] for cid in prev) + 1

    def state_snapshot(self) -> Dict[str, Any]:
        return {
            "case_count": len(self.cases),
            "event_count": len(self.events),
            "last_event_hash": self.last_hash,
            "cases": {cid: self.cases[cid] for cid in sorted(self.cases)},
            "group_bridges": {bid: self.group_bridges[bid] for bid in sorted(self.group_bridges)},
        }

    def state_hash(self) -> str:
        return sha256_text(_canon_json(self.state_snapshot()))

    def queue(self, include_closed: bool = True) -> List[Dict[str, Any]]:
        rows = [self.cases[cid] for cid in self.case_order]
        if not include_closed:
            rows = [c for c in rows if c["status"] != "CLOSED"]
        return sorted(rows, key=lambda c: (SEVERITY_RANK.get(c["severity"], 9), c["opened_at"], c["case_id"]))

    def trace_for(self, case_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if case_id is None:
            return list(self.events)
        if case_id not in self.cases:
            raise CaseEngineError("UNKNOWN-CASE", f"case {case_id} does not exist")
        return list(self.cases[case_id]["history"])

    # ------------------------------------------------------------------ ownership & roster helpers
    def _resolve_owner(self, incident_type: str, requested_owner: Optional[str], roster_override: Optional[Mapping[str, str]] = None) -> Tuple[str, str, Optional[str]]:
        owners_map = self.policy.get("default_owners", {})
        roster = dict(self.policy.get("roster", {}))
        if roster_override:
            roster.update(roster_override)
        desk_lead = self.policy.get("desk_lead", "IRRBB-DESK-LEAD")
        raw_owner = (requested_owner if requested_owner is not None else owners_map.get(incident_type, "")).strip()
        if not raw_owner or roster.get(raw_owner, "ACTIVE") != "ACTIVE":
            reason = "missing owner" if not raw_owner else f"owner {raw_owner} is {roster.get(raw_owner)}"
            return desk_lead, "ESCALATED", f"OWNER-ABSENT-ESCALATED ({reason}; routed to {desk_lead})"
        return raw_owner, "OPEN", None

    # ------------------------------------------------------------------ alert ingestion & deduplication & recurrence
    def ingest_alert(self, alert: Mapping[str, Any], _replay_ts: Optional[str] = None) -> Dict[str, Any]:
        """Ingest one alert delivery; handles deduplication, recurrence, expiry re-arm, and owner escalation."""
        a = dict(alert)
        ts = _replay_ts or str(a.get("delivered_at") or a.get("timestamp") or self.policy.get("now", "2027-02-10T12:00:00"))
        fp_key, fp_hash = make_fingerprint(
            a["comparable_pair"],
            a["perimeter"],
            a["incident_type"],
            a["source_version"],
            a["consumer"],
        )
        receipt_id = str(a.get("receipt_id", "")).strip()
        if not receipt_id:
            raise CaseEngineError("MISSING-RECEIPT", "every alert delivery must carry a non-empty receipt_id")

        # Normalize exact signed_delta
        signed_delta = exact_str(a.get("signed_delta", "0"))
        a_norm = {
            "alert_id": str(a.get("alert_id", receipt_id)),
            "receipt_id": receipt_id,
            "comparable_pair": str(a["comparable_pair"]).strip(),
            "perimeter": str(a["perimeter"]).strip(),
            "incident_type": str(a["incident_type"]).strip(),
            "source_version": str(a["source_version"]).strip(),
            "consumer": str(a["consumer"]).strip(),
            "severity": str(a.get("severity", "P2")).strip(),
            "signed_delta": signed_delta,
            "delivered_at": ts,
            "owner": a.get("owner"),
            "approver": a.get("approver"),
            "group_bridge_ref": a.get("group_bridge_ref"),
            "summary": str(a.get("summary", "")),
            "roster_override": dict(a["roster_override"]) if a.get("roster_override") else None,
        }

        ev = self._append_event("ALERT_INGESTED", ts, {"alert": a_norm, "fingerprint_key": fp_key, "fingerprint_hash": fp_hash})

        # 1. Exact receipt_id idempotency (delayed or duplicate network delivery of same receipt)
        if receipt_id in self.receipt_index:
            cid = self.receipt_index[receipt_id]
            case = self.cases[cid]
            case["history"].append({
                "seq": ev["seq"],
                "timestamp": ts,
                "action": "IDEMPOTENT-RECEIPT-IGNORED",
                "detail": f"receipt {receipt_id} already recorded on {cid}",
            })
            return {"action": "IDEMPOTENT-RECEIPT-IGNORED", "case": case, "event": ev}

        # 2. Check for an active (non-CLOSED) logical case with the same fingerprint
        active = self.active_case_for_fp(fp_hash)
        if active is not None:
            cid = active["case_id"]
            rearmed = False
            if active["status"] == "SUPPRESSED":
                sup_until = active.get("suppressed_until")
                if sup_until and ts >= sup_until:
                    owner, new_status, esc_note = self._resolve_owner(
                        a_norm["incident_type"], active["owner"], a_norm["roster_override"]
                    )
                    active["owner"] = owner
                    active["status"] = new_status
                    active["suppressed_until"] = None
                    active["rearm_count"] += 1
                    active["rearmed_at"] = ts
                    if esc_note and "OWNER-ABSENT-ESCALATED" not in active["control_flags"]:
                        active["control_flags"].append("OWNER-ABSENT-ESCALATED")
                    if "SUPPRESSION-EXPIRED-REARMED" not in active["control_flags"]:
                        active["control_flags"].append("SUPPRESSION-EXPIRED-REARMED")
                    rearmed = True
                    active["history"].append({
                        "seq": ev["seq"],
                        "timestamp": ts,
                        "action": "SUPPRESSION-EXPIRED-REARMED",
                        "detail": f"suppression window expired at {sup_until}; case re-armed on receipt {receipt_id}",
                    })
                else:
                    # Still within valid suppression window: record notice & receipt, stay SUPPRESSED
                    active["notice_count"] += 1
                    active["receipt_ids"].append(receipt_id)
                    active["last_seen_at"] = max(active["last_seen_at"], ts)
                    self.receipt_index[receipt_id] = cid
                    active["history"].append({
                        "seq": ev["seq"],
                        "timestamp": ts,
                        "action": "ALERT-SUPPRESSED-RECORDED",
                        "detail": f"receipt {receipt_id} recorded while suppressed until {sup_until}",
                    })
                    return {"action": "SUPPRESSED", "case": active, "event": ev}

            active["notice_count"] += 1
            active["receipt_ids"].append(receipt_id)
            active["last_seen_at"] = max(active["last_seen_at"], ts)
            self.receipt_index[receipt_id] = cid
            action = "REARMED-AND-DEDUPED" if rearmed else "DEDUPLICATED"
            active["history"].append({
                "seq": ev["seq"],
                "timestamp": ts,
                "action": action,
                "detail": f"collapsed receipt {receipt_id} into {cid} (occurrence={active['occurrence']}, notice_count={active['notice_count']})",
            })
            return {"action": action, "case": active, "event": ev}

        # 3. Open a genuinely new logical occurrence (occurrence=1, or occurrence=2+ after human closure)
        occ = self.next_occurrence(fp_hash)
        cid = make_case_id(fp_hash, occ)
        owner, init_status, esc_note = self._resolve_owner(
            a_norm["incident_type"], a_norm["owner"], a_norm["roster_override"]
        )
        default_approver = a_norm["approver"] or self.policy.get("default_approvers", {}).get(
            a_norm["incident_type"], self.policy.get("default_approver", "HEAD-OF-ALM")
        )
        flags: List[str] = []
        if esc_note:
            flags.append("OWNER-ABSENT-ESCALATED")
        if occ > 1:
            flags.append("RECURRENCE-AFTER-CLOSURE")

        case = {
            "case_id": cid,
            "fingerprint_key": fp_key,
            "fingerprint_hash": fp_hash,
            "comparable_pair": a_norm["comparable_pair"],
            "perimeter": a_norm["perimeter"],
            "incident_type": a_norm["incident_type"],
            "source_version": a_norm["source_version"],
            "consumer": a_norm["consumer"],
            "occurrence": occ,
            "notice_count": 1,
            "receipt_ids": [receipt_id],
            "delayed_receipts": [],
            "severity": a_norm["severity"],
            "signed_delta": signed_delta,
            "status": init_status,
            "owner": owner,
            "approver": default_approver,
            "release_status": "NOT_REQUESTED",
            "routed_approver": default_approver,
            "group_bridge_ref": a_norm["group_bridge_ref"],
            "opened_at": ts,
            "last_seen_at": ts,
            "suppressed_until": None,
            "suppressed_by": None,
            "rearm_count": 0,
            "rearmed_at": None,
            "closed_at": None,
            "closed_by": None,
            "evidence_receipt": None,
            "fix_summary": None,
            "control_flags": flags,
            "summary": a_norm["summary"],
            "history": [
                {
                    "seq": ev["seq"],
                    "timestamp": ts,
                    "action": "OPENED" if occ == 1 else "RECURRENCE-OPENED",
                    "detail": (
                        f"opened {cid} occurrence={occ} owner={owner} status={init_status}"
                        + (f"; {esc_note}" if esc_note else "")
                    ),
                }
            ],
        }
        self.cases[cid] = case
        self.case_order.append(cid)
        self.fp_history.setdefault(fp_hash, []).append(cid)
        self.receipt_index[receipt_id] = cid
        return {"action": "OPENED" if occ == 1 else "RECURRENCE-OPENED", "case": case, "event": ev}

    # ------------------------------------------------------------------ two-level routing (Ch 15 / Investigation 4)
    def ingest_two_level_routing(
        self,
        group_id: str,
        local_moves: Mapping[str, Any],
        local_trigger: Any,
        group_trigger: Any,
        suppress_group_alert: bool = False,
        business_date: str = "2027-02-01",
        timestamp: Optional[str] = None,
        source_version: str = "RUN-2027-02-01-V1",
        consumer: str = "DAILY-WALK",
        receipt_prefix: str = "RCPT-ROUTE",
    ) -> Dict[str, Any]:
        """Evaluate two-level routing and open local cases; suppressed group alert NEVER hides local cases."""
        ts = timestamp or self.policy.get("now", "2027-02-10T12:00:00")
        routed = rt.route_movements(
            group_id=group_id,
            local_moves=dict(local_moves),
            local_trigger=local_trigger,
            group_trigger=group_trigger,
            suppress_group_alert=suppress_group_alert,
        )
        gb = routed["group_bridge"]
        gb_serial = {
            "bridge_id": gb["bridge_id"],
            "group_id": group_id,
            "business_date": business_date,
            "signed_delta": str(gb["signed_delta"]),
            "lines": {k: str(v) for k, v in gb["lines"].items()},
            "local_trigger": str(Decimal(str(local_trigger))),
            "group_trigger": str(Decimal(str(group_trigger))),
            "alert_status": gb["alert_status"],
            "local_case_ids": [],
        }

        ev = self._append_event(
            "ROUTE_EVALUATED",
            ts,
            {
                "group_id": group_id,
                "business_date": business_date,
                "local_moves": {k: str(v) for k, v in sorted(local_moves.items())},
                "local_trigger": str(local_trigger),
                "group_trigger": str(group_trigger),
                "suppress_group_alert": bool(suppress_group_alert),
                "source_version": source_version,
                "consumer": consumer,
                "receipt_prefix": receipt_prefix,
                "group_bridge_id": gb["bridge_id"],
                "group_delta": str(gb["signed_delta"]),
                "group_alert_status": gb["alert_status"],
            },
        )

        opened_cases = []
        for lc in routed["local_investigations"]:
            ent = lc["entity_id"]
            # Directly materialize local case without double-logging a nested ROUTE_EVALUATED replay;
            # compute fingerprint and apply local alert ingestion deterministically.
            fp_key, fp_hash = make_fingerprint(
                f"{business_date}:{group_id}:{ent}",
                ent,
                "LOCAL-OFFSET-BREACH",
                source_version,
                consumer,
            )
            receipt_id = f"{receipt_prefix}-{group_id}-{ent}"
            active = self.active_case_for_fp(fp_hash)
            if receipt_id in self.receipt_index:
                c = self.cases[self.receipt_index[receipt_id]]
                opened_cases.append(c)
                gb_serial["local_case_ids"].append(c["case_id"])
                continue
            if active is not None:
                active["notice_count"] += 1
                active["receipt_ids"].append(receipt_id)
                active["last_seen_at"] = max(active["last_seen_at"], ts)
                self.receipt_index[receipt_id] = active["case_id"]
                active["history"].append({
                    "seq": ev["seq"],
                    "timestamp": ts,
                    "action": "LOCAL-ROUTE-DEDUPED",
                    "detail": f"local breach {ent} ({lc['signed_delta']}) under {gb['bridge_id']} ({gb['alert_status']})",
                })
                opened_cases.append(active)
                gb_serial["local_case_ids"].append(active["case_id"])
                continue

            occ = self.next_occurrence(fp_hash)
            cid = make_case_id(fp_hash, occ)
            owner, init_status, esc_note = self._resolve_owner("LOCAL-OFFSET-BREACH", None, None)
            flags = ["PRESERVED-UNDER-SUPPRESSED-GROUP"] if gb["alert_status"] == "suppressed" else []
            if esc_note:
                flags.append("OWNER-ABSENT-ESCALATED")
            case = {
                "case_id": cid,
                "fingerprint_key": fp_key,
                "fingerprint_hash": fp_hash,
                "comparable_pair": f"{business_date}:{group_id}:{ent}",
                "perimeter": ent,
                "incident_type": "LOCAL-OFFSET-BREACH",
                "source_version": source_version,
                "consumer": consumer,
                "occurrence": occ,
                "notice_count": 1,
                "receipt_ids": [receipt_id],
                "delayed_receipts": [],
                "severity": "P1",
                "signed_delta": exact_str(lc["signed_delta"]),
                "status": init_status,
                "owner": owner,
                "approver": self.policy.get("default_approvers", {}).get("LOCAL-OFFSET-BREACH", "HEAD-OF-ALM"),
                "release_status": "NOT_REQUESTED",
                "routed_approver": self.policy.get("default_approvers", {}).get("LOCAL-OFFSET-BREACH", "HEAD-OF-ALM"),
                "group_bridge_ref": gb["bridge_id"],
                "opened_at": ts,
                "last_seen_at": ts,
                "suppressed_until": None,
                "suppressed_by": None,
                "rearm_count": 0,
                "rearmed_at": None,
                "closed_at": None,
                "closed_by": None,
                "evidence_receipt": None,
                "fix_summary": None,
                "control_flags": flags,
                "summary": f"local move {lc['signed_delta']} >= trigger {lc['trigger']} (group {gb['bridge_id']} delta={gb['signed_delta']}, status={gb['alert_status']})",
                "history": [
                    {
                        "seq": ev["seq"],
                        "timestamp": ts,
                        "action": "LOCAL-ROUTE-OPENED",
                        "detail": f"opened {cid} for {ent} delta={lc['signed_delta']} ref={gb['bridge_id']} group_status={gb['alert_status']}",
                    }
                ],
            }
            self.cases[cid] = case
            self.case_order.append(cid)
            self.fp_history.setdefault(fp_hash, []).append(cid)
            self.receipt_index[receipt_id] = cid
            opened_cases.append(case)
            gb_serial["local_case_ids"].append(cid)

        self.group_bridges[gb["bridge_id"]] = gb_serial
        return {"group_bridge": gb_serial, "local_cases": opened_cases, "routed": routed, "event": ev}

    # ------------------------------------------------------------------ suppression & automatic re-arm
    def suppress_case(
        self,
        case_id: str,
        actor: str,
        actor_type: str,
        suppressed_until: str,
        reason: str,
        at: str,
    ) -> Dict[str, Any]:
        if case_id not in self.cases:
            raise CaseEngineError("UNKNOWN-CASE", f"case {case_id} does not exist")
        case = self.cases[case_id]
        if case["status"] == "CLOSED":
            raise CaseEngineError("ALREADY-CLOSED", f"cannot suppress closed case {case_id}")
        if not _is_human_actor(actor, actor_type, self.policy):
            raise CaseEngineError("AUTOMATED-SUPPRESSION-FORBIDDEN", f"actor {actor} ({actor_type}) may not suppress {case_id}")
        if not str(reason).strip():
            raise CaseEngineError("SUPPRESSION-REASON-REQUIRED", "suppression requires a written reason")
        if suppressed_until <= at:
            raise CaseEngineError("INVALID-SUPPRESSION-WINDOW", f"suppressed_until {suppressed_until} must be strictly after {at}")

        ev = self._append_event(
            "CASE_SUPPRESSED",
            at,
            {
                "case_id": case_id,
                "actor": actor,
                "actor_type": actor_type,
                "suppressed_until": suppressed_until,
                "reason": reason,
            },
        )
        case["status"] = "SUPPRESSED"
        case["suppressed_until"] = suppressed_until
        case["suppressed_by"] = actor
        case["history"].append({
            "seq": ev["seq"],
            "timestamp": at,
            "action": "SUPPRESSED",
            "detail": f"suppressed by {actor} until {suppressed_until}: {reason}",
        })
        return {"case": case, "event": ev}

    def evaluate_expirations(self, at: str) -> List[Dict[str, Any]]:
        """Check all suppressed cases at timestamp `at`; expired windows automatically re-arm and re-alert."""
        ev = self._append_event("SUPPRESSION_CHECK", at, {"checked_at": at})
        rearmed: List[Dict[str, Any]] = []
        for cid in self.case_order:
            case = self.cases[cid]
            if case["status"] == "SUPPRESSED" and case["suppressed_until"] and at >= case["suppressed_until"]:
                expired_at = case["suppressed_until"]
                owner, new_status, esc_note = self._resolve_owner(case["incident_type"], case["owner"], None)
                case["owner"] = owner
                case["status"] = new_status
                case["suppressed_until"] = None
                case["rearm_count"] += 1
                case["rearmed_at"] = at
                if "SUPPRESSION-EXPIRED-REARMED" not in case["control_flags"]:
                    case["control_flags"].append("SUPPRESSION-EXPIRED-REARMED")
                if esc_note and "OWNER-ABSENT-ESCALATED" not in case["control_flags"]:
                    case["control_flags"].append("OWNER-ABSENT-ESCALATED")
                case["history"].append({
                    "seq": ev["seq"],
                    "timestamp": at,
                    "action": "SUPPRESSION-EXPIRED-REARMED",
                    "detail": f"suppression window expired at {expired_at}; automatically re-armed to {new_status} and re-alerted",
                })
                rearmed.append(case)
        return rearmed

    # ------------------------------------------------------------------ approver absence & deputy routing
    def request_release(
        self,
        case_id: str,
        requested_by: str,
        approver: Optional[str] = None,
        at: Optional[str] = None,
        roster_override: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, Any]:
        if case_id not in self.cases:
            raise CaseEngineError("UNKNOWN-CASE", f"case {case_id} does not exist")
        case = self.cases[case_id]
        ts = at or self.policy.get("now", "2027-02-10T12:00:00")
        target_approver = (approver or case["approver"]).strip()
        roster = dict(self.policy.get("roster", {}))
        if roster_override:
            roster.update(roster_override)
        deputy = self.policy.get("deputy_approver", "DEPUTY-HEAD-OF-ALM")

        ev = self._append_event(
            "RELEASE_REQUESTED",
            ts,
            {
                "case_id": case_id,
                "requested_by": requested_by,
                "approver": target_approver,
                "roster_override": dict(roster_override) if roster_override else None,
            },
        )
        if not target_approver or roster.get(target_approver, "ACTIVE") != "ACTIVE":
            case["release_status"] = "BLOCKED"
            case["routed_approver"] = deputy
            if "APPROVER-ABSENT-BLOCKED" not in case["control_flags"]:
                case["control_flags"].append("APPROVER-ABSENT-BLOCKED")
            case["history"].append({
                "seq": ev["seq"],
                "timestamp": ts,
                "action": "APPROVER-ABSENT-BLOCKED",
                "detail": f"approver {target_approver} unavailable; release blocked and routed to deputy {deputy}",
            })
            return {
                "blocked": True,
                "code": "APPROVER-ABSENT-BLOCKED",
                "routed_to": deputy,
                "case": case,
                "event": ev,
            }

        case["release_status"] = "PENDING_APPROVAL"
        case["routed_approver"] = target_approver
        case["history"].append({
            "seq": ev["seq"],
            "timestamp": ts,
            "action": "RELEASE-REQUESTED",
            "detail": f"release requested by {requested_by}; routed to {target_approver}",
        })
        return {"blocked": False, "code": "OK", "routed_to": target_approver, "case": case, "event": ev}

    def approve_release(
        self,
        case_id: str,
        approver: str,
        actor_type: str,
        evidence_receipt: str,
        at: str,
    ) -> Dict[str, Any]:
        if case_id not in self.cases:
            raise CaseEngineError("UNKNOWN-CASE", f"case {case_id} does not exist")
        case = self.cases[case_id]
        if not _is_human_actor(approver, actor_type, self.policy):
            raise CaseEngineError("AUTOMATED-APPROVAL-FORBIDDEN", f"actor {approver} ({actor_type}) may not approve release")
        if not str(evidence_receipt).strip():
            raise CaseEngineError("EVIDENCE-RECEIPT-REQUIRED", "release approval requires an evidence receipt")
        if approver != case["routed_approver"]:
            raise CaseEngineError("WRONG-APPROVER", f"expected routed approver {case['routed_approver']}, got {approver}")
        ev = self._append_event(
            "RELEASE_APPROVED",
            at,
            {
                "case_id": case_id,
                "approver": approver,
                "actor_type": actor_type,
                "evidence_receipt": evidence_receipt,
            },
        )
        case["release_status"] = "RELEASED"
        case["history"].append({
            "seq": ev["seq"],
            "timestamp": at,
            "action": "RELEASE-APPROVED",
            "detail": f"release approved by {approver} with receipt {evidence_receipt}",
        })
        return {"case": case, "event": ev}

    # ------------------------------------------------------------------ delayed receipt handling (idempotent)
    def record_delayed_receipt(
        self,
        case_id: str,
        receipt_id: str,
        delivered_at: str,
        recorded_at: str,
    ) -> Dict[str, Any]:
        if case_id not in self.cases:
            raise CaseEngineError("UNKNOWN-CASE", f"case {case_id} does not exist")
        rid = str(receipt_id).strip()
        if not rid:
            raise CaseEngineError("MISSING-RECEIPT", "receipt_id must be non-empty")
        case = self.cases[case_id]
        ev = self._append_event(
            "DELAYED_RECEIPT",
            recorded_at,
            {"case_id": case_id, "receipt_id": rid, "delivered_at": delivered_at},
        )
        if rid in self.receipt_index:
            case["history"].append({
                "seq": ev["seq"],
                "timestamp": recorded_at,
                "action": "DELAYED-RECEIPT-IDEMPOTENT",
                "detail": f"receipt {rid} already linked to {self.receipt_index[rid]}; no-op",
            })
            return {"action": "IDEMPOTENT-NOOP", "case": case, "event": ev}

        self.receipt_index[rid] = case_id
        case["receipt_ids"].append(rid)
        case["delayed_receipts"].append({"receipt_id": rid, "delivered_at": delivered_at, "recorded_at": recorded_at})
        if "DELAYED-RECEIPT-ATTACHED" not in case["control_flags"]:
            case["control_flags"].append("DELAYED-RECEIPT-ATTACHED")
        case["history"].append({
            "seq": ev["seq"],
            "timestamp": recorded_at,
            "action": "DELAYED-RECEIPT-ATTACHED",
            "detail": f"delayed receipt {rid} (delivered {delivered_at}) attached idempotently without changing occurrence={case['occurrence']}",
        })
        return {"action": "ATTACHED", "case": case, "event": ev}

    # ------------------------------------------------------------------ human-only closure control
    def close_case(
        self,
        case_id: str,
        actor: str,
        actor_type: str,
        evidence_receipt: str,
        fix_summary: str,
        fix_verified: bool = True,
        at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Close a case ONLY when a named human reviewer supplies a verified fix and an evidence receipt."""
        if case_id not in self.cases:
            raise CaseEngineError("UNKNOWN-CASE", f"case {case_id} does not exist")
        case = self.cases[case_id]
        if case["status"] == "CLOSED":
            raise CaseEngineError("ALREADY-CLOSED", f"case {case_id} is already closed")
        if not _is_human_actor(actor, actor_type, self.policy):
            raise CaseEngineError(
                "AUTOMATED-CLOSURE-FORBIDDEN",
                f"automated or unauthorised actor '{actor}' ({actor_type}) cannot close {case_id}; human reviewer required",
            )
        if not str(evidence_receipt or "").strip():
            raise CaseEngineError(
                "EVIDENCE-RECEIPT-REQUIRED",
                f"closing {case_id} requires a non-empty evidence_receipt from human reviewer {actor}",
            )
        if not fix_verified:
            raise CaseEngineError(
                "FIX-UNVERIFIED",
                f"closing {case_id} requires fix_verified=True before closure",
            )

        ts = at or self.policy.get("now", "2027-02-10T12:00:00")
        ev = self._append_event(
            "CASE_CLOSED",
            ts,
            {
                "case_id": case_id,
                "actor": actor,
                "actor_type": actor_type,
                "evidence_receipt": str(evidence_receipt).strip(),
                "fix_summary": str(fix_summary).strip(),
                "fix_verified": True,
            },
        )
        case["status"] = "CLOSED"
        case["closed_at"] = ts
        case["closed_by"] = actor
        case["evidence_receipt"] = str(evidence_receipt).strip()
        case["fix_summary"] = str(fix_summary).strip()
        case["history"].append({
            "seq": ev["seq"],
            "timestamp": ts,
            "action": "HUMAN-CLOSED",
            "detail": f"closed by human reviewer {actor} with evidence receipt {case['evidence_receipt']}: {case['fix_summary']}",
        })
        return {"case": case, "event": ev}

    # ------------------------------------------------------------------ verification
    def verify_invariants(self) -> List[Tuple[str, str]]:
        issues: List[Tuple[str, str]] = []
        ok, chain_issues, _ = self.verify_log_records(self.events)
        if not ok:
            issues.extend(chain_issues)
        # Active cases per fingerprint must be at most 1
        for fp_hash, cids in self.fp_history.items():
            active = [cid for cid in cids if self.cases[cid]["status"] != "CLOSED"]
            if len(active) > 1:
                issues.append(("DUPLICATE-ACTIVE-FP", f"{fp_hash[:12]} has multiple active cases: {active}"))
        # Every closed case must have a human closer and an evidence receipt
        for cid, c in self.cases.items():
            if c["status"] == "CLOSED":
                if not c["closed_by"] or not _is_human_actor(c["closed_by"], "HUMAN", self.policy):
                    issues.append(("AUTOMATED-CLOSURE-FORBIDDEN", f"{cid} closed without valid human reviewer"))
                if not c["evidence_receipt"]:
                    issues.append(("EVIDENCE-RECEIPT-REQUIRED", f"{cid} closed without evidence receipt"))
        # Group bridge conservation & local preservation
        for bid, gb in self.group_bridges.items():
            lines_sum = sum((Decimal(v) for v in gb["lines"].values()), Decimal(0))
            if lines_sum != Decimal(gb["signed_delta"]):
                issues.append(("BRIDGE-FOOTING", f"{bid}: lines sum {lines_sum} != {gb['signed_delta']}"))
            lt = Decimal(gb["local_trigger"])
            for ent, v in gb["lines"].items():
                if abs(Decimal(v)) >= lt:
                    found = [cid for cid in gb["local_case_ids"] if self.cases[cid]["perimeter"] == ent]
                    if not found:
                        issues.append(("HIDDEN-LOCAL-CASE", f"{bid}: local breach {ent} ({v}) has no case"))
        return issues


def load_morning_engine(folder: Path | str) -> CaseEngine:
    """Load data/ch20/policy.json, ingest alerts.json and investigation4.json into a fresh CaseEngine."""
    d = Path(folder)
    eng = CaseEngine(d / "policy.json")
    alerts_p = d / "alerts.json"
    if alerts_p.exists():
        for a in json.loads(alerts_p.read_text(encoding="utf-8")):
            eng.ingest_alert(a)
    inv4_p = d / "investigation4.json"
    if inv4_p.exists():
        inv4 = json.loads(inv4_p.read_text(encoding="utf-8"))
        eng.ingest_two_level_routing(
            group_id=inv4["group_id"],
            local_moves=inv4["local_moves"],
            local_trigger=inv4["local_trigger"],
            group_trigger=inv4["group_trigger"],
            suppress_group_alert=inv4.get("suppress_group_alert", False),
            business_date=inv4.get("business_date", "2027-02-01"),
            timestamp=inv4.get("timestamp", "2027-02-01T10:00:00"),
            source_version=inv4.get("source_version", "RUN-2027-02-01-V1"),
            consumer=inv4.get("consumer", "DAILY-WALK"),
            receipt_prefix=inv4.get("receipt_prefix", "RCPT-INV4"),
        )
    return eng


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk case-engine")
    ap.add_argument("folder", nargs="?", default="data/ch20")
    ap.add_argument("--ingest", nargs="?", const="alerts.json", metavar="ALERTS_JSON")
    ap.add_argument("--trace", nargs="?", const="", metavar="CASE_ID")
    ap.add_argument("--replay", metavar="LOG_PATH")
    ap.add_argument("--route-eval", nargs="?", const="investigation4.json", metavar="PACKET_JSON")
    ap.add_argument("--suppress-group-alert", action="store_true")
    ap.add_argument("--close", metavar="CASE_ID")
    ap.add_argument("--suppress", metavar="CASE_ID")
    ap.add_argument("--actor", default="R.MAHA-REVIEWER")
    ap.add_argument("--actor-type", default="HUMAN", choices=["HUMAN", "AUTOMATED"])
    ap.add_argument("--receipt", default="")
    ap.add_argument("--fix-summary", default="verified remediation")
    ap.add_argument("--until", default="")
    ap.add_argument("--reason", default="temporary operational hold")
    ap.add_argument("--at", default="2027-02-10T12:00:00")
    ap.add_argument("--check-at", default="")
    ap.add_argument("--verify", nargs="?", const="event_log.jsonl", metavar="LOG_PATH")
    ap.add_argument("--log-out", metavar="PATH")
    ap.add_argument("--json", action="store_true", dest="as_json")
    a = ap.parse_args(argv)

    folder = Path(a.folder)
    try:
        if a.replay:
            log_p = Path(a.replay) if Path(a.replay).exists() else folder / a.replay
            eng = CaseEngine.replay_log(folder / "policy.json", log_p)
            print(f"replayed {len(eng.events)} events -> {len(eng.cases)} cases; last_hash {eng.last_hash[:16]}; state_hash {eng.state_hash()[:16]}")
            for c in eng.queue():
                print(f"  {c['case_id']}  {c['severity']}  {c['status']:<10} occ={c['occurrence']} notices={c['notice_count']} owner={c['owner']} fp={c['fingerprint_hash'][:12]}")
        elif a.ingest is not None:
            eng = CaseEngine(folder / "policy.json")
            ap_path = Path(a.ingest) if Path(a.ingest).exists() else folder / a.ingest
            alerts = json.loads(ap_path.read_text(encoding="utf-8"))
            for item in alerts:
                res = eng.ingest_alert(item)
                c = res["case"]
                print(f"  {res['action']:<26} {c['case_id']} occ={c['occurrence']} notices={c['notice_count']} status={c['status']} owner={c['owner']}")
            print(f"queue: {len(eng.cases)} logical case(s); state_hash {eng.state_hash()[:16]}")
        else:
            log_default = folder / "event_log.jsonl"
            if log_default.exists() and not a.route_eval:
                eng = CaseEngine.replay_log(folder / "policy.json", log_default)
            else:
                eng = CaseEngine(folder / "policy.json")

        if a.route_eval is not None:
            rp = Path(a.route_eval) if Path(a.route_eval).exists() else folder / a.route_eval
            pkt = json.loads(rp.read_text(encoding="utf-8"))
            sup = a.suppress_group_alert or bool(pkt.get("suppress_group_alert", False))
            res = eng.ingest_two_level_routing(
                group_id=pkt["group_id"],
                local_moves=pkt["local_moves"],
                local_trigger=pkt["local_trigger"],
                group_trigger=pkt["group_trigger"],
                suppress_group_alert=sup,
                business_date=pkt.get("business_date", "2027-02-01"),
                timestamp=pkt.get("timestamp", a.at),
                source_version=pkt.get("source_version", "RUN-2027-02-01-V1"),
                consumer=pkt.get("consumer", "DAILY-WALK"),
                receipt_prefix=pkt.get("receipt_prefix", "RCPT-ROUTE"),
            )
            gb = res["group_bridge"]
            print(f"group bridge {gb['bridge_id']}: delta={gb['signed_delta']} alert_status={gb['alert_status']} local_cases={len(res['local_cases'])}")
            for c in res["local_cases"]:
                print(f"  {c['case_id']}  entity={c['perimeter']:<12} delta={c['signed_delta']:>5} status={c['status']} ref={c['group_bridge_ref']}")

        if a.suppress:
            res = eng.suppress_case(a.suppress, a.actor, a.actor_type, a.until, a.reason, a.at)
            c = res["case"]
            print(f"suppressed {c['case_id']} until {c['suppressed_until']} by {c['suppressed_by']}")
            if a.check_at:
                rearmed = eng.evaluate_expirations(a.check_at)
                print(f"checked expirations at {a.check_at}: re-armed {len(rearmed)} case(s)")

        if a.close:
            res = eng.close_case(
                case_id=a.close,
                actor=a.actor,
                actor_type=a.actor_type,
                evidence_receipt=a.receipt,
                fix_summary=a.fix_summary,
                fix_verified=True,
                at=a.at,
            )
            c = res["case"]
            print(f"closed {c['case_id']} by {c['closed_by']} receipt={c['evidence_receipt']} status={c['status']}")

        if a.trace is not None:
            tr = eng.trace_for(a.trace or None)
            for item in tr:
                if "event_hash" in item:
                    print(f"  seq={item['seq']:02d} {item['timestamp']} {item['event_type']:<18} hash={item['event_hash'][:16]}")
                else:
                    print(f"  seq={item['seq']:02d} {item['timestamp']} {item['action']:<26} {item['detail']}")

        if a.verify is not None:
            vp = Path(a.verify) if Path(a.verify).exists() else folder / a.verify
            ok, chain_issues, tip = CaseEngine.verify_log(vp)
            if not ok:
                for code, msg in chain_issues:
                    print(f"  {code:<26} {msg}")
                return 2
            replayed = CaseEngine.replay_log(folder / "policy.json", vp)
            inv = replayed.verify_invariants()
            if inv:
                for code, msg in inv:
                    print(f"  {code:<26} {msg}")
                return 2
            print(f"verify {vp.name}: PASS ({len(replayed.events)} events, {len(replayed.cases)} cases, tip={tip[:16]}, state={replayed.state_hash()[:16]})")

        if a.log_out:
            tip = eng.save_log(a.log_out)
            print(f"saved event log to {a.log_out} (tip={tip[:16]})")

        if a.as_json:
            print(json.dumps(eng.state_snapshot(), indent=2, sort_keys=True))

        return 0
    except (CaseEngineError, KeyError, ValueError, FileNotFoundError) as exc:
        print(f"REJECTED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
