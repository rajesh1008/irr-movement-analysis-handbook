"""Chapter 29: incident reconstruction (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Replays an official close after a late market quote (QT-LATE-5Y arriving at 2027-02-11T19:45:00 after the 18:00 cutoff),
traces its exact arithmetic impact through a dependency DAG to two signed dependent outputs (ALCO-PACK-20270211 and
REG-RET-20270211) while leaving an unaffected XTR-only neighbour (SUB-SOUTH-LOCAL-20270211) untouched.

Core invariants enforced:
  1. Immutable historical snapshots MUST be frozen with SHA-256 digests (freeze_historical_views) before any reissue is
     permitted; attempting reissue without prior freeze raises UnfrozenHistoryError ('UNFROZEN-HISTORY-REJECTED', exit 2).
  2. Every change is strictly classified as ECONOMIC_CHANGE, CORRECTED_OBSERVATION, or PRESENTATION_ONLY; presentation-only
     edits may never trigger economic restatements.
  3. Dependency register auditing detects MISSING-DEPENDENT-REISSUE (e.g., broken register omitting REG-RET-20270211) and
     SPURIOUS-UNAFFECTED-REISSUE, blocks sign-off, and repairs the register to reissue only truly dependent outputs.
  4. Rollback survival verification (simulate_rollback) proves mathematically that rolling back a faulty reissue preserves
     both the original recipient lists and the immutable historical archive with identical SHA-256 digests.

All numeric quantities are exact Fractions; display rounds half-up via baselines.fmt. Synthetic throughout.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
from collections import deque
from fractions import Fraction as F
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from . import baselines as bl

fmt = bl.fmt

ECONOMIC_CHANGE = "ECONOMIC_CHANGE"
CORRECTED_OBSERVATION = "CORRECTED_OBSERVATION"
PRESENTATION_ONLY = "PRESENTATION_ONLY"
VALID_CHANGE_CATEGORIES = (ECONOMIC_CHANGE, CORRECTED_OBSERVATION, PRESENTATION_ONLY)

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "ch29"


class IncidentReconError(ValueError):
    """Base error for Chapter 29 incident reconstruction violations."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


class UnfrozenHistoryError(IncidentReconError):
    """Raised when a reissue is attempted without a verified immutable historical freeze."""

    def __init__(self, message: str = "cannot reissue outputs before freezing immutable historical views"):
        super().__init__("UNFROZEN-HISTORY-REJECTED", message)


class PresentationRestatementError(IncidentReconError):
    """Raised when a PRESENTATION_ONLY edit attempts to trigger an economic restatement."""

    def __init__(self, message: str = "presentation-only edits cannot trigger economic restatements"):
        super().__init__("PRESENTATION-RESTATEMENT-BLOCKED", message)


class RegisterAuditError(IncidentReconError):
    """Raised when a reissue register fails dependency auditing."""


# ---------------------------------------------------------------------------
# Canonical exact-rational hashing & valuation helpers
# ---------------------------------------------------------------------------

def _canon_val(v: Any) -> Any:
    if isinstance(v, F):
        return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
    if isinstance(v, dict):
        return {str(k): _canon_val(val) for k, val in sorted(v.items())}
    if isinstance(v, (list, tuple)):
        return [_canon_val(x) for x in v]
    return v


def canonical_json(obj: Any) -> str:
    return json.dumps(_canon_val(obj), sort_keys=True, separators=(",", ":"))


def sha256_canonical(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def pv_fixed_exact(balance: F, coupon: F, maturity_years: int, rate: F) -> F:
    """Exact rational present value of an annually compounded fixed-rate bullet instrument."""
    total = F(0)
    one_plus_r = F(1) + rate
    for t in range(1, maturity_years + 1):
        cf = balance * coupon + (balance if t == maturity_years else F(0))
        total += cf / (one_plus_r ** t)
    return total


def ev_sens_book(book_spec: dict, rate: F, shock_bp: int) -> F:
    """Exact shock-minus-base economic value sensitivity for a book."""
    shock = F(shock_bp, 10000)
    total = F(0)
    for pos in book_spec["positions"]:
        sign = F(1) if pos["side"] == "asset" else F(-1)
        bal = F(pos["balance"])
        cpn = F(pos["coupon"])
        mat = int(pos["maturity_years"])
        pv_base = pv_fixed_exact(bal, cpn, mat, rate)
        pv_shock = pv_fixed_exact(bal, cpn, mat, rate + shock)
        total += sign * (pv_shock - pv_base)
    return total


def _iso_dt(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts)


# ---------------------------------------------------------------------------
# Strict 3-way change classification
# ---------------------------------------------------------------------------

def classify_change(change: dict) -> dict:
    """Classify a change strictly into ECONOMIC_CHANGE, CORRECTED_OBSERVATION, or PRESENTATION_ONLY.

    Rules:
      - If underlying_exposure_changed is True -> ECONOMIC_CHANGE (new economic state; not a historical restatement).
      - Else if observation_input_changed is True (and numeric_values_changed is True) -> CORRECTED_OBSERVATION
        (same business date observation corrected after publication -> requires controlled restatement/reissue).
      - Else if numeric_values_changed is False -> PRESENTATION_ONLY
        (label/format/typo only -> NEVER triggers an economic restatement).
    """
    underlying = bool(change.get("underlying_exposure_changed", False))
    obs_changed = bool(change.get("observation_input_changed", False))
    num_changed = bool(change.get("numeric_values_changed", False))

    if underlying:
        category = ECONOMIC_CHANGE
        requires_economic_restatement = False
        reissue_allowed = False
        rationale = "Underlying contractual exposure changed on a new business date; record as new movement, not restatement."
    elif obs_changed and num_changed:
        category = CORRECTED_OBSERVATION
        requires_economic_restatement = True
        reissue_allowed = True
        rationale = "Observed input for the same business date was corrected after publication; dependent outputs require controlled reissue."
    elif not underlying and not obs_changed and not num_changed:
        category = PRESENTATION_ONLY
        requires_economic_restatement = False
        reissue_allowed = False
        rationale = "Display/formatting edit only with zero numeric change; strictly forbidden from triggering an economic restatement."
    else:
        raise IncidentReconError(
            "AMBIGUOUS-CHANGE-CLASSIFICATION",
            f"change {change.get('change_id')}: inconsistent flags "
            f"(underlying={underlying}, obs={obs_changed}, numeric={num_changed})",
        )

    return {
        "change_id": change["change_id"],
        "target_node": change["target_node"],
        "business_date": change["business_date"],
        "category": category,
        "requires_economic_restatement": requires_economic_restatement,
        "reissue_allowed": reissue_allowed,
        "rationale": rationale,
        "description": change.get("description", ""),
    }


def guard_economic_restatement(change: dict) -> dict:
    """Validate that a change is legally permitted to trigger an economic restatement."""
    cls = classify_change(change)
    if cls["category"] == PRESENTATION_ONLY:
        raise PresentationRestatementError(
            f"change {cls['change_id']} is PRESENTATION_ONLY and cannot trigger an economic restatement"
        )
    if cls["category"] == ECONOMIC_CHANGE:
        raise IncidentReconError(
            "ECONOMIC-CHANGE-NOT-RESTATEMENT",
            f"change {cls['change_id']} is ECONOMIC_CHANGE and must be booked as a new date movement, not a historical restatement",
        )
    return cls


# ---------------------------------------------------------------------------
# Immutable historical freeze
# ---------------------------------------------------------------------------

def freeze_historical_views(
    output_records: Sequence[dict],
    frozen_at: str = "2027-02-11T20:00:00",
    frozen_by: str = "INCIDENT-LEAD",
) -> dict:
    """Create immutable historical snapshots with SHA-256 digests prior to any reissue."""
    if not output_records:
        raise IncidentReconError("EMPTY-FREEZE-SET", "cannot freeze an empty set of outputs")

    snapshots: Dict[str, dict] = {}
    for rec in sorted(output_records, key=lambda r: r["output_id"]):
        payload = {
            "output_id": rec["output_id"],
            "version": rec["version"],
            "signed_at": rec["signed_at"],
            "signed_by": rec["signed_by"],
            "source_node": rec["source_node"],
            "currency": rec["currency"],
            "metric": rec["metric"],
            "value": rec["value"],
            "recipients": list(rec["recipients"]),
        }
        digest = sha256_canonical(payload)
        recipients_digest = sha256_canonical(list(rec["recipients"]))
        snapshots[rec["output_id"]] = {
            "output_id": rec["output_id"],
            "version": rec["version"],
            "signed_at": rec["signed_at"],
            "signed_by": rec["signed_by"],
            "source_node": rec["source_node"],
            "currency": rec["currency"],
            "metric": rec["metric"],
            "value": rec["value"],
            "recipients": tuple(rec["recipients"]),
            "recipients_sha256": recipients_digest,
            "sha256": digest,
            "frozen_at": frozen_at,
            "frozen_by": frozen_by,
        }

    seal_input = {oid: snap["sha256"] for oid, snap in sorted(snapshots.items())}
    freeze_seal = sha256_canonical(seal_input)
    return {
        "status": "FROZEN",
        "frozen_at": frozen_at,
        "frozen_by": frozen_by,
        "snapshots": snapshots,
        "freeze_seal_sha256": freeze_seal,
    }


def verify_frozen_archive(frozen_archive: Optional[dict]) -> Tuple[bool, List[str]]:
    """Recompute every snapshot SHA-256 digest and the archive seal."""
    if not frozen_archive or frozen_archive.get("status") != "FROZEN":
        return False, ["UNFROZEN-HISTORY-REJECTED: archive is missing or not in FROZEN state"]
    snaps = frozen_archive.get("snapshots", {})
    if not snaps:
        return False, ["UNFROZEN-HISTORY-REJECTED: frozen archive contains no snapshots"]
    errors: List[str] = []
    for oid, snap in sorted(snaps.items()):
        payload = {
            "output_id": snap["output_id"],
            "version": snap["version"],
            "signed_at": snap["signed_at"],
            "signed_by": snap["signed_by"],
            "source_node": snap["source_node"],
            "currency": snap["currency"],
            "metric": snap["metric"],
            "value": snap["value"],
            "recipients": list(snap["recipients"]),
        }
        recomputed = sha256_canonical(payload)
        if recomputed != snap["sha256"]:
            errors.append(f"ARCHIVE-TAMPERED: {oid} hash mismatch ({recomputed[:16]} != {snap['sha256'][:16]})")
        rec_hash = sha256_canonical(list(snap["recipients"]))
        if rec_hash != snap["recipients_sha256"]:
            errors.append(f"RECIPIENTS-TAMPERED: {oid} recipient hash mismatch")
    seal_recomputed = sha256_canonical({oid: snap["sha256"] for oid, snap in sorted(snaps.items())})
    if seal_recomputed != frozen_archive.get("freeze_seal_sha256"):
        errors.append("ARCHIVE-SEAL-MISMATCH: aggregate freeze_seal_sha256 does not match snapshots")
    return len(errors) == 0, errors


# ---------------------------------------------------------------------------
# Main Incident Reconstruction Engine
# ---------------------------------------------------------------------------

class IncidentRecon:
    """Chapter 29 incident reconstruction engine for a late market quote replay."""

    def __init__(self, folder: str | Path = DEFAULT_DATA_DIR):
        self.folder = Path(folder)
        self.policy = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.quotes = {q["quote_id"]: q for q in json.loads((self.folder / "quotes.json").read_text(encoding="utf-8"))}
        self.dag = json.loads((self.folder / "dag.json").read_text(encoding="utf-8"))
        self.books = json.loads((self.folder / "books.json").read_text(encoding="utf-8"))
        self.outputs = json.loads((self.folder / "outputs.json").read_text(encoding="utf-8"))
        self.outputs_by_id = {o["output_id"]: o for o in self.outputs}
        self.events = json.loads((self.folder / "events.json").read_text(encoding="utf-8"))
        self.changes = json.loads((self.folder / "changes.json").read_text(encoding="utf-8"))
        self.broken_register = json.loads(
            (self.folder / "reissue_register_broken.json").read_text(encoding="utf-8")
        )

        self.nodes_by_id = {n["id"]: n for n in self.dag["nodes"]}
        self.adj: Dict[str, List[str]] = {n["id"]: [] for n in self.dag["nodes"]}
        self.rev_adj: Dict[str, List[str]] = {n["id"]: [] for n in self.dag["nodes"]}
        for edge in self.dag["edges"]:
            self.adj[edge["source"]].append(edge["target"])
            self.rev_adj[edge["target"]].append(edge["source"])
        for k in self.adj:
            self.adj[k].sort()
        for k in self.rev_adj:
            self.rev_adj[k].sort()

        self._validate_dag_acyclic()

    def _validate_dag_acyclic(self) -> None:
        indeg = {nid: len(self.rev_adj[nid]) for nid in self.nodes_by_id}
        q = deque(sorted(nid for nid, d in indeg.items() if d == 0))
        visited = 0
        while q:
            u = q.popleft()
            visited += 1
            for v in self.adj[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)
        if visited != len(self.nodes_by_id):
            raise IncidentReconError("DAG-CYCLE-DETECTED", "dependency graph contains a cycle")

    # ------------------------------------------------------------------ timeline
    def timeline(self) -> List[dict]:
        """Chronological incident timeline annotated with cutoff status and minutes post-cutoff."""
        cutoff = _iso_dt(self.policy["cutoff_time"])
        ordered = sorted(self.events, key=lambda e: (e["timestamp"], e["event_id"]))
        out: List[dict] = []
        for ev in ordered:
            ts = _iso_dt(ev["timestamp"])
            delta_min = int((ts - cutoff).total_seconds() // 60)
            out.append({
                "event_id": ev["event_id"],
                "timestamp": ev["timestamp"],
                "actor": ev["actor"],
                "node_id": ev["node_id"],
                "kind": ev["kind"],
                "after_cutoff": ts > cutoff,
                "minutes_from_cutoff": delta_min,
                "detail": ev["detail"],
            })
        return out

    def late_quote_summary(self, quote_id: str = "QT-LATE-5Y") -> dict:
        q = self.quotes[quote_id]
        orig = F(q["original_rate"])
        rev = F(q["revised_rate"])
        arrival = _iso_dt(q["arrival_time"])
        cutoff = _iso_dt(q["cutoff_time"])
        delay_min = int((arrival - cutoff).total_seconds() // 60)
        return {
            "quote_id": quote_id,
            "currency": q["currency"],
            "tenor": q["tenor"],
            "original_rate": orig,
            "revised_rate": rev,
            "rate_delta": rev - orig,
            "rate_delta_bp": (rev - orig) * F(10000),
            "arrival_time": q["arrival_time"],
            "cutoff_time": q["cutoff_time"],
            "minutes_after_cutoff": delay_min,
            "is_late": arrival > cutoff,
        }

    # ------------------------------------------------------------------ DAG traversal
    def downstream_nodes(self, start_node: str) -> List[str]:
        """All nodes reachable from start_node (including start_node), BFS deterministic order."""
        if start_node not in self.nodes_by_id:
            raise IncidentReconError("UNKNOWN-NODE", f"node {start_node!r} not in DAG")
        seen: Set[str] = {start_node}
        order: List[str] = []
        q = deque([start_node])
        while q:
            u = q.popleft()
            order.append(u)
            for v in self.adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        return order

    def dependent_outputs(self, trigger_node: str = "QT-LATE-5Y") -> List[str]:
        """Sorted list of signed leaf outputs transitively dependent on trigger_node."""
        reached = set(self.downstream_nodes(trigger_node))
        return sorted(o["output_id"] for o in self.outputs if o["output_id"] in reached)

    def unaffected_outputs(self, trigger_node: str = "QT-LATE-5Y") -> List[str]:
        """Sorted list of signed leaf outputs NOT reachable from trigger_node."""
        dep = set(self.dependent_outputs(trigger_node))
        return sorted(o["output_id"] for o in self.outputs if o["output_id"] not in dep)

    def dependency_paths(self, start_node: str, target_node: str) -> List[List[str]]:
        """All directed paths from start_node to target_node."""
        paths: List[List[str]] = []

        def _dfs(cur: str, path: List[str]) -> None:
            if cur == target_node:
                paths.append(list(path))
                return
            for nxt in self.adj[cur]:
                path.append(nxt)
                _dfs(nxt, path)
                path.pop()

        _dfs(start_node, [start_node])
        return paths

    # ------------------------------------------------------------------ Exact valuation
    def evaluate_state(self, use_revised: bool = False) -> Dict[str, F]:
        """Compute exact Fraction EV_SENS at every book, aggregation, and output node."""
        shock_bp = int(self.policy["shock_bp"])
        fx_xtr = F(self.policy["fx_rates"]["XTR"])
        rate_map = {
            qid: F(q["revised_rate"] if use_revised else q["original_rate"])
            for qid, q in self.quotes.items()
        }

        vals: Dict[str, F] = {}
        for book_id, spec in sorted(self.books.items()):
            r = rate_map[spec["quote_id"]]
            vals[book_id] = ev_sens_book(spec, r, shock_bp)

        vals["GROUP-CONSOL-20270211"] = vals["BOOK-NORTH-XTS"] + fx_xtr * vals["BOOK-SOUTH-XTR"]

        for out in self.outputs:
            vals[out["output_id"]] = vals[out["source_node"]]
        return vals

    def build_output_records(self, use_revised: bool = False) -> List[dict]:
        vals = self.evaluate_state(use_revised=use_revised)
        ver = "v2" if use_revised else "v1"
        records: List[dict] = []
        for o in sorted(self.outputs, key=lambda x: x["output_id"]):
            rec = dict(o)
            rec["version"] = ver if (use_revised and o["output_id"] in self.dependent_outputs()) else "v1"
            rec["value"] = vals[o["output_id"]]
            records.append(rec)
        return records

    def trace_restated_number(self, trigger_node: str = "QT-LATE-5Y") -> dict:
        """Follow the exact restated number from QT-LATE-5Y through every DAG node and output."""
        v1_vals = self.evaluate_state(use_revised=False)
        v2_vals = self.evaluate_state(use_revised=True)
        q_info = self.late_quote_summary(trigger_node)
        dep = set(self.dependent_outputs(trigger_node))
        threshold = F(self.policy["materiality_threshold_kxts"])

        node_trace: List[dict] = []
        for nid in ("BOOK-NORTH-XTS", "BOOK-SOUTH-XTR", "GROUP-CONSOL-20270211"):
            d = v2_vals[nid] - v1_vals[nid]
            node_trace.append({
                "node_id": nid,
                "currency": self.nodes_by_id[nid]["currency"],
                "v1_value": v1_vals[nid],
                "v2_value": v2_vals[nid],
                "delta": d,
                "affected": d != F(0),
            })

        output_trace: List[dict] = []
        for o in sorted(self.outputs, key=lambda x: x["output_id"]):
            oid = o["output_id"]
            d = v2_vals[oid] - v1_vals[oid]
            paths = self.dependency_paths(trigger_node, oid)
            output_trace.append({
                "output_id": oid,
                "currency": o["currency"],
                "metric": o["metric"],
                "v1_value": v1_vals[oid],
                "v2_value": v2_vals[oid],
                "delta": d,
                "dependent": oid in dep,
                "material": abs(d) >= threshold,
                "requires_reissue": (oid in dep) and (d != F(0)),
                "paths": paths,
                "recipients": list(o["recipients"]),
            })

        return {
            "incident_id": self.policy["incident_id"],
            "trigger_quote": q_info,
            "materiality_threshold_kxts": threshold,
            "intermediate_nodes": node_trace,
            "outputs": output_trace,
        }

    # ------------------------------------------------------------------ Freeze & Classify
    def freeze_v1(self, frozen_at: str = "2027-02-11T20:00:00", frozen_by: str = "INCIDENT-LEAD") -> dict:
        v1_records = self.build_output_records(use_revised=False)
        return freeze_historical_views(v1_records, frozen_at=frozen_at, frozen_by=frozen_by)

    def classify_all_changes(self) -> List[dict]:
        return [classify_change(c) for c in self.changes]

    # ------------------------------------------------------------------ Audit & Repair Register
    def audit_reissue_register(self, register: dict) -> dict:
        """Audit a reissue register against exact DAG dependency reachability."""
        trigger = register.get("trigger_node", "QT-LATE-5Y")
        expected_reissue = set(self.dependent_outputs(trigger))
        expected_unaffected = set(self.unaffected_outputs(trigger))

        entries_by_id = {e["output_id"]: e for e in register.get("entries", [])}
        scheduled_reissue = {
            oid for oid, e in entries_by_id.items() if e.get("action") == "REISSUE"
        }

        issues: List[dict] = []
        missing = sorted(expected_reissue - scheduled_reissue)
        for oid in missing:
            issues.append({
                "code": "MISSING-DEPENDENT-REISSUE",
                "output_id": oid,
                "detail": (
                    f"{oid} is transitively dependent on {trigger} via "
                    f"{' -> '.join(self.dependency_paths(trigger, oid)[0])} but is omitted from REISSUE"
                ),
            })

        spurious = sorted(scheduled_reissue & expected_unaffected)
        for oid in spurious:
            issues.append({
                "code": "SPURIOUS-UNAFFECTED-REISSUE",
                "output_id": oid,
                "detail": f"{oid} has no dependency path from {trigger} and must NOT be reissued",
            })

        unknown = sorted(set(entries_by_id) - set(self.outputs_by_id))
        for oid in unknown:
            issues.append({
                "code": "UNKNOWN-OUTPUT-IN-REGISTER",
                "output_id": oid,
                "detail": f"{oid} does not exist in signed outputs catalogue",
            })

        unaccounted = sorted(expected_unaffected - set(entries_by_id))
        for oid in unaccounted:
            issues.append({
                "code": "UNACCOUNTED-NEIGHBOUR",
                "output_id": oid,
                "detail": f"{oid} is unaffected and should be explicitly logged as NO_REISSUE",
            })

        return {
            "register_id": register.get("register_id", "UNKNOWN"),
            "trigger_node": trigger,
            "expected_reissue": sorted(expected_reissue),
            "expected_unaffected": sorted(expected_unaffected),
            "scheduled_reissue": sorted(scheduled_reissue),
            "missing_dependent": missing,
            "spurious_unaffected": spurious,
            "issues": issues,
            "signoff_allowed": len(issues) == 0,
        }

    def repair_reissue_register(self, register: dict) -> dict:
        """Produce a repaired register scheduling REISSUE strictly for dependent outputs and NO_REISSUE for neighbours."""
        trigger = register.get("trigger_node", "QT-LATE-5Y")
        dep = set(self.dependent_outputs(trigger))
        repaired_entries: List[dict] = []
        for oid in sorted(self.outputs_by_id):
            if oid in dep:
                path_str = " -> ".join(self.dependency_paths(trigger, oid)[0])
                repaired_entries.append({
                    "output_id": oid,
                    "action": "REISSUE",
                    "from_version": "v1",
                    "to_version": "v2",
                    "reason": f"Dependent on {trigger} via {path_str}",
                })
            else:
                repaired_entries.append({
                    "output_id": oid,
                    "action": "NO_REISSUE",
                    "from_version": "v1",
                    "to_version": "v1",
                    "reason": f"Unaffected neighbour (no path from {trigger}; XTR curve only)",
                })

        return {
            "register_id": register.get("register_id", "REG").replace("BROKEN", "REPAIRED"),
            "incident_id": register.get("incident_id", self.policy["incident_id"]),
            "trigger_node": trigger,
            "prepared_by": "INCIDENT-LEAD",
            "repaired_from": register.get("register_id", "UNKNOWN"),
            "entries": repaired_entries,
        }

    # ------------------------------------------------------------------ Execute Reissue
    def execute_reissue(
        self,
        register: dict,
        frozen_archive: Optional[dict],
        change: Optional[dict] = None,
        issued_at: str = "2027-02-11T20:15:00",
    ) -> dict:
        """Execute controlled reissue.

        Mandatory preconditions:
          1. frozen_archive must exist and pass SHA-256 verification; else raises UnfrozenHistoryError
             ('UNFROZEN-HISTORY-REJECTED').
          2. If a change record is provided, it must be CORRECTED_OBSERVATION (never PRESENTATION_ONLY).
          3. register must pass audit_reissue_register cleanly (signoff_allowed == True).
        """
        ok, errs = verify_frozen_archive(frozen_archive)
        if not ok:
            raise UnfrozenHistoryError("; ".join(errs))

        if change is not None:
            guard_economic_restatement(change)

        audit = self.audit_reissue_register(register)
        if not audit["signoff_allowed"]:
            first = audit["issues"][0]
            raise RegisterAuditError(first["code"], first["detail"])

        v1_vals = self.evaluate_state(use_revised=False)
        v2_vals = self.evaluate_state(use_revised=True)

        reissued: List[dict] = []
        untouched: List[dict] = []
        for entry in sorted(register["entries"], key=lambda e: e["output_id"]):
            oid = entry["output_id"]
            meta = self.outputs_by_id[oid]
            snap = frozen_archive["snapshots"][oid]
            if entry["action"] == "REISSUE":
                v2_payload = {
                    "output_id": oid,
                    "version": "v2",
                    "supersedes": "v1",
                    "supersedes_sha256": snap["sha256"],
                    "issued_at": issued_at,
                    "source_node": meta["source_node"],
                    "currency": meta["currency"],
                    "metric": meta["metric"],
                    "value": v2_vals[oid],
                    "delta_vs_v1": v2_vals[oid] - v1_vals[oid],
                    "recipients": list(meta["recipients"]),
                }
                v2_payload["sha256"] = sha256_canonical(v2_payload)
                reissued.append(v2_payload)
            else:
                untouched.append({
                    "output_id": oid,
                    "version": "v1",
                    "status": "UNTOUCHED",
                    "value": v1_vals[oid],
                    "delta_vs_v1": F(0),
                    "sha256": snap["sha256"],
                    "recipients": list(meta["recipients"]),
                })

        return {
            "incident_id": self.policy["incident_id"],
            "register_id": register["register_id"],
            "issued_at": issued_at,
            "freeze_seal_sha256": frozen_archive["freeze_seal_sha256"],
            "reissued": reissued,
            "untouched": untouched,
            "status": "REISSUED",
        }

    # ------------------------------------------------------------------ Rollback Survival
    def simulate_rollback(
        self,
        frozen_archive: Optional[dict],
        faulty_delta_override: F = F("-9999.00"),
        rolled_back_at: str = "2027-02-11T20:30:00",
    ) -> dict:
        """Simulate staging a faulty reissue and rolling it back.

        Proves mathematically that:
          - Every frozen v1 archive snapshot retains its exact pre-reissue SHA-256 hash.
          - The aggregate archive freeze_seal_sha256 is unchanged.
          - Every output's original recipient list survives with identical order and SHA-256 digest.
          - Active head values and hashes match frozen v1 snapshots bit-for-bit after rollback.
        """
        ok, errs = verify_frozen_archive(frozen_archive)
        if not ok:
            raise UnfrozenHistoryError("; ".join(errs))

        # Capture pre-reissue reference state (deep copies)
        pre_seal = frozen_archive["freeze_seal_sha256"]
        pre_hashes = {oid: snap["sha256"] for oid, snap in sorted(frozen_archive["snapshots"].items())}
        pre_recipients = {oid: list(snap["recipients"]) for oid, snap in sorted(frozen_archive["snapshots"].items())}
        pre_recipient_hashes = {
            oid: snap["recipients_sha256"] for oid, snap in sorted(frozen_archive["snapshots"].items())
        }

        # Active state starts at frozen v1
        active: Dict[str, dict] = {}
        for oid, snap in sorted(frozen_archive["snapshots"].items()):
            active[oid] = {
                "output_id": oid,
                "version": snap["version"],
                "value": snap["value"],
                "recipients": list(snap["recipients"]),
                "sha256": snap["sha256"],
            }

        # Stage a faulty v2 reissue on dependent outputs (e.g., corrupted scaling error)
        faulty_records: List[dict] = []
        for oid in self.dependent_outputs():
            snap = frozen_archive["snapshots"][oid]
            faulty_val = snap["value"] + faulty_delta_override
            faulty_payload = {
                "output_id": oid,
                "version": "v2-FAULTY",
                "supersedes": "v1",
                "value": faulty_val,
                "recipients": list(snap["recipients"]),
            }
            faulty_hash = sha256_canonical(faulty_payload)
            faulty_records.append({
                "output_id": oid,
                "version": "v2-FAULTY",
                "faulty_value": faulty_val,
                "faulty_sha256": faulty_hash,
                "status": "ROLLED_BACK",
            })
            active[oid] = {
                "output_id": oid,
                "version": "v2-FAULTY",
                "value": faulty_val,
                "recipients": list(snap["recipients"]),
                "sha256": faulty_hash,
            }

        # Execute rollback: restore every active pointer from immutable frozen v1 archive
        for oid, snap in sorted(frozen_archive["snapshots"].items()):
            active[oid] = {
                "output_id": oid,
                "version": snap["version"],
                "value": snap["value"],
                "recipients": list(snap["recipients"]),
                "sha256": snap["sha256"],
            }

        # Verify survival invariants
        archive_ok, archive_errs = verify_frozen_archive(frozen_archive)
        post_seal = frozen_archive["freeze_seal_sha256"]
        post_hashes = {oid: snap["sha256"] for oid, snap in sorted(frozen_archive["snapshots"].items())}
        post_recipients = {oid: list(active[oid]["recipients"]) for oid in sorted(active)}
        post_recipient_hashes = {oid: sha256_canonical(post_recipients[oid]) for oid in sorted(active)}
        active_matches_v1 = all(
            active[oid]["version"] == "v1"
            and active[oid]["value"] == frozen_archive["snapshots"][oid]["value"]
            and active[oid]["sha256"] == pre_hashes[oid]
            for oid in sorted(pre_hashes)
        )

        return {
            "incident_id": self.policy["incident_id"],
            "rolled_back_at": rolled_back_at,
            "faulty_reissues": faulty_records,
            "pre_freeze_seal_sha256": pre_seal,
            "post_freeze_seal_sha256": post_seal,
            "freeze_seal_intact": archive_ok and (pre_seal == post_seal),
            "archive_hashes_intact": archive_ok and (pre_hashes == post_hashes),
            "recipients_intact": (pre_recipients == post_recipients) and (pre_recipient_hashes == post_recipient_hashes),
            "active_matches_frozen_v1": active_matches_v1,
            "archive_errors": archive_errs,
            "recipient_lists": post_recipients,
            "restored_hashes": {oid: active[oid]["sha256"] for oid in sorted(active)},
        }


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk incident-recon")
    ap.add_argument("folder", nargs="?", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--timeline", action="store_true", help="print incident timeline from late quote through reissue")
    ap.add_argument("--freeze", action="store_true", help="freeze immutable historical v1 snapshots with SHA-256 digests")
    ap.add_argument("--classify", action="store_true", help="classify changes into ECONOMIC_CHANGE / CORRECTED_OBSERVATION / PRESENTATION_ONLY")
    ap.add_argument("--audit-register", action="store_true", help="audit reissue register against DAG dependencies")
    ap.add_argument("--register", default=None, help="path to register JSON (defaults to reissue_register_broken.json for audit unless --repair)")
    ap.add_argument("--repair", action="store_true", help="repair broken reissue register before auditing/reissuing")
    ap.add_argument("--reissue", action="store_true", help="execute controlled reissue (requires --freeze, else UNFROZEN-HISTORY-REJECTED exit 2)")
    ap.add_argument("--rollback", action="store_true", help="simulate faulty reissue and verify rollback survival")
    ap.add_argument("--trace-number", action="store_true", help="trace restated number from QT-LATE-5Y through every output")
    a = ap.parse_args(argv)

    try:
        eng = IncidentRecon(a.folder)
        frozen_archive: Optional[dict] = None

        if a.timeline:
            q = eng.late_quote_summary()
            print(
                f"INCIDENT TIMELINE {eng.policy['incident_id']} "
                f"(cutoff {q['cutoff_time']}, late quote {q['quote_id']} at {q['arrival_time']}, "
                f"+{q['minutes_after_cutoff']} min post-cutoff)"
            )
            for ev in eng.timeline():
                flag = "POST-CUTOFF" if ev["after_cutoff"] else "PRE-CUTOFF "
                print(f"  {ev['event_id']} {ev['timestamp']} [{flag} {ev['minutes_from_cutoff']:+4d}m] {ev['node_id']:<25} {ev['kind']}: {ev['detail']}")

        if a.freeze:
            frozen_archive = eng.freeze_v1()
            print(f"HISTORICAL FREEZE status={frozen_archive['status']} seal={frozen_archive['freeze_seal_sha256'][:16]}")
            for oid, snap in sorted(frozen_archive["snapshots"].items()):
                print(
                    f"  {oid:<26} {snap['version']} val={fmt(snap['value'], 2):>12} {snap['currency']} "
                    f"sha256={snap['sha256'][:16]} recipients={','.join(snap['recipients'])}"
                )

        if a.classify:
            print("CHANGE CLASSIFICATION")
            for cls in eng.classify_all_changes():
                print(
                    f"  {cls['change_id']} {cls['target_node']:<20} {cls['category']:<22} "
                    f"restatement={cls['requires_economic_restatement']} | {cls['description']}"
                )

        reg = (
            json.loads(Path(a.register).read_text(encoding="utf-8"))
            if a.register
            else copy.deepcopy(eng.broken_register)
        )
        if a.repair:
            reg = eng.repair_reissue_register(reg)

        if a.audit_register:
            audit = eng.audit_reissue_register(reg)
            print(
                f"REGISTER AUDIT {audit['register_id']} trigger={audit['trigger_node']} "
                f"signoff_allowed={audit['signoff_allowed']}"
            )
            print(f"  expected_reissue    : {', '.join(audit['expected_reissue'])}")
            print(f"  expected_unaffected : {', '.join(audit['expected_unaffected'])}")
            print(f"  scheduled_reissue   : {', '.join(audit['scheduled_reissue'])}")
            for iss in audit["issues"]:
                print(f"  BLOCKED {iss['code']}: {iss['detail']}")
            if not audit["signoff_allowed"]:
                return 2

        if a.trace_number:
            tr = eng.trace_restated_number()
            q = tr["trigger_quote"]
            print(
                f"NUMBER TRACE {q['quote_id']}: {fmt(q['original_rate'] * 100, 2)}% -> "
                f"{fmt(q['revised_rate'] * 100, 2)}% ({fmt(q['rate_delta_bp'], 0, True)} bp)"
            )
            for node in tr["intermediate_nodes"]:
                print(
                    f"  NODE   {node['node_id']:<26} {node['currency']} "
                    f"v1={fmt(node['v1_value'], 2):>12} v2={fmt(node['v2_value'], 2):>12} delta={fmt(node['delta'], 2, True):>10}"
                )
            for out in tr["outputs"]:
                status = "REISSUE" if out["requires_reissue"] else "UNTOUCHED"
                print(
                    f"  OUTPUT {out['output_id']:<26} {out['currency']} "
                    f"v1={fmt(out['v1_value'], 2):>12} v2={fmt(out['v2_value'], 2):>12} delta={fmt(out['delta'], 2, True):>10} [{status}]"
                )

        if a.reissue:
            # Use repaired register if --repair or custom --register was given; otherwise repair only if explicitly requested
            target_reg = reg if (a.repair or a.register) else eng.repair_reissue_register(eng.broken_register)
            res = eng.execute_reissue(target_reg, frozen_archive=frozen_archive, change=eng.changes[0])
            print(f"REISSUE EXECUTED status={res['status']} register={res['register_id']} seal={res['freeze_seal_sha256'][:16]}")
            for r in res["reissued"]:
                print(
                    f"  REISSUED  {r['output_id']:<26} v1->v2 val={fmt(r['value'], 2):>12} "
                    f"delta={fmt(r['delta_vs_v1'], 2, True):>10} sha256={r['sha256'][:16]}"
                )
            for u in res["untouched"]:
                print(
                    f"  UNTOUCHED {u['output_id']:<26} v1     val={fmt(u['value'], 2):>12} "
                    f"delta={fmt(u['delta_vs_v1'], 2, True):>10} sha256={u['sha256'][:16]}"
                )

        if a.rollback:
            if frozen_archive is None:
                frozen_archive = eng.freeze_v1()
            rb = eng.simulate_rollback(frozen_archive)
            print(
                f"ROLLBACK VERIFICATION seal_intact={rb['freeze_seal_intact']} "
                f"archive_hashes_intact={rb['archive_hashes_intact']} "
                f"recipients_intact={rb['recipients_intact']} "
                f"active_matches_v1={rb['active_matches_frozen_v1']}"
            )
            for oid, h in sorted(rb["restored_hashes"].items()):
                print(f"  {oid:<26} sha256={h[:16]} recipients={','.join(rb['recipient_lists'][oid])}")

        return 0
    except IncidentReconError as exc:
        print(f"error: {exc}")
        return 2
    except (KeyError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
