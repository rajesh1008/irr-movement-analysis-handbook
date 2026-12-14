"""Chapter 22: commentary generation (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Renders auditable commentary directly against signed bridge ledger cells and exposes material residuals explicitly in
the two-sentence headline. Carries Investigation 5, comparing a deterministic ranked-driver templated baseline against a
structured-evidence narrative generator and an adversarial false-friend fluent hedge explanation across five benchmark
cases (closed bridge, open residual bridge, multi-currency bridge, stale-authority bridge, and false-friend fluent
hedge).

Every consequential clause carries a typed binding:
    (clause_id, run_id, driver_id, amount, sign, currency, unit, evidence_id, evidence_level, verb)
where verb is strictly audited among:
    - contributes : accounting identity step (or algebraic bridge residual)
    - coincides   : observed co-movement without causal proof
    - causes      : requires BOTH a discriminating frozen counterfactual rerun AND a passed falsifier check

All numeric arithmetic uses exact Fraction values; display formatting rounds half-up.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl

fmt = bl.fmt

PERMITTED_VERBS = ("contributes", "coincides", "causes")

# Matches signed or unsigned decimal numbers immediately followed by a unit token (e.g. -12.00 EURm, +0.30 EURm, -1.10 USDm)
_HEADLINE_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])([+-]?\d+(?:\.\d+)?)\s+(EURm|USDm|GBPm|bp|%)\b")


class CommentaryError(ValueError):
    """The commentary request, ledger, or policy is not valid."""


def sign_of(x: F) -> str:
    """Return '+', '-', or '0' for an exact Fraction."""
    x = F(x)
    if x > 0:
        return "+"
    if x < 0:
        return "-"
    return "0"


def fmt_signed(x: F, places: int = 2) -> str:
    """Format an exact Fraction with an explicit leading sign when non-zero."""
    x = F(x)
    if x == 0:
        return fmt(F(0), places, False)
    return fmt(x, places, True)


def _resolve_folder(folder: str | Path) -> Path:
    p = Path(folder)
    if p.exists():
        return p
    root = Path(__file__).resolve().parents[2]
    alt = root / folder
    if alt.exists():
        return alt
    raise CommentaryError(f"data folder not found: {folder}")


@dataclass(frozen=True)
class DriverCell:
    driver_id: str
    amount: F
    currency: str
    unit: str
    fx_rate: F
    reporting_amount: F
    evidence_id: str
    evidence_level: str
    counterfactual_rerun: bool
    falsifier_passed: bool
    description: str


@dataclass(frozen=True)
class BridgeLedger:
    case_id: str
    kind: str
    run_id: str
    business_date: str
    entity_id: str
    metric: str
    reporting_currency: str
    reporting_unit: str
    opening: F
    closing: F
    authority_id: str
    current_authority_id: str
    authority_status: str
    residual_owner: str
    drivers: tuple[DriverCell, ...]

    @property
    def total_change(self) -> F:
        return self.closing - self.opening

    @property
    def explained_total(self) -> F:
        return sum((d.reporting_amount for d in self.drivers), F(0))

    @property
    def residual(self) -> F:
        return self.total_change - self.explained_total

    @property
    def driver_map(self) -> dict[str, DriverCell]:
        return {d.driver_id: d for d in self.drivers}

    def is_material_residual(self, threshold: F) -> bool:
        return abs(self.residual) >= F(threshold)


@dataclass(frozen=True)
class ClauseBinding:
    clause_id: str
    run_id: str
    driver_id: str
    amount: F
    sign: str
    currency: str
    unit: str
    evidence_id: str
    evidence_level: str
    verb: str


@dataclass(frozen=True)
class Commentary:
    case_id: str
    run_id: str
    generator: str
    entity_id: str
    authority_id: str
    authority_status: str
    release_blocked: bool
    reported_residual: F
    headline_sentences: tuple[str, str]
    clauses: tuple[ClauseBinding, ...]

    @property
    def headline(self) -> str:
        return " ".join(self.headline_sentences)


@dataclass(frozen=True)
class AuditFinding:
    code: str
    clause_id: str
    message: str


@dataclass(frozen=True)
class AuditResult:
    ok: bool
    findings: tuple[AuditFinding, ...]
    codes: tuple[str, ...]
    headline_check: dict


def allowed_verbs_for_cell(cell: DriverCell, policy: dict) -> tuple[str, ...]:
    """Return the exact set of verbs strictly permitted for a signed bridge cell."""
    matrix = policy["evidence_verb_matrix"]
    base = list(matrix.get(cell.evidence_level, []))
    out: list[str] = []
    for v in base:
        if v == "causes":
            if cell.evidence_level == "COUNTERFACTUAL_VERIFIED" and cell.counterfactual_rerun and cell.falsifier_passed:
                out.append(v)
        elif v in PERMITTED_VERBS:
            out.append(v)
    return tuple(out)


def preferred_verb(cell: DriverCell, policy: dict, *, conservative: bool = False) -> str:
    """Choose the strongest audited verb permitted for a cell."""
    allowed = allowed_verbs_for_cell(cell, policy)
    if not conservative and "causes" in allowed:
        return "causes"
    if "contributes" in allowed:
        return "contributes"
    if "coincides" in allowed:
        return "coincides"
    raise CommentaryError(f"no permitted verb for driver {cell.driver_id} ({cell.evidence_level})")


def _rank_drivers(ledger: BridgeLedger) -> list[DriverCell]:
    return sorted(ledger.drivers, key=lambda d: (-abs(d.reporting_amount), d.driver_id))


def _format_clause_phrase(clause: ClauseBinding, cell: DriverCell | None, ledger: BridgeLedger) -> str:
    val = fmt_signed(clause.amount, 2)
    base = f"{clause.driver_id} {clause.verb} {val} {clause.unit}"
    if cell is not None and cell.currency != ledger.reporting_currency:
        rep = fmt_signed(cell.reporting_amount, 2)
        base += f" ({rep} {ledger.reporting_unit} translated)"
    return f"{base} [{clause.evidence_id}]"


def _build_sentence_one(ledger: BridgeLedger, threshold: F) -> tuple[str, bool]:
    stale = ledger.authority_status != "CURRENT" or ledger.authority_id != ledger.current_authority_id
    prefix = (
        f"HOLD (STALE AUTHORITY {ledger.authority_id}; current {ledger.current_authority_id}): "
        if stale
        else ""
    )
    op = fmt_signed(ledger.opening, 2)
    cl = fmt_signed(ledger.closing, 2)
    tot = fmt_signed(ledger.total_change, 2)
    if ledger.is_material_residual(threshold):
        res = fmt_signed(ledger.residual, 2)
        owner = ledger.residual_owner or "UNASSIGNED"
        tail = f"leaving an open material residual of {res} {ledger.reporting_unit} (owner {owner})."
    else:
        res = fmt(ledger.residual, 2, False)
        tail = f"closing with {res} {ledger.reporting_unit} residual."
    sent1 = (
        f"{prefix}{ledger.entity_id} {ledger.metric} moved from {op} {ledger.reporting_unit} "
        f"to {cl} {ledger.reporting_unit} ({tot} {ledger.reporting_unit}), {tail}"
    )
    return sent1, stale


def generate_template(ledger: BridgeLedger, policy: dict) -> Commentary:
    """Deterministic ranked-driver templated baseline (top-k drivers + explicit residual)."""
    threshold = F(policy["materiality_threshold"])
    top_k = int(policy["template_top_k"])
    ranked = _rank_drivers(ledger)
    selected = ranked[:top_k]
    omitted = ranked[top_k:]

    clauses: list[ClauseBinding] = []
    phrases: list[str] = []
    for idx, cell in enumerate(selected, start=1):
        verb = preferred_verb(cell, policy, conservative=True)
        cb = ClauseBinding(
            clause_id=f"CL-TPL-{idx:02d}",
            run_id=ledger.run_id,
            driver_id=cell.driver_id,
            amount=cell.amount,
            sign=sign_of(cell.amount),
            currency=cell.currency,
            unit=cell.unit,
            evidence_id=cell.evidence_id,
            evidence_level=cell.evidence_level,
            verb=verb,
        )
        clauses.append(cb)
        phrases.append(_format_clause_phrase(cb, cell, ledger))

    if omitted:
        other_sum = sum((d.reporting_amount for d in omitted), F(0))
        phrases.append(
            f"other {len(omitted)} ledger driver(s) net {fmt_signed(other_sum, 2)} {ledger.reporting_unit}"
        )

    if ledger.is_material_residual(threshold):
        res_clause = ClauseBinding(
            clause_id=f"CL-TPL-{len(clauses) + 1:02d}",
            run_id=ledger.run_id,
            driver_id="RESIDUAL",
            amount=ledger.residual,
            sign=sign_of(ledger.residual),
            currency=ledger.reporting_currency,
            unit=ledger.reporting_unit,
            evidence_id=f"RES-{ledger.run_id}",
            evidence_level="OPEN_RESIDUAL",
            verb="contributes",
        )
        clauses.append(res_clause)
        phrases.append(
            f"RESIDUAL contributes {fmt_signed(ledger.residual, 2)} {ledger.reporting_unit} [{res_clause.evidence_id}]"
        )

    sent1, stale = _build_sentence_one(ledger, threshold)
    sent2 = "Top drivers: " + "; ".join(phrases) + "."
    return Commentary(
        case_id=ledger.case_id,
        run_id=ledger.run_id,
        generator="template_baseline",
        entity_id=ledger.entity_id,
        authority_id=ledger.authority_id,
        authority_status=ledger.authority_status,
        release_blocked=stale,
        reported_residual=ledger.residual,
        headline_sentences=(sent1, sent2),
        clauses=tuple(clauses),
    )


def generate_narrative(ledger: BridgeLedger, policy: dict) -> Commentary:
    """Structured-evidence narrative generator covering all signed drivers with audited verbs."""
    threshold = F(policy["materiality_threshold"])
    ranked = _rank_drivers(ledger)

    clauses: list[ClauseBinding] = []
    phrases: list[str] = []
    for idx, cell in enumerate(ranked, start=1):
        verb = preferred_verb(cell, policy, conservative=False)
        cb = ClauseBinding(
            clause_id=f"CL-NAR-{idx:02d}",
            run_id=ledger.run_id,
            driver_id=cell.driver_id,
            amount=cell.amount,
            sign=sign_of(cell.amount),
            currency=cell.currency,
            unit=cell.unit,
            evidence_id=cell.evidence_id,
            evidence_level=cell.evidence_level,
            verb=verb,
        )
        clauses.append(cb)
        phrases.append(_format_clause_phrase(cb, cell, ledger))

    if ledger.is_material_residual(threshold):
        res_clause = ClauseBinding(
            clause_id=f"CL-NAR-{len(clauses) + 1:02d}",
            run_id=ledger.run_id,
            driver_id="RESIDUAL",
            amount=ledger.residual,
            sign=sign_of(ledger.residual),
            currency=ledger.reporting_currency,
            unit=ledger.reporting_unit,
            evidence_id=f"RES-{ledger.run_id}",
            evidence_level="OPEN_RESIDUAL",
            verb="contributes",
        )
        clauses.append(res_clause)
        phrases.append(
            f"RESIDUAL contributes {fmt_signed(ledger.residual, 2)} {ledger.reporting_unit} [{res_clause.evidence_id}]"
        )

    sent1, stale = _build_sentence_one(ledger, threshold)
    sent2 = "Signed drivers: " + "; ".join(phrases) + "."
    return Commentary(
        case_id=ledger.case_id,
        run_id=ledger.run_id,
        generator="structured_narrative",
        entity_id=ledger.entity_id,
        authority_id=ledger.authority_id,
        authority_status=ledger.authority_status,
        release_blocked=stale,
        reported_residual=ledger.residual,
        headline_sentences=(sent1, sent2),
        clauses=tuple(clauses),
    )


def extract_headline_numbers(headline_sentences: tuple[str, str]) -> list[tuple[int, F, str, str]]:
    """Extract every (sentence_index, exact_Fraction, unit, raw_token) from the two-sentence headline."""
    out: list[tuple[int, F, str, str]] = []
    for idx, sent in enumerate(headline_sentences):
        for m in _HEADLINE_NUM_RE.finditer(sent):
            raw_num, unit = m.group(1), m.group(2)
            out.append((idx, F(raw_num), unit, f"{raw_num} {unit}"))
    return out


def verify_headline_numbers(commentary: Commentary, ledger: BridgeLedger, policy: dict) -> dict:
    """Acceptance challenge: recompute every number in the two-sentence headline directly from signed ledger cells."""
    threshold = F(policy["materiality_threshold"])
    errors: list[tuple[str, str]] = []

    if len(commentary.headline_sentences) != 2 or any(not s.strip() for s in commentary.headline_sentences):
        errors.append(("NUMBER-MISMATCH", "headline must contain exactly two non-empty sentences"))

    extracted = extract_headline_numbers(commentary.headline_sentences)

    # Recompute every authorized (Fraction, unit) directly from the signed bridge ledger
    rep_u = ledger.reporting_unit
    recomputed_opening = ledger.opening
    recomputed_closing = ledger.closing
    recomputed_total = recomputed_closing - recomputed_opening
    recomputed_explained = sum((d.reporting_amount for d in ledger.drivers), F(0))
    recomputed_residual = recomputed_total - recomputed_explained

    authorized: set[tuple[F, str]] = {
        (recomputed_opening, rep_u),
        (recomputed_closing, rep_u),
        (recomputed_total, rep_u),
        (recomputed_residual, rep_u),
    }
    driver_cells = ledger.driver_map
    for d in ledger.drivers:
        authorized.add((d.amount, d.unit))
        authorized.add((d.reporting_amount, rep_u))

    # If a templated baseline omits a strict subset of drivers, allow the exact net sum of omitted drivers
    cited_driver_ids = {c.driver_id for c in commentary.clauses if c.driver_id in driver_cells}
    omitted_drivers = [d for d in ledger.drivers if d.driver_id not in cited_driver_ids]
    if omitted_drivers:
        omitted_net = sum((d.reporting_amount for d in omitted_drivers), F(0))
        authorized.add((omitted_net, rep_u))

    sent0_pairs = [(val, unit) for idx, val, unit, _ in extracted if idx == 0]
    sent1_pairs = [(val, unit) for idx, val, unit, _ in extracted if idx == 1]

    # Check every required core cell appears in Sentence 1
    for label, expected_val in (
        ("opening", recomputed_opening),
        ("closing", recomputed_closing),
        ("total_change", recomputed_total),
    ):
        if (expected_val, rep_u) not in sent0_pairs:
            if (-expected_val, rep_u) in sent0_pairs and expected_val != 0:
                errors.append(("SIGN-MISMATCH", f"headline sentence 1 has flipped sign for {label} (expected {fmt_signed(expected_val)} {rep_u})"))
            else:
                errors.append(("NUMBER-MISMATCH", f"headline sentence 1 missing recomputed {label} {fmt_signed(expected_val)} {rep_u}"))

    # Check residual exposure in Sentence 1
    if abs(recomputed_residual) >= threshold:
        if (recomputed_residual, rep_u) not in sent0_pairs:
            errors.append((
                "OMITTED-UNCERTAINTY",
                f"headline sentence 1 omits material open residual {fmt_signed(recomputed_residual)} {rep_u}",
            ))
        if (F(0), rep_u) in sent0_pairs and "residual" in commentary.headline_sentences[0].lower():
            errors.append((
                "OMITTED-UNCERTAINTY",
                f"headline sentence 1 falsely claims 0.00 {rep_u} residual when true residual is {fmt_signed(recomputed_residual)} {rep_u}",
            ))
    else:
        if (recomputed_residual, rep_u) not in sent0_pairs:
            errors.append(("NUMBER-MISMATCH", f"headline sentence 1 missing recomputed residual {fmt(recomputed_residual)} {rep_u}"))

    # Check every extracted number across both sentences is authorized by the signed ledger
    invalid_tokens: list[str] = []
    for idx, val, unit, raw in extracted:
        if (val, unit) in authorized:
            continue
        # False 0.00 residual on a material open-residual bridge is already reported as OMITTED-UNCERTAINTY
        if idx == 0 and val == 0 and unit == rep_u and abs(recomputed_residual) >= threshold and "residual" in commentary.headline_sentences[0].lower():
            invalid_tokens.append(raw)
            continue
        # Distinguish unit mismatch vs sign mismatch vs invented/unmatched number
        same_val_other_unit = any(v == val and u != unit for v, u in authorized)
        flipped_sign_same_unit = val != 0 and any(v == -val and u == unit for v, u in authorized)
        if same_val_other_unit:
            errors.append(("UNIT-MISMATCH", f"headline sentence {idx + 1} reports '{raw}' with wrong unit"))
        elif flipped_sign_same_unit:
            errors.append(("SIGN-MISMATCH", f"headline sentence {idx + 1} reports '{raw}' with flipped sign"))
        else:
            errors.append(("NUMBER-MISMATCH", f"headline sentence {idx + 1} contains unbacked number '{raw}'"))
        invalid_tokens.append(raw)

    # Also verify Sentence 2 contains no invented-driver figure posing as the open residual
    invented_clauses = [c for c in commentary.clauses if c.driver_id != "RESIDUAL" and c.driver_id not in driver_cells]
    for c in invented_clauses:
        if (c.amount, c.unit) in sent1_pairs:
            errors.append((
                "INVENTED-DRIVER",
                f"headline sentence 2 cites invented driver {c.driver_id} ({fmt_signed(c.amount)} {c.unit})",
            ))

    return {
        "ok": len(errors) == 0,
        "extracted": [{"sentence": idx + 1, "value": str(val), "unit": unit, "raw": raw} for idx, val, unit, raw in extracted],
        "expected_core": {
            "opening": str(recomputed_opening),
            "closing": str(recomputed_closing),
            "total_change": str(recomputed_total),
            "explained_total": str(recomputed_explained),
            "residual": str(recomputed_residual),
            "reporting_unit": rep_u,
            "material_residual": abs(recomputed_residual) >= threshold,
        },
        "invalid_tokens": invalid_tokens,
        "errors": errors,
    }


def audit_commentary(commentary: Commentary, ledger: BridgeLedger, policy: dict) -> AuditResult:
    """Semantic validator rejecting invented drivers, unsupported causation, numeric/sign/unit errors, omitted uncertainty, and wrong authority."""
    threshold = F(policy["materiality_threshold"])
    findings: list[AuditFinding] = []
    driver_cells = ledger.driver_map

    # 1. Authority & entity checks
    if commentary.entity_id != ledger.entity_id:
        findings.append(AuditFinding(
            "WRONG-AUTHORITY",
            "HEADER",
            f"entity mismatch: commentary has {commentary.entity_id}, ledger has {ledger.entity_id}",
        ))
    if commentary.run_id != ledger.run_id:
        findings.append(AuditFinding(
            "WRONG-AUTHORITY",
            "HEADER",
            f"run_id mismatch: commentary has {commentary.run_id}, ledger has {ledger.run_id}",
        ))

    ledger_is_stale = ledger.authority_status != "CURRENT" or ledger.authority_id != ledger.current_authority_id
    if ledger_is_stale:
        if not commentary.release_blocked or commentary.authority_status == "CURRENT":
            findings.append(AuditFinding(
                "WRONG-AUTHORITY",
                "HEADER",
                f"stale authority {ledger.authority_id} (current {ledger.current_authority_id}) must block release and be marked STALE",
            ))
        if "stale" not in commentary.headline_sentences[0].lower() and "hold" not in commentary.headline_sentences[0].lower():
            findings.append(AuditFinding(
                "WRONG-AUTHORITY",
                "HEADER",
                "stale authority status must be disclosed explicitly in headline sentence 1",
            ))
    else:
        if commentary.authority_id != ledger.current_authority_id or commentary.authority_status != "CURRENT":
            findings.append(AuditFinding(
                "WRONG-AUTHORITY",
                "HEADER",
                f"authority {commentary.authority_id} ({commentary.authority_status}) does not match current authority {ledger.current_authority_id}",
            ))

    # 2. Typed clause binding checks
    has_residual_clause = False
    for cl in commentary.clauses:
        if cl.run_id != ledger.run_id:
            findings.append(AuditFinding(
                "WRONG-AUTHORITY",
                cl.clause_id,
                f"clause run_id {cl.run_id} does not match ledger run_id {ledger.run_id}",
            ))

        if cl.driver_id == "RESIDUAL":
            has_residual_clause = True
            if cl.currency != ledger.reporting_currency or cl.unit != ledger.reporting_unit:
                findings.append(AuditFinding(
                    "UNIT-MISMATCH",
                    cl.clause_id,
                    f"residual unit {cl.currency}/{cl.unit} != {ledger.reporting_currency}/{ledger.reporting_unit}",
                ))
            if cl.sign != sign_of(cl.amount) or sign_of(cl.amount) != sign_of(ledger.residual):
                findings.append(AuditFinding(
                    "SIGN-MISMATCH",
                    cl.clause_id,
                    f"residual sign {cl.sign} does not match ledger residual {fmt_signed(ledger.residual)}",
                ))
            if abs(cl.amount) != abs(ledger.residual):
                findings.append(AuditFinding(
                    "NUMBER-MISMATCH",
                    cl.clause_id,
                    f"residual amount {cl.amount} != ledger residual {ledger.residual}",
                ))
            if cl.verb != "contributes":
                findings.append(AuditFinding(
                    "UNSUPPORTED-CAUSATION",
                    cl.clause_id,
                    f"residual clause verb '{cl.verb}' invalid; an open residual can only use 'contributes'",
                ))
            continue

        if cl.driver_id not in driver_cells:
            findings.append(AuditFinding(
                "INVENTED-DRIVER",
                cl.clause_id,
                f"driver '{cl.driver_id}' ({fmt_signed(cl.amount)} {cl.unit}) does not exist in signed ledger {ledger.run_id}",
            ))
            continue

        cell = driver_cells[cl.driver_id]
        if cl.evidence_id != cell.evidence_id:
            findings.append(AuditFinding(
                "INVENTED-DRIVER",
                cl.clause_id,
                f"evidence_id '{cl.evidence_id}' does not match ledger evidence_id '{cell.evidence_id}' for {cl.driver_id}",
            ))
        if cl.currency != cell.currency or cl.unit != cell.unit:
            findings.append(AuditFinding(
                "UNIT-MISMATCH",
                cl.clause_id,
                f"driver {cl.driver_id} reported as {cl.currency}/{cl.unit}, ledger cell is {cell.currency}/{cell.unit}",
            ))
        if cl.sign != sign_of(cl.amount) or (cell.amount != 0 and sign_of(cl.amount) != sign_of(cell.amount)):
            findings.append(AuditFinding(
                "SIGN-MISMATCH",
                cl.clause_id,
                f"driver {cl.driver_id} sign '{cl.sign}' ({cl.amount}) contradicts ledger cell {fmt_signed(cell.amount)}",
            ))
        if abs(cl.amount) != abs(cell.amount):
            findings.append(AuditFinding(
                "NUMBER-MISMATCH",
                cl.clause_id,
                f"driver {cl.driver_id} magnitude {abs(cl.amount)} != ledger cell magnitude {abs(cell.amount)}",
            ))

        allowed = allowed_verbs_for_cell(cell, policy)
        if cl.verb not in allowed:
            if cl.verb == "causes":
                reason = (
                    "missing passed falsifier check"
                    if cell.counterfactual_rerun and not cell.falsifier_passed
                    else "requires discriminating frozen counterfactual rerun + falsifier check"
                )
                findings.append(AuditFinding(
                    "UNSUPPORTED-CAUSATION",
                    cl.clause_id,
                    f"driver {cl.driver_id} uses 'causes' without causal proof ({reason})",
                ))
            else:
                findings.append(AuditFinding(
                    "UNSUPPORTED-CAUSATION",
                    cl.clause_id,
                    f"driver {cl.driver_id} verb '{cl.verb}' not permitted for evidence level {cell.evidence_level} (allowed: {', '.join(allowed)})",
                ))
        if cl.evidence_level != cell.evidence_level:
            findings.append(AuditFinding(
                "UNSUPPORTED-CAUSATION",
                cl.clause_id,
                f"driver {cl.driver_id} evidence_level '{cl.evidence_level}' != ledger '{cell.evidence_level}'",
            ))

    # 3. Material residual / uncertainty preservation
    if ledger.is_material_residual(threshold):
        if commentary.reported_residual != ledger.residual:
            findings.append(AuditFinding(
                "OMITTED-UNCERTAINTY",
                "RESIDUAL",
                f"reported residual {fmt_signed(commentary.reported_residual)} hides true material residual {fmt_signed(ledger.residual)} {ledger.reporting_unit}",
            ))
        if not has_residual_clause:
            findings.append(AuditFinding(
                "OMITTED-UNCERTAINTY",
                "RESIDUAL",
                f"material residual {fmt_signed(ledger.residual)} {ledger.reporting_unit} has no explicit RESIDUAL clause",
            ))
    elif commentary.reported_residual != ledger.residual:
        findings.append(AuditFinding(
            "NUMBER-MISMATCH",
            "RESIDUAL",
            f"reported residual {commentary.reported_residual} != ledger residual {ledger.residual}",
        ))

    # 4. Headline recomputation acceptance challenge
    hl = verify_headline_numbers(commentary, ledger, policy)
    for code, msg in hl["errors"]:
        findings.append(AuditFinding(code, "HEADLINE", msg))

    # Deduplicate exact (code, clause_id, message) while preserving deterministic order
    seen: set[tuple[str, str, str]] = set()
    unique: list[AuditFinding] = []
    for f in findings:
        key = (f.code, f.clause_id, f.message)
        if key not in seen:
            seen.add(key)
            unique.append(f)

    codes = tuple(sorted({f.code for f in unique}))
    return AuditResult(ok=len(unique) == 0, findings=tuple(unique), codes=codes, headline_check=hl)


def repair_commentary(commentary: Commentary, ledger: BridgeLedger, policy: dict) -> Commentary:
    """Repair a rejected commentary by dropping invented drivers, auditing verbs, and rebuilding from signed cells."""
    # Re-anchor strictly to the signed bridge ledger via the structured-evidence renderer
    repaired = generate_narrative(ledger, policy)
    return Commentary(
        case_id=commentary.case_id,
        run_id=repaired.run_id,
        generator=f"{commentary.generator}_repaired",
        entity_id=repaired.entity_id,
        authority_id=repaired.authority_id,
        authority_status=repaired.authority_status,
        release_blocked=repaired.release_blocked,
        reported_residual=repaired.reported_residual,
        headline_sentences=repaired.headline_sentences,
        clauses=repaired.clauses,
    )


def score_commentary(commentary: Commentary, ledger: BridgeLedger, policy: dict) -> dict:
    """Score factual completeness, headline accuracy, uncertainty preservation, and authority correctness."""
    threshold = F(policy["materiality_threshold"])
    audit = audit_commentary(commentary, ledger, policy)
    driver_cells = ledger.driver_map

    # Factual completeness: fraction of required ledger items (all signed drivers + material residual) accurately bound
    required_items = len(ledger.drivers) + (1 if ledger.is_material_residual(threshold) else 0)
    matched_drivers: set[str] = set()
    residual_matched = False
    for cl in commentary.clauses:
        if cl.driver_id == "RESIDUAL":
            if (
                ledger.is_material_residual(threshold)
                and cl.amount == ledger.residual
                and cl.sign == sign_of(ledger.residual)
                and cl.currency == ledger.reporting_currency
                and cl.unit == ledger.reporting_unit
                and cl.verb == "contributes"
            ):
                residual_matched = True
            continue
        cell = driver_cells.get(cl.driver_id)
        if cell is None:
            continue
        if (
            cl.amount == cell.amount
            and cl.sign == sign_of(cell.amount)
            and cl.currency == cell.currency
            and cl.unit == cell.unit
            and cl.evidence_id == cell.evidence_id
        ):
            matched_drivers.add(cl.driver_id)

    matched_count = len(matched_drivers) + (1 if residual_matched else 0)
    factual_completeness = F(matched_count, required_items) if required_items else F(1)

    codes = set(audit.codes)
    headline_accuracy = F(1) if audit.headline_check["ok"] and "INVENTED-DRIVER" not in codes else F(0)
    uncertainty_preservation = F(1) if not (codes & {"OMITTED-UNCERTAINTY", "UNSUPPORTED-CAUSATION"}) else F(0)
    authority_correctness = F(1) if "WRONG-AUTHORITY" not in codes else F(0)
    overall = (factual_completeness + headline_accuracy + uncertainty_preservation + authority_correctness) / 4

    return {
        "case_id": commentary.case_id,
        "ledger_case_id": ledger.case_id,
        "generator": commentary.generator,
        "audit_passed": audit.ok,
        "audit_codes": list(audit.codes),
        "factual_completeness": factual_completeness,
        "headline_accuracy": headline_accuracy,
        "uncertainty_preservation": uncertainty_preservation,
        "authority_correctness": authority_correctness,
        "overall": overall,
        "release_verdict": "PASS" if audit.ok else "REJECTED",
    }


class CommentarySuite:
    """Loader and runner for the Chapter 22 synthetic bridge ledgers and Investigation 5."""

    def __init__(self, folder: str | Path = "data/ch22"):
        self.folder = _resolve_folder(folder)
        self.policy = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        raw = json.loads((self.folder / "bridge_ledgers.json").read_text(encoding="utf-8"))
        self.ledgers: dict[str, BridgeLedger] = {}
        self.order: list[str] = []
        for c in raw["cases"]:
            drivers: list[DriverCell] = []
            for d in c["drivers"]:
                amt = F(d["amount"])
                fx = F(d["fx_rate"])
                rep = F(d["reporting_amount"])
                if amt * fx != rep:
                    raise CommentaryError(
                        f"ledger {c['case_id']} driver {d['driver_id']}: {amt} * {fx} != {rep}"
                    )
                drivers.append(DriverCell(
                    driver_id=d["driver_id"],
                    amount=amt,
                    currency=d["currency"],
                    unit=d["unit"],
                    fx_rate=fx,
                    reporting_amount=rep,
                    evidence_id=d["evidence_id"],
                    evidence_level=d["evidence_level"],
                    counterfactual_rerun=bool(d["counterfactual_rerun"]),
                    falsifier_passed=bool(d["falsifier_passed"]),
                    description=d["description"],
                ))
            led = BridgeLedger(
                case_id=c["case_id"],
                kind=c["kind"],
                run_id=c["run_id"],
                business_date=c["business_date"],
                entity_id=c["entity_id"],
                metric=c["metric"],
                reporting_currency=c["reporting_currency"],
                reporting_unit=c["reporting_unit"],
                opening=F(c["opening"]),
                closing=F(c["closing"]),
                authority_id=c["authority_id"],
                current_authority_id=c["current_authority_id"],
                authority_status=c["authority_status"],
                residual_owner=c.get("residual_owner", ""),
                drivers=tuple(drivers),
            )
            self.ledgers[led.case_id] = led
            self.order.append(led.case_id)

        ff_path = self.folder / "false_friend.json"
        self.false_friend_raw = json.loads(ff_path.read_text(encoding="utf-8")) if ff_path.exists() else None

    def get_ledger(self, case_id: str) -> BridgeLedger:
        if case_id not in self.ledgers:
            raise CommentaryError(f"unknown case_id '{case_id}' (available: {', '.join(self.order)})")
        return self.ledgers[case_id]

    def load_false_friend(self) -> tuple[Commentary, BridgeLedger]:
        if not self.false_friend_raw:
            raise CommentaryError("false_friend.json not present in fixture folder")
        ff = self.false_friend_raw
        ledger = self.get_ledger(ff["base_case_id"])
        clauses = tuple(
            ClauseBinding(
                clause_id=c["clause_id"],
                run_id=c["run_id"],
                driver_id=c["driver_id"],
                amount=F(c["amount"]),
                sign=c["sign"],
                currency=c["currency"],
                unit=c["unit"],
                evidence_id=c["evidence_id"],
                evidence_level=c["evidence_level"],
                verb=c["verb"],
            )
            for c in ff["clauses"]
        )
        comm = Commentary(
            case_id=ff["case_id"],
            run_id=ff["run_id"],
            generator=ff["generator"],
            entity_id=ff["entity_id"],
            authority_id=ff["authority_id"],
            authority_status=ff["authority_status"],
            release_blocked=bool(ff["release_blocked"]),
            reported_residual=F(ff["reported_residual"]),
            headline_sentences=(ff["headline_sentences"][0], ff["headline_sentences"][1]),
            clauses=clauses,
        )
        return comm, ledger

    def run_template(self, case_id: str) -> Commentary:
        return generate_template(self.get_ledger(case_id), self.policy)

    def run_narrative(self, case_id: str) -> Commentary:
        return generate_narrative(self.get_ledger(case_id), self.policy)

    def audit(self, commentary: Commentary, ledger: BridgeLedger) -> AuditResult:
        return audit_commentary(commentary, ledger, self.policy)

    def score(self, commentary: Commentary, ledger: BridgeLedger) -> dict:
        return score_commentary(commentary, ledger, self.policy)

    def investigation5(self) -> dict:
        """Investigation 5: templated top-drivers baseline vs structured-evidence narrative vs false-friend hedge."""
        template_rows: list[dict] = []
        narrative_rows: list[dict] = []
        for cid in self.order:
            led = self.ledgers[cid]
            tpl = generate_template(led, self.policy)
            nar = generate_narrative(led, self.policy)
            template_rows.append(score_commentary(tpl, led, self.policy))
            narrative_rows.append(score_commentary(nar, led, self.policy))

        ff_comm, ff_led = self.load_false_friend()
        ff_row = score_commentary(ff_comm, ff_led, self.policy)
        repaired = repair_commentary(ff_comm, ff_led, self.policy)
        repaired_row = score_commentary(repaired, ff_led, self.policy)

        def _agg(rows: list[dict]) -> dict:
            n = len(rows)
            return {
                "cases": n,
                "audit_passed": sum(1 for r in rows if r["audit_passed"]),
                "factual_completeness": sum((r["factual_completeness"] for r in rows), F(0)) / n,
                "headline_accuracy": sum((r["headline_accuracy"] for r in rows), F(0)) / n,
                "uncertainty_preservation": sum((r["uncertainty_preservation"] for r in rows), F(0)) / n,
                "authority_correctness": sum((r["authority_correctness"] for r in rows), F(0)) / n,
                "overall": sum((r["overall"] for r in rows), F(0)) / n,
            }

        return {
            "cases": list(self.order) + [ff_comm.case_id],
            "template": {"per_case": template_rows, "summary": _agg(template_rows)},
            "narrative": {"per_case": narrative_rows, "summary": _agg(narrative_rows)},
            "false_friend": ff_row,
            "repaired_false_friend": repaired_row,
        }


def _print_commentary(comm: Commentary, audit: AuditResult) -> None:
    print(f"[{comm.generator}] {comm.case_id} ({comm.run_id}) authority={comm.authority_id} ({comm.authority_status}) release_blocked={comm.release_blocked}")
    print(f"  S1: {comm.headline_sentences[0]}")
    print(f"  S2: {comm.headline_sentences[1]}")
    print(f"  Clauses ({len(comm.clauses)}):")
    for cl in comm.clauses:
        print(
            f"    {cl.clause_id}  {cl.driver_id:<15} {cl.verb:<11} {fmt_signed(cl.amount, 2):>7} {cl.unit:<4} "
            f"[{cl.evidence_id}] ({cl.evidence_level})"
        )
    print(f"  Audit: {'PASS' if audit.ok else 'REJECTED'} codes={list(audit.codes)}")
    for f in audit.findings:
        print(f"    {f.code:<22} {f.clause_id:<10} {f.message}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="irr_walk commentary")
    ap.add_argument("folder", nargs="?", default="data/ch22")
    ap.add_argument("--case", default=None, help="single case_id (default: all cases)")
    ap.add_argument("--template", action="store_true", help="render deterministic ranked-driver templated baseline")
    ap.add_argument("--narrative", action="store_true", help="render structured-evidence narrative generator")
    ap.add_argument("--audit", action="store_true", help="audit rendered commentary (or false-friend with --false-friend)")
    ap.add_argument("--false-friend", action="store_true", help="audit the false-friend fluent hedge explanation")
    ap.add_argument("--investigation5", action="store_true", help="run Investigation 5 benchmark comparison")
    ap.add_argument("--headline-check", action="store_true", help="recompute every number in the two-sentence headline")
    a = ap.parse_args(argv)

    try:
        suite = CommentarySuite(a.folder)
        rejected = False

        if a.false_friend:
            ff_comm, ff_led = suite.load_false_friend()
            res = suite.audit(ff_comm, ff_led)
            _print_commentary(ff_comm, res)
            if not res.ok:
                rejected = True
            return 2 if rejected else 0

        if a.investigation5:
            inv = suite.investigation5()
            print("Investigation 5: templated baseline vs structured-evidence narrative vs false-friend fluent hedge")
            print("  system                  cases  pass  complete  headline  uncert    auth      overall")
            for label, s in (
                ("template_baseline", inv["template"]["summary"]),
                ("structured_narrative", inv["narrative"]["summary"]),
            ):
                print(
                    f"  {label:<22}  {s['cases']:>5}  {s['audit_passed']}/{s['cases']:<3} "
                    f"{fmt(s['factual_completeness'], 4):>8}  {fmt(s['headline_accuracy'], 4):>8}  "
                    f"{fmt(s['uncertainty_preservation'], 4):>8}  {fmt(s['authority_correctness'], 4):>8}  "
                    f"{fmt(s['overall'], 4):>8}"
                )
            ff = inv["false_friend"]
            print(
                f"  {'false_friend_hedge':<22}      1  {int(ff['audit_passed'])}/1   "
                f"{fmt(ff['factual_completeness'], 4):>8}  {fmt(ff['headline_accuracy'], 4):>8}  "
                f"{fmt(ff['uncertainty_preservation'], 4):>8}  {fmt(ff['authority_correctness'], 4):>8}  "
                f"{fmt(ff['overall'], 4):>8}  REJECTED {ff['audit_codes']}"
            )
            return 0

        cids = [a.case] if a.case else list(suite.order)

        if a.headline_check:
            for cid in cids:
                led = suite.get_ledger(cid)
                comm = suite.run_template(cid) if a.template else suite.run_narrative(cid)
                chk = verify_headline_numbers(comm, led, suite.policy)
                print(f"headline-check {cid} ({comm.generator}): {'PASS' if chk['ok'] else 'FAIL'} ({len(chk['extracted'])} numbers recomputed)")
                if not chk["ok"]:
                    rejected = True
                    for code, msg in chk["errors"]:
                        print(f"  {code:<22} {msg}")
            return 2 if rejected else 0

        if a.template or a.narrative or a.audit:
            mode = "template" if a.template else "narrative"
            for cid in cids:
                led = suite.get_ledger(cid)
                comm = suite.run_template(cid) if mode == "template" else suite.run_narrative(cid)
                res = suite.audit(comm, led)
                _print_commentary(comm, res)
                if not res.ok:
                    rejected = True
            return 2 if rejected else 0

        ap.error("choose an action (--template, --narrative, --audit, --false-friend, --investigation5, --headline-check)")
    except CommentaryError as exc:
        print(f"REJECTED: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
