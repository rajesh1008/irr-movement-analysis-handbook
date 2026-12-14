"""Chapter 24: operating controls (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Simulates cutoff pressure, a stale market feed arriving after pre-release checks pass but before approval/publication,
and a lost network acknowledgement during breach escalation delivery.

Core mechanisms:
- Cryptographic release binding: pre-release checks hash all five input slots (POSITIONS, CURVES, ASSUMPTIONS, FX, METHOD)
  using canonical exact-fraction SHA-256; approve_and_release() revalidates live input hashes against the pre-release manifest
  and blocks any post-check mutation (STALE-SIGN-OFF-BLOCKED, exit 2) while preserving an explicit provisional exception
  breach notification route so suspected limit breaches are still reported before cutoff.
- Idempotent escalation delivery: retry under lost network acknowledgement keyed by a deterministic idempotency_key retains
  exactly one logical escalation (never dropped, never duplicated).
- Segregation of duties (SoD) & mid-day role changes: blocks self-approval (SOD-VIOLATION) and revoked approver authority.
- Downstream dependency failure with deterministic fallback (explicit provisional banner and hard staleness cap).
- Append-only crash recovery log reconciliation proving which exact release version and manifest hash were actually delivered.
- RCSA control workpaper evaluator with process-change stale-evidence detection (exact Fraction arithmetic).
- SR 26-2 (April 2026, footnote 3) governance scope classifier separating traditional quantitative models from deterministic
  workflows, end-user tools, and generative/agentic assistants.

All figures and fixtures are synthetic teaching data.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl
from . import counterfactual as cf

fmt = bl.fmt

SLOT_FILES = {
    "POSITIONS": "positions.csv",
    "CURVES": "curves.csv",
    "ASSUMPTIONS": "assumptions.csv",
    "FX": "fx.csv",
    "METHOD": "method.csv",
}

GOVERNANCE_RULES = {
    "TRADITIONAL_QUANT_MODEL": {
        "expected_regime": "SR_26_2_IN_SCOPE",
        "in_sr_26_2_scope": True,
        "excluded_by_footnote_3": False,
        "controls": "Independent validation, conceptual soundness, outcomes analysis, ongoing monitoring",
    },
    "DETERMINISTIC_WORKFLOW": {
        "expected_regime": "ITGC_SDLC_RCSA",
        "in_sr_26_2_scope": False,
        "excluded_by_footnote_3": False,
        "controls": "Deterministic unit/oracle tests, cryptographic release binding, SoD, IT change control",
    },
    "END_USER_TOOL": {
        "expected_regime": "EUC_POLICY",
        "in_sr_26_2_scope": False,
        "excluded_by_footnote_3": False,
        "controls": "EUC inventory, access/version control, cell protection, periodic review, decommission path",
    },
    "GENERATIVE_OR_AGENTIC_ASSISTANT": {
        "expected_regime": "AI_ASSISTANT_CONTROLS_EXCLUDED_SR_26_2",
        "in_sr_26_2_scope": False,
        "excluded_by_footnote_3": True,
        "controls": "Read-only boundary, no calculation/approval rights, citation grounding, HITL sign-off, deterministic fallback",
    },
}


class ControlError(ValueError):
    """Invalid control request, configuration, or data."""


class ReleaseBlockedError(ControlError):
    """Raised when release approval is blocked by an operating control."""

    def __init__(self, code: str, message: str, record: dict | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.record = record or {}


def _csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _iso_minutes_diff(later: str, earlier: str) -> F:
    t1 = dt.datetime.fromisoformat(later)
    t0 = dt.datetime.fromisoformat(earlier)
    delta_sec = int((t1 - t0).total_seconds())
    return F(delta_sec, 60)


def hash_csv_slot(path: Path) -> str:
    """Compute canonical SHA-256 hash of a CSV input slot (exact fractions, sorted rows, LF endings)."""
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = [[r[f] for f in fields] for r in reader]
    header_line = "|".join(fields)
    body = cf.canon_rows(rows)
    return cf.sha(f"HEADER|{header_line}\n{body}")


def compute_manifest_hash(slot_hashes: dict[str, str], pack_id: str, release_version: str) -> str:
    """Bind all five input slot hashes together with pack_id and release_version."""
    lines = [f"{slot}|{slot_hashes[slot]}" for slot in sorted(slot_hashes)]
    lines.append(f"PACK|{pack_id}")
    lines.append(f"RELEASE|{release_version}")
    return cf.sha("\n".join(lines) + "\n")


def make_idempotency_key(business_date: str, pack_id: str, breach_type: str, incident_id: str) -> str:
    """Derive a deterministic idempotency key for a logical escalation."""
    raw = f"{business_date}|{pack_id}|{breach_type}|{incident_id}"
    return "ESC-" + cf.sha(raw)[:16]


def deliver_escalation(
    incident: dict,
    *,
    lost_ack_attempts: tuple[int, ...] = (1,),
    idempotent: bool = True,
    max_retries: int = 3,
) -> dict:
    """Deliver a breach escalation with simulated lost network acknowledgements.

    When idempotent=True, retries carrying the same idempotency_key are deduplicated by the receiver ledger,
    guaranteeing exactly one logical escalation is retained (never dropped, never duplicated).
    When idempotent=False, naive retries create duplicate logical records whenever an ACK is lost after commit.
    """
    if max_retries < 1:
        raise ControlError("max_retries must be at least 1")
    idem_key = incident.get("idempotency_key") or make_idempotency_key(
        incident["business_date"],
        incident["pack_id"],
        incident["breach_type"],
        incident.get("incident_id", incident["pack_id"]),
    )
    receiver_ledger: list[dict] = []
    seen_by_key: dict[str, dict] = {}
    trace: list[dict] = []
    ack_confirmed = False
    final_receipt: str | None = None

    for attempt in range(1, max_retries + 1):
        deduplicated = False
        if idempotent and idem_key in seen_by_key:
            rec = seen_by_key[idem_key]
            deduplicated = True
            receiver_status = "DUPLICATE-ACK-OK"
        else:
            receipt_id = f"RCPT-{idem_key[4:12]}-{len(receiver_ledger) + 1:02d}"
            rec = {
                "receipt_id": receipt_id,
                "idempotency_key": idem_key,
                "pack_id": incident["pack_id"],
                "business_date": incident["business_date"],
                "breach_type": incident["breach_type"],
                "recipient": incident.get("recipient", "CRO-LIMIT-DESK"),
                "provisional": bool(incident.get("provisional", True)),
                "committed_on_attempt": attempt,
            }
            receiver_ledger.append(rec)
            seen_by_key[idem_key] = rec
            receiver_status = "COMMITTED"

        ack_lost = attempt in lost_ack_attempts
        trace.append(
            {
                "attempt": attempt,
                "idempotency_key": idem_key,
                "receiver_status": receiver_status,
                "deduplicated": deduplicated,
                "ack_lost_in_transit": ack_lost,
                "sender_outcome": "ACK-LOST-RETRYING" if ack_lost else "ACK-CONFIRMED",
                "receipt_id": None if ack_lost else rec["receipt_id"],
            }
        )
        if not ack_lost:
            ack_confirmed = True
            final_receipt = rec["receipt_id"]
            break

    count = len(receiver_ledger)
    final_status = "DELIVERED-CONFIRMED" if ack_confirmed else "UNCONFIRMED-MAX-RETRIES"
    return {
        "idempotency_key": idem_key,
        "idempotent": idempotent,
        "attempts": len(trace),
        "attempt_trace": trace,
        "logical_escalation_count": count,
        "exactly_one_retained": count == 1,
        "ack_confirmed": ack_confirmed,
        "final_status": final_status,
        "receipt_id": final_receipt,
        "receiver_records": receiver_ledger,
    }


class ControlPlane:
    """Chapter 24 operating control plane for daily IRR walk publication and governance."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.pol = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.walk = json.loads((self.folder / "walk_candidate.json").read_text(encoding="utf-8"))
        self.roles = _csv(self.folder / "roles.csv")
        self.dependencies = _csv(self.folder / "dependencies.csv")
        self.rcsa_rows = _csv(self.folder / "rcsa_workpaper.csv")
        self.gov_rows = _csv(self.folder / "governance_inventory.csv")
        self.recovery_path = self.folder / "recovery_log.csv"
        self.recovery_rows = _csv(self.recovery_path) if self.recovery_path.exists() else []

    # ------------------------------------------------------------------ input hashing & precheck
    def slot_paths(self, overrides: dict[str, str | Path] | None = None) -> dict[str, Path]:
        overrides = overrides or {}
        paths: dict[str, Path] = {}
        for slot in self.pol["input_slots"]:
            if slot in overrides:
                p = Path(overrides[slot])
                paths[slot] = p if p.is_absolute() else self.folder / p
            else:
                paths[slot] = self.folder / SLOT_FILES[slot]
        return paths

    def compute_slot_hashes(self, overrides: dict[str, str | Path] | None = None) -> dict[str, str]:
        paths = self.slot_paths(overrides)
        out: dict[str, str] = {}
        for slot, path in paths.items():
            if not path.exists():
                raise ControlError(f"missing input slot {slot}: {path}")
            out[slot] = hash_csv_slot(path)
        return out

    def check_freshness(self, overrides: dict[str, str | Path] | None = None, at: str | None = None) -> list[tuple[str, str]]:
        at = at or self.pol["clock_policy"]["precheck_time"]
        paths = self.slot_paths(overrides)
        issues: list[tuple[str, str]] = []
        max_curve = F(self.pol["freshness"]["max_curve_age_minutes"])
        for row in _csv(paths["CURVES"]):
            age = _iso_minutes_diff(at, row["published_at"])
            if age > max_curve or row.get("feed_status", "LIVE") != "LIVE":
                issues.append(
                    (
                        "STALE-CURVE",
                        f"curve {row['curve_id']} {row['tenor_years']}Y published {row['published_at']} "
                        f"age {fmt(age, 1)} min (limit {fmt(max_curve, 0)} min, status {row.get('feed_status')})",
                    )
                )
                break
        max_fx = F(self.pol["freshness"]["max_fx_age_minutes"])
        for row in _csv(paths["FX"]):
            age = _iso_minutes_diff(at, row["published_at"])
            if age > max_fx:
                issues.append(
                    (
                        "STALE-FX",
                        f"FX {row['pair']} published {row['published_at']} age {fmt(age, 1)} min (limit {fmt(max_fx, 0)} min)",
                    )
                )
                break
        return issues

    def run_precheck(
        self,
        slot_overrides: dict[str, str | Path] | None = None,
        at: str | None = None,
        release_version: str | None = None,
    ) -> dict:
        at = at or self.pol["clock_policy"]["precheck_time"]
        release_version = release_version or self.walk["release_version"]
        slot_hashes = self.compute_slot_hashes(slot_overrides)
        m_hash = compute_manifest_hash(slot_hashes, self.walk["pack_id"], release_version)
        issues = self.check_freshness(slot_overrides, at=at)

        opening = F(self.walk["opening_xts"])
        drivers_total = sum((F(v) for v in self.walk["drivers_xts"].values()), F(0))
        closing = F(self.walk["closing_xts"])
        movement = closing - opening
        residual = closing - (opening + drivers_total)
        tol = F(self.pol["limits"]["walk_residual_tolerance_xts"])
        if abs(residual) > tol:
            issues.append(("RESIDUAL-EXCEEDS-TOLERANCE", f"residual {fmt(residual, 2)} exceeds tolerance {fmt(tol, 2)}"))

        limit = F(self.walk["limit_xts"])
        move_breach_thr = F(self.pol["limits"]["single_day_move_breach_xts"])
        breach_excess = max(F(0), limit - closing)  # negative closing more negative than negative limit
        suspected_breach = (closing < limit) or (abs(movement) > move_breach_thr)

        return {
            "status": "PRECHECK_PASS" if not issues else "PRECHECK_FAIL",
            "issues": issues,
            "pack_id": self.walk["pack_id"],
            "release_version": release_version,
            "business_date": self.walk["business_date"],
            "precheck_time": at,
            "slot_hashes": slot_hashes,
            "manifest_hash": m_hash,
            "opening_xts": opening,
            "drivers_total_xts": drivers_total,
            "closing_xts": closing,
            "movement_xts": movement,
            "residual_xts": residual,
            "limit_xts": limit,
            "breach_excess_xts": breach_excess,
            "suspected_breach": suspected_breach,
            "author_id": self.walk["author_id"],
            "approver_id": self.walk["approver_id"],
        }

    # ------------------------------------------------------------------ SoD & role changes
    def check_sod_and_authority(
        self,
        author_id: str | None = None,
        approver_id: str | None = None,
        at: str | None = None,
    ) -> dict:
        author_id = author_id or self.walk["author_id"]
        approver_id = approver_id or self.walk["approver_id"]
        at = at or self.pol["clock_policy"]["approval_time"]

        codes: list[str] = []
        reasons: list[str] = []

        if author_id == approver_id:
            codes.append("SOD-VIOLATION")
            reasons.append(
                f"Segregation-of-duties violation: author {author_id} cannot approve own walk "
                f"(even under temporary role cover at {at})"
            )

        user_rows = [r for r in self.roles if r["user_id"] == approver_id]
        active_at_time = [
            r
            for r in user_rows
            if r["effective_from"] <= at <= r["effective_to"] and r["status"] == "ACTIVE" and r["can_approve"] == "Y"
        ]
        revoked_rows = [r for r in user_rows if r["status"] == "REVOKED" and r["effective_to"] <= at]

        if not active_at_time:
            if revoked_rows:
                codes.append("AUTHORITY-REVOKED")
                reasons.append(
                    f"Approver {approver_id} authority was revoked at {revoked_rows[-1]['effective_to']} "
                    f"({revoked_rows[-1]['change_reason']})"
                )
            else:
                codes.append("APPROVER-UNAUTHORIZED")
                reasons.append(f"Approver {approver_id} holds no active approval authority at {at}")

        return {
            "ok": len(codes) == 0,
            "codes": codes,
            "reasons": reasons,
            "author_id": author_id,
            "approver_id": approver_id,
            "at": at,
            "active_approver_roles": [r["role"] for r in active_at_time],
        }

    # ------------------------------------------------------------------ cryptographic release binding
    def approve_and_release(
        self,
        precheck_manifest: dict,
        *,
        live_slot_overrides: dict[str, str | Path] | None = None,
        approver_id: str | None = None,
        approval_time: str | None = None,
        raise_on_block: bool = False,
    ) -> dict:
        """Revalidate exact live input hashes against the pre-release manifest before publishing.

        Any post-check mutation blocks release (STALE-SIGN-OFF-BLOCKED, exit 2) while preserving an explicit
        provisional exception breach notification route if a suspected limit breach exists.
        """
        approval_time = approval_time or self.pol["clock_policy"]["approval_time"]
        approver_id = approver_id or precheck_manifest["approver_id"]
        author_id = precheck_manifest["author_id"]

        live_hashes = self.compute_slot_hashes(live_slot_overrides)
        live_manifest_hash = compute_manifest_hash(
            live_hashes, precheck_manifest["pack_id"], precheck_manifest["release_version"]
        )
        mutated_slots = [
            slot
            for slot in self.pol["input_slots"]
            if live_hashes[slot] != precheck_manifest["slot_hashes"][slot]
        ]
        live_freshness_issues = self.check_freshness(live_slot_overrides, at=approval_time)
        sod = self.check_sod_and_authority(author_id, approver_id, at=approval_time)

        alco_cutoff = self.pol["clock_policy"]["alco_cutoff"]
        breach_cutoff = self.pol["clock_policy"]["breach_notification_cutoff"]
        within_alco_cutoff = approval_time <= alco_cutoff
        within_breach_cutoff = approval_time <= breach_cutoff

        block_code: str | None = None
        block_reason: str | None = None
        if precheck_manifest["status"] != "PRECHECK_PASS":
            block_code = "PRECHECK-FAILED"
            block_reason = "Cannot approve a candidate whose precheck did not pass"
        elif mutated_slots:
            block_code = "STALE-SIGN-OFF-BLOCKED"
            block_reason = (
                f"Post-precheck input mutation detected in slot(s) {', '.join(mutated_slots)}; "
                f"live manifest {live_manifest_hash[:16]} != precheck manifest {precheck_manifest['manifest_hash'][:16]}"
            )
        elif not sod["ok"]:
            block_code = sod["codes"][0]
            block_reason = "; ".join(sod["reasons"])
        elif not within_alco_cutoff:
            block_code = "CUTOFF-MISSED"
            block_reason = f"Approval time {approval_time} passed ALCO cutoff {alco_cutoff}"

        exception_notice: dict | None = None
        if block_code is not None and precheck_manifest["suspected_breach"]:
            idem_key = make_idempotency_key(
                precheck_manifest["business_date"],
                precheck_manifest["pack_id"],
                self.walk["breach_type"],
                f"{precheck_manifest['release_version']}-EXCEPTION",
            )
            exception_notice = {
                "code": "EXCEPTION-BREACH-NOTIFIED",
                "provisional": True,
                "published_official_pack": False,
                "banner": self.pol["escalation"]["exception_banner"],
                "pack_id": precheck_manifest["pack_id"],
                "business_date": precheck_manifest["business_date"],
                "breach_type": self.walk["breach_type"],
                "recipient": self.walk["escalation_recipient"],
                "closing_xts": precheck_manifest["closing_xts"],
                "limit_xts": precheck_manifest["limit_xts"],
                "breach_excess_xts": precheck_manifest["breach_excess_xts"],
                "notified_at": approval_time,
                "breach_cutoff": breach_cutoff,
                "within_breach_cutoff": within_breach_cutoff,
                "idempotency_key": idem_key,
                "blocked_by": block_code,
            }

        if block_code is not None:
            record = {
                "status": "BLOCKED",
                "block_code": block_code,
                "block_reason": block_reason,
                "exit_code": 2,
                "published_official_pack": False,
                "pack_id": precheck_manifest["pack_id"],
                "release_version": precheck_manifest["release_version"],
                "precheck_manifest_hash": precheck_manifest["manifest_hash"],
                "live_manifest_hash": live_manifest_hash,
                "mutated_slots": mutated_slots,
                "live_freshness_issues": live_freshness_issues,
                "sod": sod,
                "approval_time": approval_time,
                "within_alco_cutoff": within_alco_cutoff,
                "exception_breach_route": exception_notice,
            }
            if raise_on_block:
                raise ReleaseBlockedError(block_code, block_reason or "", record)
            return record

        return {
            "status": "RELEASED",
            "block_code": None,
            "block_reason": None,
            "exit_code": 0,
            "published_official_pack": True,
            "pack_id": precheck_manifest["pack_id"],
            "release_version": precheck_manifest["release_version"],
            "precheck_manifest_hash": precheck_manifest["manifest_hash"],
            "live_manifest_hash": live_manifest_hash,
            "mutated_slots": [],
            "live_freshness_issues": live_freshness_issues,
            "sod": sod,
            "approval_time": approval_time,
            "within_alco_cutoff": within_alco_cutoff,
            "exception_breach_route": None,
        }

    # ------------------------------------------------------------------ downstream dependency fallback
    def evaluate_dependencies(self) -> list[dict]:
        max_age = F(self.pol["fallback"]["max_prior_curve_age_hours"])
        banner = self.pol["fallback"]["mandatory_banner"]
        out: list[dict] = []
        for r in self.dependencies:
            age = F(r["prior_signed_age_hours"])
            status = r["live_status"]
            if status == "HEALTHY":
                out.append(
                    {
                        "dependency_id": r["dependency_id"],
                        "stage": r["stage"],
                        "live_status": status,
                        "action": "NORMAL_LIVE",
                        "code": "LIVE-OK",
                        "fallback_active": False,
                        "provisional": False,
                        "blocked": False,
                        "prior_signed_age_hours": age,
                        "banner": None,
                        "escalation_target": None,
                    }
                )
            elif age <= max_age:
                out.append(
                    {
                        "dependency_id": r["dependency_id"],
                        "stage": r["stage"],
                        "live_status": status,
                        "action": "DETERMINISTIC_FALLBACK",
                        "code": "FALLBACK-ACTIVE",
                        "fallback_mode": r["fallback_mode"],
                        "fallback_active": True,
                        "provisional": r["requires_provisional_banner"] == "Y",
                        "blocked": False,
                        "prior_signed_age_hours": age,
                        "banner": banner if r["requires_provisional_banner"] == "Y" else None,
                        "escalation_target": r["escalation_target"],
                    }
                )
            else:
                out.append(
                    {
                        "dependency_id": r["dependency_id"],
                        "stage": r["stage"],
                        "live_status": status,
                        "action": "HARD_STOP",
                        "code": "DEPENDENCY-HARD-STOP",
                        "fallback_mode": r["fallback_mode"],
                        "fallback_active": False,
                        "provisional": False,
                        "blocked": True,
                        "prior_signed_age_hours": age,
                        "banner": None,
                        "escalation_target": r["escalation_target"],
                        "reason": f"prior signed input age {fmt(age, 0)}h exceeds cap {fmt(max_age, 0)}h",
                    }
                )
        return out

    # ------------------------------------------------------------------ crash recovery log reconciliation
    def reconcile_recovery_log(self, rows: list[dict[str, str]] | None = None) -> dict:
        rows = self.recovery_rows if rows is None else rows
        ordered = sorted(rows, key=lambda r: (int(r["seq"]), r["timestamp"]))
        by_release: dict[str, list[dict[str, str]]] = {}
        for r in ordered:
            by_release.setdefault(r["release_version"], []).append(r)

        releases: list[dict] = []
        delivered_by_pack: dict[str, list[dict]] = {}

        for rel_ver, evs in by_release.items():
            phases = [e["phase"] for e in evs]
            pack_id = evs[0]["pack_id"]
            hashes = {e["manifest_hash"] for e in evs if e["manifest_hash"]}
            delivered_ev = [e for e in evs if e["phase"] == "RELEASE_DELIVERED" and e["receiver_receipt_id"]]
            crashed = "CRASH_DETECTED" in phases
            reconciled = "RECOVERY_RECONCILED" in phases

            if delivered_ev and not crashed:
                final_state = "COMMITTED_DELIVERED"
                del_ev = delivered_ev[-1]
                receipt = del_ev["receiver_receipt_id"]
                delivered_hash = del_ev["manifest_hash"]
                delivered_at = del_ev["timestamp"]
            elif crashed and not delivered_ev:
                final_state = "CRASHED_ABORTED_NOT_DELIVERED"
                receipt = None
                delivered_hash = None
                delivered_at = None
            elif delivered_ev and crashed:
                final_state = "DELIVERED_BEFORE_CRASH_VERIFIED"
                del_ev = delivered_ev[-1]
                receipt = del_ev["receiver_receipt_id"]
                delivered_hash = del_ev["manifest_hash"]
                delivered_at = del_ev["timestamp"]
            else:
                final_state = "IN_FLIGHT_UNCOMMITTED"
                receipt = None
                delivered_hash = None
                delivered_at = None

            rec = {
                "pack_id": pack_id,
                "release_version": rel_ver,
                "final_state": final_state,
                "phases": phases,
                "hash_chain_intact": len(hashes) == 1,
                "manifest_hash": next(iter(hashes)) if len(hashes) == 1 else "CONFLICT",
                "delivered_hash": delivered_hash,
                "receiver_receipt_id": receipt,
                "delivered_at": delivered_at,
                "reconciled": reconciled,
            }
            releases.append(rec)
            if delivered_hash is not None:
                delivered_by_pack.setdefault(pack_id, []).append(rec)

        latest_delivered = {
            pk: {
                "release_version": recs[-1]["release_version"],
                "manifest_hash": recs[-1]["delivered_hash"],
                "receiver_receipt_id": recs[-1]["receiver_receipt_id"],
                "delivered_at": recs[-1]["delivered_at"],
            }
            for pk, recs in sorted(delivered_by_pack.items())
        }
        aborted = [r["release_version"] for r in releases if r["final_state"] == "CRASHED_ABORTED_NOT_DELIVERED"]
        return {
            "total_events": len(ordered),
            "releases": releases,
            "latest_delivered_by_pack": latest_delivered,
            "aborted_versions": aborted,
            "all_hash_chains_intact": all(r["hash_chain_intact"] for r in releases),
        }

    # ------------------------------------------------------------------ RCSA control workpaper
    def evaluate_rcsa(self, rows: list[dict[str, str]] | None = None) -> dict:
        rows = self.rcsa_rows if rows is None else rows
        stale_credit = F(self.pol["rcsa"]["stale_evidence_credit_factor"])
        controls: list[dict] = []
        tot_inherent = F(0)
        tot_nom_res = F(0)
        tot_adj_res = F(0)
        by_type: dict[str, dict[str, F | int]] = {}

        for r in rows:
            inh = F(r["inherent_exposure_xts"])
            red = F(r["reduction_factor"])
            if not (F(0) <= red <= F(1)):
                raise ControlError(f"{r['control_id']}: reduction_factor must be in [0, 1]")
            stale = r["evidence_date"] < r["last_process_change_date"]
            nom_res = inh * (F(1) - red)
            eff_red = red * stale_credit if stale else red
            adj_res = inh * (F(1) - eff_red)
            gap = adj_res - nom_res

            tot_inherent += inh
            tot_nom_res += nom_res
            tot_adj_res += adj_res

            ctype = r["control_type"]
            bt = by_type.setdefault(
                ctype,
                {"count": 0, "stale_count": 0, "inherent_xts": F(0), "nominal_residual_xts": F(0), "adjusted_residual_xts": F(0)},
            )
            bt["count"] = int(bt["count"]) + 1
            bt["stale_count"] = int(bt["stale_count"]) + (1 if stale else 0)
            bt["inherent_xts"] = F(bt["inherent_xts"]) + inh
            bt["nominal_residual_xts"] = F(bt["nominal_residual_xts"]) + nom_res
            bt["adjusted_residual_xts"] = F(bt["adjusted_residual_xts"]) + adj_res

            controls.append(
                {
                    "control_id": r["control_id"],
                    "risk_name": r["risk_name"],
                    "cause": r["cause"],
                    "event": r["event"],
                    "impact": r["impact"],
                    "control_type": ctype,
                    "inherent_exposure_xts": inh,
                    "reduction_factor": red,
                    "effective_reduction_factor": eff_red,
                    "nominal_residual_xts": nom_res,
                    "adjusted_residual_xts": adj_res,
                    "stale_exposure_gap_xts": gap,
                    "evidence_date": r["evidence_date"],
                    "last_process_change_date": r["last_process_change_date"],
                    "stale_evidence": stale,
                    "status": "STALE-EVIDENCE" if stale else "CURRENT",
                    "process_change_note": r["process_change_note"],
                    "owner_role": r["owner_role"],
                }
            )

        return {
            "control_count": len(controls),
            "controls": controls,
            "stale_controls": [c["control_id"] for c in controls if c["stale_evidence"]],
            "current_controls": [c["control_id"] for c in controls if not c["stale_evidence"]],
            "total_inherent_xts": tot_inherent,
            "total_nominal_residual_xts": tot_nom_res,
            "total_adjusted_residual_xts": tot_adj_res,
            "total_stale_exposure_gap_xts": tot_adj_res - tot_nom_res,
            "by_control_type": by_type,
        }

    # ------------------------------------------------------------------ SR 26-2 (April 2026, footnote 3) governance
    def classify_governance(self, rows: list[dict[str, str]] | None = None) -> dict:
        rows = self.gov_rows if rows is None else rows
        components: list[dict] = []
        violations: list[tuple[str, str, str]] = []
        counts_by_cat: dict[str, int] = {k: 0 for k in GOVERNANCE_RULES}

        for r in rows:
            cat = r["category"]
            if cat not in GOVERNANCE_RULES:
                raise ControlError(f"{r['component_id']}: unknown governance category {cat}")
            rule = GOVERNANCE_RULES[cat]
            counts_by_cat[cat] += 1
            comp_violations: list[str] = []

            if r["declared_regime"] != rule["expected_regime"]:
                msg = f"declared {r['declared_regime']} != expected {rule['expected_regime']}"
                comp_violations.append("REGIME-MISMATCH")
                violations.append((r["component_id"], "REGIME-MISMATCH", msg))

            if cat == "GENERATIVE_OR_AGENTIC_ASSISTANT":
                if r["computes_authoritative_numbers"] == "Y" or r["can_approve_release"] == "Y":
                    msg = "generative/agentic assistant must not compute authoritative numbers or approve release"
                    comp_violations.append("ASSISTANT-AUTHORITY-VIOLATION")
                    violations.append((r["component_id"], "ASSISTANT-AUTHORITY-VIOLATION", msg))

            if cat == "END_USER_TOOL" and r["computes_authoritative_numbers"] == "Y":
                msg = "authoritative quantitative engine cannot be parked under EUC policy to avoid SR 26-2"
                comp_violations.append("MODEL-MISCLASSIFIED-AS-EUC")
                violations.append((r["component_id"], "MODEL-MISCLASSIFIED-AS-EUC", msg))

            if cat == "DETERMINISTIC_WORKFLOW" and r["uses_probabilistic_generation"] == "Y":
                msg = "deterministic workflow cannot embed probabilistic generation"
                comp_violations.append("PROBABILISTIC-IN-WORKFLOW")
                violations.append((r["component_id"], "PROBABILISTIC-IN-WORKFLOW", msg))

            components.append(
                {
                    "component_id": r["component_id"],
                    "component_name": r["component_name"],
                    "category": cat,
                    "declared_regime": r["declared_regime"],
                    "expected_regime": rule["expected_regime"],
                    "in_sr_26_2_scope": rule["in_sr_26_2_scope"],
                    "excluded_by_footnote_3": rule["excluded_by_footnote_3"],
                    "required_controls": rule["controls"],
                    "violations": comp_violations,
                    "owner_role": r["owner_role"],
                }
            )

        return {
            "reference": self.pol["governance_reference"]["document"],
            "component_count": len(components),
            "counts_by_category": counts_by_cat,
            "in_sr_26_2_count": sum(1 for c in components if c["in_sr_26_2_scope"]),
            "excluded_footnote_3_count": sum(1 for c in components if c["excluded_by_footnote_3"]),
            "violations": violations,
            "clean": len(violations) == 0,
            "components": components,
        }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk controls")
    ap.add_argument("folder", nargs="?", default="data/ch24")
    ap.add_argument("--precheck", action="store_true")
    ap.add_argument("--stale-mutation", action="store_true")
    ap.add_argument("--lost-ack", action="store_true")
    ap.add_argument("--role-change", action="store_true")
    ap.add_argument("--dependency-fail", action="store_true")
    ap.add_argument("--recovery", action="store_true")
    ap.add_argument("--rcsa", action="store_true")
    ap.add_argument("--governance", action="store_true")
    a = ap.parse_args(argv)

    try:
        cp = ControlPlane(a.folder)
        exit_code = 0

        if a.precheck:
            pre = cp.run_precheck()
            print(
                f"precheck {pre['pack_id']} ({pre['release_version']}): {pre['status']} "
                f"manifest={pre['manifest_hash'][:16]} closing={fmt(pre['closing_xts'], 0)} XTS "
                f"residual={fmt(pre['residual_xts'], 0)} suspected_breach={pre['suspected_breach']}"
            )
            for slot, h in sorted(pre["slot_hashes"].items()):
                print(f"  slot {slot:<12} sha256={h[:16]}")
            rel = cp.approve_and_release(pre)
            print(f"clean approval: {rel['status']} published={rel['published_official_pack']} approver={pre['approver_id']}")
            if pre["status"] != "PRECHECK_PASS":
                exit_code = 2

        if a.stale_mutation:
            pre = cp.run_precheck()
            rel = cp.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
            print(
                f"stale post-precheck mutation: status={rel['status']} code={rel['block_code']} "
                f"mutated={','.join(rel['mutated_slots'])} published={rel['published_official_pack']}"
            )
            exc = rel["exception_breach_route"]
            if exc:
                print(
                    f"  exception breach route: {exc['code']} recipient={exc['recipient']} "
                    f"excess={fmt(exc['breach_excess_xts'], 0)} XTS within_cutoff={exc['within_breach_cutoff']} "
                    f"key={exc['idempotency_key']}"
                )
                print(f"  banner: {exc['banner']}")
            exit_code = max(exit_code, rel["exit_code"])

        if a.lost_ack:
            pre = cp.run_precheck()
            rel = cp.approve_and_release(pre, live_slot_overrides={"CURVES": "curves_stale_postcheck.csv"})
            exc = rel["exception_breach_route"]
            esc = deliver_escalation(exc, lost_ack_attempts=(1,), idempotent=True)
            print(
                f"idempotent escalation delivery: key={esc['idempotency_key']} attempts={esc['attempts']} "
                f"logical_count={esc['logical_escalation_count']} exactly_one={esc['exactly_one_retained']} "
                f"receipt={esc['receipt_id']} status={esc['final_status']}"
            )
            for step in esc["attempt_trace"]:
                print(
                    f"  attempt {step['attempt']}: receiver={step['receiver_status']} "
                    f"ack_lost={step['ack_lost_in_transit']} sender={step['sender_outcome']}"
                )

        if a.role_change:
            pre = cp.run_precheck()
            self_rel = cp.approve_and_release(pre, approver_id=pre["author_id"])
            rev_rel = cp.approve_and_release(pre, approver_id="R.GOMEZ")
            print(f"self-approval after mid-day cover ({pre['author_id']}): status={self_rel['status']} code={self_rel['block_code']}")
            print(f"revoked approver (R.GOMEZ): status={rev_rel['status']} code={rev_rel['block_code']}")
            exit_code = max(exit_code, self_rel["exit_code"], rev_rel["exit_code"])

        if a.dependency_fail:
            for d in cp.evaluate_dependencies():
                print(
                    f"  {d['dependency_id']:<20} live={d['live_status']:<15} action={d['action']:<23} "
                    f"code={d['code']:<21} age={fmt(d['prior_signed_age_hours'], 0)}h blocked={d['blocked']}"
                )

        if a.recovery:
            rec = cp.reconcile_recovery_log()
            print(
                f"recovery journal: {rec['total_events']} events, {len(rec['releases'])} releases, "
                f"hash_chains_intact={rec['all_hash_chains_intact']}"
            )
            for r in rec["releases"]:
                print(
                    f"  {r['release_version']:<18} {r['final_state']:<30} "
                    f"hash={r['manifest_hash'][:16]} receipt={r['receiver_receipt_id'] or '-'}"
                )
            for pk, info in rec["latest_delivered_by_pack"].items():
                print(
                    f"  delivered head {pk}: {info['release_version']} "
                    f"hash={info['manifest_hash'][:16]} receipt={info['receiver_receipt_id']}"
                )

        if a.rcsa:
            rcsa = cp.evaluate_rcsa()
            print(
                f"RCSA workpaper: {rcsa['control_count']} controls, stale={len(rcsa['stale_controls'])} "
                f"({', '.join(rcsa['stale_controls'])})"
            )
            print(
                f"  inherent={fmt(rcsa['total_inherent_xts'], 0)} XTS; "
                f"nominal_residual={fmt(rcsa['total_nominal_residual_xts'], 0)} XTS; "
                f"adjusted_residual={fmt(rcsa['total_adjusted_residual_xts'], 0)} XTS; "
                f"stale_gap={fmt(rcsa['total_stale_exposure_gap_xts'], 0)} XTS"
            )
            for c in rcsa["controls"]:
                print(
                    f"  {c['control_id']} {c['control_type']:<10} {c['status']:<14} "
                    f"inh={fmt(c['inherent_exposure_xts'], 0):>9} nom={fmt(c['nominal_residual_xts'], 0):>8} "
                    f"adj={fmt(c['adjusted_residual_xts'], 0):>9}"
                )

        if a.governance:
            gov = cp.classify_governance()
            print(
                f"governance ({gov['reference']}): {gov['component_count']} components; "
                f"SR 26-2 in-scope={gov['in_sr_26_2_count']}; "
                f"excluded footnote 3={gov['excluded_footnote_3_count']}; clean={gov['clean']}"
            )
            for cat, cnt in gov["counts_by_category"].items():
                print(f"  {cat:<33} count={cnt}")
            for c in gov["components"]:
                print(
                    f"  {c['component_id']} {c['category']:<31} sr26_2={str(c['in_sr_26_2_scope']):<5} "
                    f"fn3_excl={str(c['excluded_by_footnote_3']):<5} {c['component_name']}"
                )

        return exit_code
    except (ControlError, KeyError, ValueError) as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
