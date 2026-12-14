"""Chapter 28: reviewer's challenge — fixed-order vs Shapley attribution, invariance,
incompatible hybrid states, typed dissent register, perfect bridge thought experiment,
and expert case conference defence
(The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

All attribution, Möbius interaction dividends, permutation bounds, hybrid residual isolation,
and common-mapping revaluations use exact Fraction arithmetic. Cryptographic hashes use
canonical SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from dataclasses import dataclass, field, replace
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "ch28"

ORDER_INVARIANT = "ORDER_INVARIANT"
ORDER_DEPENDENT = "ORDER_DEPENDENT"


class MethodChallengeError(ValueError):
    """Raised on invalid method-challenge inputs or infeasible evaluations."""


class InfeasibleHybridStateError(MethodChallengeError):
    """Raised when an attribution attempts to price an incompatible hybrid state."""


class DissentOverwriteError(MethodChallengeError):
    """Raised when an operation attempts to silently overwrite or erase recorded dissent."""


def fr(x) -> F:
    if isinstance(x, F):
        return x
    return F(str(x).strip())


def fmt(x: F, places: int = 2, signed: bool = False) -> str:
    """Half-up decimal display of an exact Fraction (display only)."""
    scaled = x * (10 ** places)
    n, d = scaled.numerator, scaled.denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    whole = abs(r) // (10 ** places)
    frac = abs(r) % (10 ** places)
    s = f"{whole:,}" + (f".{frac:0{places}d}" if places else "")
    if r < 0:
        return "-" + s
    if signed and r > 0:
        return "+" + s
    return s


def canonical_json_hash(payload) -> str:
    """Deterministic SHA-256 of canonically serialised data."""
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canon).hexdigest()


# ------------------------------------------------------------------ typed DissentRegister
@dataclass(frozen=True)
class ResolutionRecord:
    resolved_at: str
    resolved_by: str
    evidence_cited: str
    new_status: str


@dataclass(frozen=True)
class DissentEntry:
    entry_id: str
    raised_by: str
    role: str
    recorded_at: str
    subject: str
    house_position: str
    dissenting_interpretation: str
    quantitative_difference: str
    falsifiable_evidence_required: str
    status: str = "OPEN"
    resolutions: tuple[ResolutionRecord, ...] = field(default_factory=tuple)


class DissentRegister:
    """Append-only governance register preserving independent reviewer dissent.

    Prohibits silent overwriting, deletion, or mutation of any recorded dissenting interpretation.
    Reconsideration requires explicit falsifiable evidence and preserves the original dissent text
    verbatim alongside a linked ResolutionRecord.
    """

    def __init__(self, register_id: str = "DISSENT-REG", entries: list[DissentEntry] | None = None):
        self.register_id = register_id
        self._entries: dict[str, DissentEntry] = {}
        self._order: list[str] = []
        for e in entries or []:
            self.record(e)

    @classmethod
    def load(cls, path: Path | str) -> "DissentRegister":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = []
        for item in raw["entries"]:
            resolutions = tuple(ResolutionRecord(**r) for r in item.get("resolutions", []))
            entries.append(
                DissentEntry(
                    entry_id=item["entry_id"],
                    raised_by=item["raised_by"],
                    role=item["role"],
                    recorded_at=item["recorded_at"],
                    subject=item["subject"],
                    house_position=item["house_position"],
                    dissenting_interpretation=item["dissenting_interpretation"],
                    quantitative_difference=item["quantitative_difference"],
                    falsifiable_evidence_required=item["falsifiable_evidence_required"],
                    status=item.get("status", "OPEN"),
                    resolutions=resolutions,
                )
            )
        return cls(register_id=raw["register_id"], entries=entries)

    def record(self, entry: DissentEntry) -> DissentEntry:
        if not isinstance(entry, DissentEntry):
            raise TypeError("entry must be a DissentEntry")
        if entry.entry_id in self._entries:
            raise DissentOverwriteError(
                f"Cannot overwrite existing dissent entry {entry.entry_id!r}; "
                "dissent is immutable and may only be reconsidered with falsifiable evidence."
            )
        if not entry.dissenting_interpretation.strip():
            raise MethodChallengeError("dissenting_interpretation must be non-empty")
        if not entry.falsifiable_evidence_required.strip():
            raise MethodChallengeError("falsifiable_evidence_required must be non-empty")
        self._entries[entry.entry_id] = entry
        self._order.append(entry.entry_id)
        return entry

    def overwrite(self, entry_id: str, new_interpretation: str) -> None:
        """Explicitly forbidden operation: always raises DissentOverwriteError."""
        raise DissentOverwriteError(
            f"Silent overwrite of dissent entry {entry_id!r} is prohibited by governance policy."
        )

    def delete(self, entry_id: str) -> None:
        """Explicitly forbidden operation: always raises DissentOverwriteError."""
        raise DissentOverwriteError(
            f"Deletion of dissent entry {entry_id!r} is prohibited; dissent must remain in the audit trail."
        )

    def reconsider(
        self,
        entry_id: str,
        evidence_cited: str,
        resolved_by: str,
        resolved_at: str,
        new_status: str = "RECONSIDERED_WITH_EVIDENCE",
    ) -> DissentEntry:
        if entry_id not in self._entries:
            raise MethodChallengeError(f"Unknown dissent entry {entry_id!r}")
        if not evidence_cited or not evidence_cited.strip():
            raise DissentOverwriteError(
                f"Cannot reconsider {entry_id!r} without explicit falsifiable evidence."
            )
        cur = self._entries[entry_id]
        rec = ResolutionRecord(
            resolved_at=resolved_at,
            resolved_by=resolved_by,
            evidence_cited=evidence_cited.strip(),
            new_status=new_status,
        )
        updated = replace(cur, status=new_status, resolutions=cur.resolutions + (rec,))
        # Original dissenting_interpretation and falsifiable_evidence_required remain unchanged
        assert updated.dissenting_interpretation == cur.dissenting_interpretation
        assert updated.falsifiable_evidence_required == cur.falsifiable_evidence_required
        self._entries[entry_id] = updated
        return updated

    def get(self, entry_id: str) -> DissentEntry:
        if entry_id not in self._entries:
            raise MethodChallengeError(f"Unknown dissent entry {entry_id!r}")
        return self._entries[entry_id]

    @property
    def entries(self) -> list[DissentEntry]:
        return [self._entries[k] for k in self._order]

    def to_dict(self) -> dict:
        return {
            "register_id": self.register_id,
            "count": len(self._order),
            "entries": [
                {
                    "entry_id": e.entry_id,
                    "raised_by": e.raised_by,
                    "role": e.role,
                    "recorded_at": e.recorded_at,
                    "subject": e.subject,
                    "house_position": e.house_position,
                    "dissenting_interpretation": e.dissenting_interpretation,
                    "quantitative_difference": e.quantitative_difference,
                    "falsifiable_evidence_required": e.falsifiable_evidence_required,
                    "status": e.status,
                    "resolutions": [
                        {
                            "resolved_at": r.resolved_at,
                            "resolved_by": r.resolved_by,
                            "evidence_cited": r.evidence_cited,
                            "new_status": r.new_status,
                        }
                        for r in e.resolutions
                    ],
                }
                for e in self.entries
            ],
        }


# ------------------------------------------------------------------ Chapter 28 engine
class MethodChallenge:
    """Complete Chapter 28 analytical suite."""

    def __init__(self, folder: Path | str = DEFAULT_DATA_DIR):
        self.folder = Path(folder)
        self.attr_cfg = json.loads((self.folder / "attribution_case.json").read_text(encoding="utf-8"))
        self.hybrid_cfg = json.loads((self.folder / "hybrid_infeasible.json").read_text(encoding="utf-8"))
        self.dissent_register = DissentRegister.load(self.folder / "dissent_register.json")
        self.perfect_cfg = json.loads((self.folder / "perfect_bridge.json").read_text(encoding="utf-8"))
        self.conf_cfg = json.loads((self.folder / "conference_case.json").read_text(encoding="utf-8"))

        self.factors = tuple(self.attr_cfg["factors"])
        self.fixed_order = tuple(self.attr_cfg["fixed_order"])
        p = self.attr_cfg["params"]
        self._carry_delta = fr(p["carry_delta"])
        self._v0, self._v1 = fr(p["volume_0"]), fr(p["volume_1"])
        self._c0, self._c1 = fr(p["curve_0"]), fr(p["curve_1"])
        self._b0, self._b1 = fr(p["behaviour_0"]), fr(p["behaviour_1"])

    # ------------------------------------------------------------------ 1. Valuation & attribution
    def value_coalition(self, moved: frozenset[str] | set[str] | tuple[str, ...]) -> F:
        s = frozenset(moved)
        carry = self._carry_delta if "carry" in s else F(0)
        vol = self._v1 if "volume" in s else self._v0
        crv = self._c1 if "curve" in s else self._c0
        beh = self._b1 if "behaviour" in s else self._b0
        return carry + vol * crv * beh

    def sequential_attribution(self, order: tuple[str, ...] | list[str]) -> dict[str, F]:
        order = tuple(order)
        if set(order) != set(self.factors) or len(order) != len(self.factors):
            raise MethodChallengeError(f"Order must be a permutation of {self.factors}, got {order}")
        moved: set[str] = set()
        out: dict[str, F] = {}
        cur = self.value_coalition(moved)
        for f in order:
            moved.add(f)
            nxt = self.value_coalition(moved)
            out[f] = nxt - cur
            cur = nxt
        return out

    def mobius_dividends(self) -> dict[tuple[str, ...], F]:
        """Exact Harsanyi / Möbius interaction dividends for every non-empty coalition T."""
        dividends: dict[tuple[str, ...], F] = {}
        n = len(self.factors)
        for k in range(1, n + 1):
            for comb in itertools.combinations(self.factors, k):
                t_set = frozenset(comb)
                val = F(0)
                for r in range(0, k + 1):
                    sign = F(-1) if (k - r) % 2 else F(1)
                    for sub in itertools.combinations(comb, r):
                        val += sign * self.value_coalition(sub)
                dividends[tuple(sorted(t_set))] = val
        return dividends

    def shapley_attribution(self) -> dict[str, F]:
        """Exact Shapley values computed via subset weights and verified against n! order average."""
        n = len(self.factors)
        fact_n = math.factorial(n)
        shap: dict[str, F] = {}
        for f in self.factors:
            others = [x for x in self.factors if x != f]
            acc = F(0)
            for r in range(0, n):
                w = F(math.factorial(r) * math.factorial(n - r - 1), fact_n)
                for sub in itertools.combinations(others, r):
                    s = frozenset(sub)
                    acc += w * (self.value_coalition(s | {f}) - self.value_coalition(s))
            shap[f] = acc
        return shap

    def _rank_drivers(self, effects: dict[str, F]) -> list[str]:
        return sorted(effects.keys(), key=lambda f: (-abs(effects[f]), f))

    def compare_methods(self) -> dict:
        opening = self.value_coalition(frozenset())
        closing = self.value_coalition(frozenset(self.factors))
        total = closing - opening

        fixed = self.sequential_attribution(self.fixed_order)
        shap = self.shapley_attribution()

        # Cross-check Shapley via brute-force average across all n! permutations
        all_perms = list(itertools.permutations(self.factors))
        perm_runs = [self.sequential_attribution(p) for p in all_perms]
        avg_from_perms = {f: sum((r[f] for r in perm_runs), F(0)) / F(len(all_perms)) for f in self.factors}
        assert avg_from_perms == shap

        # Cross-check Shapley via Möbius dividends: phi_i = sum_{i in T} Delta(T) / |T|
        divs = self.mobius_dividends()
        from_div = {
            f: sum((v / F(len(t)) for t, v in divs.items() if f in t), F(0))
            for f in self.factors
        }
        assert from_div == shap

        fixed_rank = self._rank_drivers(fixed)
        shapley_rank = self._rank_drivers(shap)
        diffs = {f: shap[f] - fixed[f] for f in self.factors}

        return {
            "case_id": self.attr_cfg["case_id"],
            "opening": opening,
            "closing": closing,
            "total": total,
            "fixed_order": list(self.fixed_order),
            "fixed_effects": fixed,
            "shapley_effects": shap,
            "differences_shapley_minus_fixed": diffs,
            "fixed_sum": sum(fixed.values(), F(0)),
            "shapley_sum": sum(shap.values(), F(0)),
            "endpoints_tie": (sum(fixed.values(), F(0)) == total and sum(shap.values(), F(0)) == total),
            "fixed_ranking": fixed_rank,
            "shapley_ranking": shapley_rank,
            "top_driver_fixed": fixed_rank[0],
            "top_driver_shapley": shapley_rank[0],
            "top_driver_flipped": fixed_rank[0] != shapley_rank[0],
            "ranking_flipped": fixed_rank != shapley_rank,
            "permutations_count": len(all_perms),
        }

    # ------------------------------------------------------------------ 2. Invariance classification
    def classify_invariance(self) -> dict:
        divs = self.mobius_dividends()
        all_perms = list(itertools.permutations(self.factors))
        perm_runs = [self.sequential_attribution(p) for p in all_perms]
        fixed = self.sequential_attribution(self.fixed_order)
        shap = self.shapley_attribution()

        drivers = {}
        for f in self.factors:
            vals = [r[f] for r in perm_runs]
            lo, hi = min(vals), max(vals)
            spread = hi - lo
            nonzero_inter = {
                "+".join(t): v for t, v in divs.items() if len(t) >= 2 and f in t and v != 0
            }
            classification = ORDER_INVARIANT if not nonzero_inter else ORDER_DEPENDENT
            assert (classification == ORDER_INVARIANT) == (spread == 0)
            drivers[f] = {
                "classification": classification,
                "standalone": divs[(f,)],
                "fixed": fixed[f],
                "shapley": shap[f],
                "min": lo,
                "max": hi,
                "spread": spread,
                "nonzero_interaction_dividends": nonzero_inter,
            }

        return {
            "order_invariant_drivers": [f for f in self.factors if drivers[f]["classification"] == ORDER_INVARIANT],
            "order_dependent_drivers": [f for f in self.factors if drivers[f]["classification"] == ORDER_DEPENDENT],
            "all_nonzero_dividends": {"+".join(t): v for t, v in divs.items() if v != 0},
            "drivers": drivers,
        }

    # ------------------------------------------------------------------ 3. Incompatible hybrid state
    def evaluate_hybrid_state(self, moved: frozenset[str] | set[str] | tuple[str, ...]) -> F:
        s = frozenset(moved)
        for dep, req in self.hybrid_cfg["requires"].items():
            if dep in s and req not in s:
                raise InfeasibleHybridStateError(
                    f"Infeasible hybrid state {sorted(s)}: '{dep}' requires '{req}' "
                    f"({self.hybrid_cfg['infeasible_reason']})"
                )
        key = ",".join(sorted(s))
        if key not in self.hybrid_cfg["feasible_values"]:
            raise InfeasibleHybridStateError(f"Coalition {sorted(s)} has no feasible valuation")
        return fr(self.hybrid_cfg["feasible_values"][key])

    def analyze_hybrid_infeasible(self) -> dict:
        factors = tuple(self.hybrid_cfg["factors"])
        opening = self.evaluate_hybrid_state(frozenset())
        closing = self.evaluate_hybrid_state(frozenset(factors))
        total = closing - opening

        infeasible_states: list[list[str]] = []
        feasible_states: dict[str, F] = {}
        for r in range(0, len(factors) + 1):
            for comb in itertools.combinations(factors, r):
                s = frozenset(comb)
                try:
                    feasible_states[",".join(sorted(s))] = self.evaluate_hybrid_state(s)
                except InfeasibleHybridStateError:
                    infeasible_states.append(sorted(s))

        admissible_runs: list[dict] = []
        inadmissible_orders: list[list[str]] = []
        for order in itertools.permutations(factors):
            moved: set[str] = set()
            moves: dict[str, F] = {}
            ok = True
            cur = opening
            for f in order:
                moved.add(f)
                try:
                    nxt = self.evaluate_hybrid_state(moved)
                except InfeasibleHybridStateError:
                    ok = False
                    break
                moves[f] = nxt - cur
                cur = nxt
            if ok:
                assert sum(moves.values(), F(0)) == total
                admissible_runs.append({"order": list(order), "moves": moves})
            else:
                inadmissible_orders.append(list(order))

        n_adm = len(admissible_runs)
        admissible_avg = {
            f: sum((r["moves"][f] for r in admissible_runs), F(0)) / F(n_adm)
            for f in factors
        }
        assert sum(admissible_avg.values(), F(0)) == total

        # Atomic-block Shapley on feasible coalitions only: blocks = ["position", "model+curve"]
        v_empty = self.evaluate_hybrid_state(frozenset())
        v_pos = self.evaluate_hybrid_state({"position"})
        v_mc = self.evaluate_hybrid_state({"model", "curve"})
        v_all = self.evaluate_hybrid_state({"position", "model", "curve"})
        block_shapley = {
            "position": ((v_pos - v_empty) + (v_all - v_mc)) / F(2),
            "model+curve": ((v_mc - v_empty) + (v_all - v_pos)) / F(2),
        }
        assert block_shapley["position"] + block_shapley["model+curve"] == total

        # Isolate what is identifiable vs unidentified inside the atomic model+curve block
        v_mod = self.evaluate_hybrid_state({"model"})
        v_pos_mod = self.evaluate_hybrid_state({"position", "model"})
        identifiable_model_avg = ((v_mod - v_empty) + (v_pos_mod - v_pos)) / F(2)
        unidentified_within_block_residual = block_shapley["model+curve"] - identifiable_model_avg
        position_admissible_bias = admissible_avg["position"] - block_shapley["position"]

        return {
            "case_id": self.hybrid_cfg["case_id"],
            "opening": opening,
            "closing": closing,
            "total": total,
            "full_shapley_feasible": len(infeasible_states) == 0,
            "infeasible_states": infeasible_states,
            "admissible_order_count": n_adm,
            "inadmissible_order_count": len(inadmissible_orders),
            "admissible_orders": [r["order"] for r in admissible_runs],
            "inadmissible_orders": inadmissible_orders,
            "admissible_runs": admissible_runs,
            "admissible_only_average": admissible_avg,
            "atomic_block_shapley": block_shapley,
            "position_admissible_bias": position_admissible_bias,
            "identifiable_model_component": identifiable_model_avg,
            "unidentified_residual": unidentified_within_block_residual,
            "unidentified_residual_reason": (
                "Cannot separate standalone curve move from (model, curve) interaction without "
                "evaluating infeasible hybrid states {'curve'} and {'curve', 'position'}."
            ),
        }

    # ------------------------------------------------------------------ 4. Perfect Bridge thought experiment
    def analyze_perfect_bridge(self) -> dict:
        opening = fr(self.perfect_cfg["opening"])
        closing = fr(self.perfect_cfg["closing"])
        total = fr(self.perfect_cfg["total_change"])
        assert closing - opening == total

        evaluated_cases = []
        for c in self.perfect_cfg["cases"]:
            rep = {k: fr(v) for k, v in c["reported_drivers"].items()}
            rep_sum = sum(rep.values(), F(0))
            residual = total - rep_sum
            evaluated_cases.append(
                {
                    "case_id": c["case_id"],
                    "title": c["title"],
                    "reported_drivers": rep,
                    "reported_sum": rep_sum,
                    "reported_residual": residual,
                    "ties_perfectly": residual == 0,
                    "causally_valid": False,
                    "hidden_distortion": fr(c["hidden_distortion"]),
                    "failure_mode": c["failure_mode"],
                }
            )

        return {
            "thought_experiment": self.perfect_cfg["thought_experiment"],
            "principle": self.perfect_cfg["principle"],
            "opening": opening,
            "closing": closing,
            "total_change": total,
            "all_tie_with_zero_residual": all(x["ties_perfectly"] for x in evaluated_cases),
            "any_causally_valid": any(x["causally_valid"] for x in evaluated_cases),
            "zero_residual_necessary": True,
            "zero_residual_sufficient": False,
            "cases": evaluated_cases,
        }

    # ------------------------------------------------------------------ 5. Expert Case Conference Defence
    def _value_conference_eve(self, positions: dict, mapping: dict, shock_bp: F) -> F:
        dr = shock_bp / F(10000)
        assets = positions["FIXED-ASSETS"]
        dep = positions["DEP-SIGHT"]
        deve_assets = -fr(assets["notional"]) * fr(assets["duration_years"]) * dr
        eff_dep_dur = (
            fr(mapping["core_share"]) * fr(mapping["core_duration_years"])
            + (F(1) - fr(mapping["core_share"])) * fr(mapping["noncore_duration_years"])
        )
        # Rising rates lower liability PV -> positive equity impact
        deve_dep = fr(dep["notional"]) * eff_dep_dur * dr
        return deve_assets + deve_dep

    def conference_defence(self) -> dict:
        cfg = self.conf_cfg
        shock_bp = fr(cfg["shock_bp"])

        mkt_hash_t0 = canonical_json_hash(cfg["market_quotes_t0"])
        mkt_hash_t1 = canonical_json_hash(cfg["market_quotes_t1"])
        pos_hash_t0 = canonical_json_hash(cfg["positions_t0"])
        pos_hash_t1 = canonical_json_hash(cfg["positions_t1"])

        map_v1 = cfg["mappings"][cfg["snapshot_t0"]["mapping_id"]]
        map_v2 = cfg["mappings"][cfg["snapshot_t1"]["mapping_id"]]
        map_hash_v1 = canonical_json_hash(map_v1)
        map_hash_v2 = canonical_json_hash(map_v2)

        # Headline reported (mixed mapping: T0 on MAP-V1, T1 on MAP-V2)
        reported_t0 = self._value_conference_eve(cfg["positions_t0"], map_v1, shock_bp)
        reported_t1 = self._value_conference_eve(cfg["positions_t1"], map_v2, shock_bp)
        reported_move = reported_t1 - reported_t0

        # Common-mapping revaluations
        t0_under_v1 = self._value_conference_eve(cfg["positions_t0"], map_v1, shock_bp)
        t1_under_v1 = self._value_conference_eve(cfg["positions_t1"], map_v1, shock_bp)
        economic_move_under_v1 = t1_under_v1 - t0_under_v1

        t0_under_v2 = self._value_conference_eve(cfg["positions_t0"], map_v2, shock_bp)
        t1_under_v2 = self._value_conference_eve(cfg["positions_t1"], map_v2, shock_bp)
        economic_move_under_v2 = t1_under_v2 - t0_under_v2

        mapping_shift_effect = reported_t1 - t1_under_v1
        assert economic_move_under_v1 + mapping_shift_effect == reported_move

        market_identical = mkt_hash_t0 == mkt_hash_t1
        positions_identical = pos_hash_t0 == pos_hash_t1
        mapping_changed = map_hash_v1 != map_hash_v2
        economic_risk_increased = not (
            market_identical and positions_identical and economic_move_under_v1 == 0 and economic_move_under_v2 == 0
        )

        return {
            "case_id": cfg["case_id"],
            "claim_under_review": cfg["claim_under_review"],
            "verdict": "REJECT_ECONOMIC_RISK_CLAIM" if not economic_risk_increased else "ECONOMIC_CHANGE_PRESENT",
            "economic_risk_increased": economic_risk_increased,
            "market_hash_t0": mkt_hash_t0,
            "market_hash_t1": mkt_hash_t1,
            "market_hash_identical": market_identical,
            "position_hash_t0": pos_hash_t0,
            "position_hash_t1": pos_hash_t1,
            "position_hash_identical": positions_identical,
            "mapping_hash_v1": map_hash_v1,
            "mapping_hash_v2": map_hash_v2,
            "mapping_changed": mapping_changed,
            "reported_t0": reported_t0,
            "reported_t1": reported_t1,
            "reported_move": reported_move,
            "common_mapping_v1": {
                "t0": t0_under_v1,
                "t1": t1_under_v1,
                "economic_move": economic_move_under_v1,
            },
            "common_mapping_v2": {
                "t0": t0_under_v2,
                "t1": t1_under_v2,
                "economic_move": economic_move_under_v2,
            },
            "mapping_shift_effect": mapping_shift_effect,
            "minimum_independent_control": cfg["minimum_independent_control"],
        }


def _json_default(obj):
    if isinstance(obj, F):
        return str(obj.numerator) if obj.denominator == 1 else f"{obj.numerator}/{obj.denominator}"
    raise TypeError(f"Not JSON serialisable: {type(obj)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="irr_walk method-challenge",
        description="Chapter 28: reviewer's challenge, invariance, hybrid states, dissent, perfect bridge & conference defence",
    )
    ap.add_argument("folder", nargs="?", default=str(DEFAULT_DATA_DIR), help="path to Chapter 28 data folder")
    ap.add_argument("--compare", action="store_true", help="compare fixed-order bridge vs symmetric Shapley")
    ap.add_argument("--invariance", action="store_true", help="classify ORDER_INVARIANT vs ORDER_DEPENDENT drivers")
    ap.add_argument("--hybrid", action="store_true", help="analyze incompatible hybrid state and unidentified residual")
    ap.add_argument("--dissent", action="store_true", help="inspect typed DissentRegister entries")
    ap.add_argument("--perfect-bridge", action="store_true", help="Thought Experiment: The Perfect Bridge (full)")
    ap.add_argument("--conference", action="store_true", help="Expert Case Conference Defence (same market hash, altered mapping)")
    ap.add_argument("--json", action="store_true", help="emit JSON output")
    args = ap.parse_args(argv)

    mc = MethodChallenge(args.folder)
    any_flag = any(
        (args.compare, args.invariance, args.hybrid, args.dissent, args.perfect_bridge, args.conference)
    )
    if not any_flag:
        args.compare = True

    out = {}
    if args.compare:
        c = mc.compare_methods()
        out["compare"] = c
        if not args.json:
            print(
                f"Fixed-order {c['fixed_order']} vs Symmetric Shapley: "
                f"opening {fmt(c['opening'])} -> closing {fmt(c['closing'])} (total {fmt(c['total'], 2, True)}, tie={c['endpoints_tie']})"
            )
            for f in mc.factors:
                print(
                    f"  {f:<12} fixed={fmt(c['fixed_effects'][f], 4, True):>10}  "
                    f"shapley={fmt(c['shapley_effects'][f], 4, True):>10}  "
                    f"diff={fmt(c['differences_shapley_minus_fixed'][f], 4, True):>10}"
                )
            print(f"  Ranking fixed:   {c['fixed_ranking']}  (#1: {c['top_driver_fixed']})")
            print(f"  Ranking Shapley: {c['shapley_ranking']}  (#1: {c['top_driver_shapley']})")
            print(f"  Top driver flipped: {c['top_driver_flipped']}")

    if args.invariance:
        inv = mc.classify_invariance()
        out["invariance"] = inv
        if not args.json:
            print("Driver order-invariance classification across all 24 permutations:")
            for f, d in inv["drivers"].items():
                print(
                    f"  {f:<12} {d['classification']:<16} range=[{fmt(d['min'], 2, True)}, {fmt(d['max'], 2, True)}] "
                    f"spread={fmt(d['spread'], 2)} interactions={len(d['nonzero_interaction_dividends'])}"
                )

    if args.hybrid:
        hyb = mc.analyze_hybrid_infeasible()
        out["hybrid"] = hyb
        if not args.json:
            print(
                f"Incompatible hybrid state ({hyb['case_id']}): total {fmt(hyb['total'], 2, True)}, "
                f"full_shapley_feasible={hyb['full_shapley_feasible']}, "
                f"infeasible_states={hyb['infeasible_states']}"
            )
            print(
                f"  Admissible-only avg ({hyb['admissible_order_count']}/6 orders): "
                + ", ".join(f"{k}={fmt(v, 4, True)}" for k, v in hyb["admissible_only_average"].items())
            )
            print(
                f"  Atomic-block Shapley (feasible only): "
                + ", ".join(f"{k}={fmt(v, 4, True)}" for k, v in hyb["atomic_block_shapley"].items())
            )
            print(
                f"  Admissible-avg bias on position: {hyb['position_admissible_bias']} "
                f"({fmt(hyb['position_admissible_bias'], 4, True)})"
            )
            print(
                f"  Identifiable model component: {fmt(hyb['identifiable_model_component'], 2, True)} | "
                f"Unidentified within-block residual: {fmt(hyb['unidentified_residual'], 2, True)}"
            )

    if args.dissent:
        reg = mc.dissent_register.to_dict()
        out["dissent"] = reg
        if not args.json:
            print(f"DissentRegister ({reg['register_id']}, {reg['count']} entries, silent overwrite prohibited):")
            for e in reg["entries"]:
                print(f"  [{e['entry_id']}] ({e['status']}) {e['subject']}")
                print(f"    House:   {e['house_position']}")
                print(f"    Dissent: {e['dissenting_interpretation']}")
                print(f"    Falsifiable evidence required: {e['falsifiable_evidence_required']}")

    if args.perfect_bridge:
        pb = mc.analyze_perfect_bridge()
        out["perfect_bridge"] = pb
        if not args.json:
            print(f"Thought Experiment: The Perfect Bridge — {pb['principle']}")
            for c in pb["cases"]:
                print(
                    f"  {c['case_id']}: residual={fmt(c['reported_residual'], 2)} (ties={c['ties_perfectly']}), "
                    f"causally_valid={c['causally_valid']}, hidden_distortion={fmt(c['hidden_distortion'], 4)}"
                )
                print(f"    {c['failure_mode']}")

    if args.conference:
        cf = mc.conference_defence()
        out["conference"] = cf
        if not args.json:
            print(f"Expert Case Conference Defence ({cf['case_id']}): verdict={cf['verdict']}")
            print(
                f"  Market SHA-256 identical: {cf['market_hash_identical']} ({cf['market_hash_t0'][:16]}) | "
                f"Position SHA-256 identical: {cf['position_hash_identical']} ({cf['position_hash_t0'][:16]}) | "
                f"Mapping changed: {cf['mapping_changed']}"
            )
            print(
                f"  Reported move (MAP-V1 -> MAP-V2): {fmt(cf['reported_t0'])} -> {fmt(cf['reported_t1'])} "
                f"({fmt(cf['reported_move'], 2, True)})"
            )
            print(
                f"  Common mapping MAP-V1: {fmt(cf['common_mapping_v1']['t0'])} -> {fmt(cf['common_mapping_v1']['t1'])} "
                f"(economic move = {fmt(cf['common_mapping_v1']['economic_move'], 2, True)})"
            )
            print(
                f"  Common mapping MAP-V2: {fmt(cf['common_mapping_v2']['t0'])} -> {fmt(cf['common_mapping_v2']['t1'])} "
                f"(economic move = {fmt(cf['common_mapping_v2']['economic_move'], 2, True)})"
            )
            print(f"  Mapping shift effect: {fmt(cf['mapping_shift_effect'], 2, True)} (100% of reported move)")
            print(f"  Minimum independent control: {cf['minimum_independent_control']['control_id']} — {cf['minimum_independent_control']['name']}")

    if args.json:
        print(json.dumps(out, indent=2, default=_json_default))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
