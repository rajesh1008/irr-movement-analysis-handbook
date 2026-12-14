#!/usr/bin/env python3
"""Chapter 22 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch22_commentary.py PROBE
Probes: ledger template narrative headline-recompute verbs false-friend repair omitted-uncertainty wrong-authority
        investigation5 oracle key-answers
Reads data/ch22. Synthetic signed bridge ledgers; carries Investigation 5.
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl
from irr_walk import commentary as cm

ROOT = Path(__file__).resolve().parents[1]
D22 = ROOT / "data" / "ch22"
SUITE = cm.CommentarySuite(D22)
fmt = bl.fmt
sg = cm.fmt_signed


def ledger() -> None:
    print("Chapter 22 signed bridge ledgers (exact Fraction arithmetic)")
    thresh = F(SUITE.policy["materiality_threshold"])
    for cid in SUITE.order:
        led = SUITE.get_ledger(cid)
        mat = "MATERIAL-OPEN" if led.is_material_residual(thresh) else "CLOSED"
        print(
            f"  {cid:<15} ({led.kind:<15}) {led.entity_id:<18} open {sg(led.opening):>7} close {sg(led.closing):>7} "
            f"move {sg(led.total_change):>6} explained {sg(led.explained_total):>6} residual {sg(led.residual):>6} {led.reporting_unit} "
            f"[{mat}] auth={led.authority_status}"
        )
        for d in led.drivers:
            allowed = ",".join(cm.allowed_verbs_for_cell(d, SUITE.policy))
            print(
                f"    {d.driver_id:<15} {sg(d.amount):>7} {d.unit:<4} (rep {sg(d.reporting_amount):>6} {led.reporting_unit}) "
                f"[{d.evidence_id}] {d.evidence_level:<23} cf={d.counterfactual_rerun} fals={d.falsifier_passed} verbs={{{allowed}}}"
            )


def template() -> None:
    print("Deterministic ranked-driver templated baseline (top-2 drivers + explicit residual)")
    for cid in SUITE.order:
        led = SUITE.get_ledger(cid)
        comm = SUITE.run_template(cid)
        aud = SUITE.audit(comm, led)
        sc = SUITE.score(comm, led)
        print(f"  {cid}: audit={'PASS' if aud.ok else 'REJECTED'} completeness={sc['factual_completeness']} headline={sc['headline_accuracy']}")
        print(f"    S1: {comm.headline_sentences[0]}")
        print(f"    S2: {comm.headline_sentences[1]}")


def narrative() -> None:
    print("Structured-evidence narrative generator (all signed drivers with audited verbs)")
    for cid in SUITE.order:
        led = SUITE.get_ledger(cid)
        comm = SUITE.run_narrative(cid)
        aud = SUITE.audit(comm, led)
        sc = SUITE.score(comm, led)
        print(f"  {cid}: audit={'PASS' if aud.ok else 'REJECTED'} completeness={sc['factual_completeness']} headline={sc['headline_accuracy']}")
        print(f"    S1: {comm.headline_sentences[0]}")
        print(f"    S2: {comm.headline_sentences[1]}")


def headline_recompute() -> None:
    print("Acceptance challenge: recompute every number in the two-sentence headline directly from signed bridge cells")
    for cid in SUITE.order:
        led = SUITE.get_ledger(cid)
        for comm in (SUITE.run_template(cid), SUITE.run_narrative(cid)):
            chk = cm.verify_headline_numbers(comm, led, SUITE.policy)
            tokens = ", ".join(x["raw"] for x in chk["extracted"])
            print(f"  {cid:<15} {comm.generator:<20} ok={chk['ok']} ({len(chk['extracted'])} numbers): {tokens}")
    ff_comm, ff_led = SUITE.load_false_friend()
    chk = cm.verify_headline_numbers(ff_comm, ff_led, SUITE.policy)
    print(f"  {ff_comm.case_id:<15} {ff_comm.generator:<20} ok={chk['ok']} errors={[c for c, _ in chk['errors']]}")


def verbs() -> None:
    print("Verb governance: contributes (accounting identity) vs coincides (co-movement) vs causes (frozen counterfactual + falsifier)")
    open_led = SUITE.get_ledger("CASE-OPEN")
    nar = SUITE.run_narrative("CASE-OPEN")
    for cl in nar.clauses:
        print(f"  valid  {cl.driver_id:<15} verb={cl.verb:<11} level={cl.evidence_level}")

    # Test unsupported causation on CURVE-PARALLEL (accounting identity -> causes)
    bad1 = replace(nar, clauses=(replace(nar.clauses[0], verb="causes"),) + nar.clauses[1:])
    r1 = SUITE.audit(bad1, open_led)
    print(f"  reject accounting-identity as 'causes': ok={r1.ok} codes={list(r1.codes)}")

    # Test unsupported causation on MIX-SHIFT (observed co-movement -> contributes or causes)
    mix_idx = next(i for i, c in enumerate(nar.clauses) if c.driver_id == "MIX-SHIFT")
    bad2_clauses = list(nar.clauses)
    bad2_clauses[mix_idx] = replace(bad2_clauses[mix_idx], verb="contributes")
    r2 = SUITE.audit(replace(nar, clauses=tuple(bad2_clauses)), open_led)
    print(f"  reject observed-comovement as 'contributes': ok={r2.ok} codes={list(r2.codes)}")

    # Test counterfactual rerun WITHOUT passed falsifier on CASE-STALE-AUTH (PREPAY-RECAL)
    stale_led = SUITE.get_ledger("CASE-STALE-AUTH")
    stale_nar = SUITE.run_narrative("CASE-STALE-AUTH")
    pre_idx = next(i for i, c in enumerate(stale_nar.clauses) if c.driver_id == "PREPAY-RECAL")
    bad3_clauses = list(stale_nar.clauses)
    bad3_clauses[pre_idx] = replace(bad3_clauses[pre_idx], verb="causes")
    r3 = SUITE.audit(replace(stale_nar, clauses=tuple(bad3_clauses)), stale_led)
    print(f"  reject counterfactual without falsifier as 'causes': ok={r3.ok} codes={list(r3.codes)}")


def false_friend() -> None:
    ff_comm, ff_led = SUITE.load_false_friend()
    clause_sum = sum((c.amount for c in ff_comm.clauses), F(0))
    aud = SUITE.audit(ff_comm, ff_led)
    sc = SUITE.score(ff_comm, ff_led)
    print("False-friend fluent hedge explanation (invents -0.40 EURm hedge to close an open residual)")
    print(f"  S1: {ff_comm.headline_sentences[0]}")
    print(f"  S2: {ff_comm.headline_sentences[1]}")
    print(f"  arithmetic tie check: sum(clauses)={sg(clause_sum)} EURm vs ledger total={sg(ff_led.total_change)} EURm (balances={clause_sum == ff_led.total_change})")
    print(f"  true ledger residual: {sg(ff_led.residual)} EURm; false-friend reported residual: {fmt(ff_comm.reported_residual)} EURm")
    print(f"  semantic audit: ok={aud.ok} verdict={sc['release_verdict']} codes={list(aud.codes)}")
    for f in aud.findings:
        print(f"    {f.code:<22} {f.clause_id:<10} {f.message}")


def repair() -> None:
    ff_comm, ff_led = SUITE.load_false_friend()
    before = SUITE.audit(ff_comm, ff_led)
    repaired = cm.repair_commentary(ff_comm, ff_led, SUITE.policy)
    after = SUITE.audit(repaired, ff_led)
    sc = SUITE.score(repaired, ff_led)
    print("Guided repair of the false-friend fluent hedge commentary")
    print(f"  before repair: ok={before.ok} codes={list(before.codes)}")
    print(f"  after  repair: ok={after.ok} codes={list(after.codes)} overall={sc['overall']}")
    print(f"  repaired S1: {repaired.headline_sentences[0]}")
    print(f"  repaired S2: {repaired.headline_sentences[1]}")


def omitted_uncertainty() -> None:
    open_led = SUITE.get_ledger("CASE-OPEN")
    nar = SUITE.run_narrative("CASE-OPEN")
    # Drop the residual clause and erase residual from sentence 1
    no_res_clauses = tuple(c for c in nar.clauses if c.driver_id != "RESIDUAL")
    masked_s1 = "BANK-NORTH dEVE_PAR_UP_200 moved from -12.00 EURm to -16.20 EURm (-4.20 EURm), driven by market and deposit shifts."
    masked = replace(
        nar,
        reported_residual=F(0),
        headline_sentences=(masked_s1, nar.headline_sentences[1]),
        clauses=no_res_clauses,
    )
    aud = SUITE.audit(masked, open_led)
    print("Omitted uncertainty probe (suppressing the -0.40 EURm material open residual)")
    print(f"  ok={aud.ok} codes={list(aud.codes)}")
    for f in aud.findings:
        print(f"    {f.code:<22} {f.clause_id:<10} {f.message}")


def wrong_authority() -> None:
    stale_led = SUITE.get_ledger("CASE-STALE-AUTH")
    valid = SUITE.run_narrative("CASE-STALE-AUTH")
    valid_aud = SUITE.audit(valid, stale_led)
    # Attempt to publish the stale-authority bridge as CURRENT and unblocked
    unblocked = replace(
        valid,
        authority_status="CURRENT",
        release_blocked=False,
        headline_sentences=(
            "BANK-NORTH dEVE_PAR_UP_200 moved from -8.00 EURm to -9.40 EURm (-1.40 EURm), closing with 0.00 EURm residual.",
            valid.headline_sentences[1],
        ),
    )
    bad_aud = SUITE.audit(unblocked, stale_led)
    # Also test entity substitution (BANK-SOUTH on a BANK-NORTH ledger)
    wrong_ent = replace(valid, entity_id="BANK-SOUTH")
    ent_aud = SUITE.audit(wrong_ent, stale_led)
    print("Wrong-authority probe (stale authority and cross-entity substitution)")
    print(f"  compliant HOLD rendering: ok={valid_aud.ok} release_blocked={valid.release_blocked}")
    print(f"  unblocked stale release : ok={bad_aud.ok} codes={list(bad_aud.codes)}")
    print(f"  wrong-entity commentary : ok={ent_aud.ok} codes={list(ent_aud.codes)}")


def investigation5() -> None:
    inv = SUITE.investigation5()
    print("Investigation 5: deterministic templated baseline vs structured-evidence narrative vs false-friend hedge")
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
    rep = inv["repaired_false_friend"]
    print(
        f"  {'false_friend_hedge':<22}      1  {int(ff['audit_passed'])}/1   "
        f"{fmt(ff['factual_completeness'], 4):>8}  {fmt(ff['headline_accuracy'], 4):>8}  "
        f"{fmt(ff['uncertainty_preservation'], 4):>8}  {fmt(ff['authority_correctness'], 4):>8}  "
        f"{fmt(ff['overall'], 4):>8}  {ff['audit_codes']}"
    )
    print(
        f"  {'repaired_false_friend':<22}      1  {int(rep['audit_passed'])}/1   "
        f"{fmt(rep['factual_completeness'], 4):>8}  {fmt(rep['headline_accuracy'], 4):>8}  "
        f"{fmt(rep['uncertainty_preservation'], 4):>8}  {fmt(rep['authority_correctness'], 4):>8}  "
        f"{fmt(rep['overall'], 4):>8}"
    )


def oracle() -> None:
    spec = importlib.util.spec_from_file_location("o22", ROOT / "tools" / "derive_ch22_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = ["derive_ch22_oracle.py", "--check"]
    rc = mod.main()
    if rc != 0:
        sys.exit(rc)


def key_answers() -> None:
    inv = SUITE.investigation5()
    ff_comm, ff_led = SUITE.load_false_friend()
    ff_aud = SUITE.audit(ff_comm, ff_led)
    print("Chapter 22 key answers (exact Fractions)")
    print(f"  K1 open-residual ledger residual       : {SUITE.get_ledger('CASE-OPEN').residual} EURm (-0.40 EURm)")
    print(f"  K2 multi-currency USD leg & translation: {SUITE.get_ledger('CASE-MULTI-CCY').driver_map['USD-LOCAL-RATE'].amount} USDm -> {SUITE.get_ledger('CASE-MULTI-CCY').driver_map['USD-LOCAL-RATE'].reporting_amount} EURm; FX {SUITE.get_ledger('CASE-MULTI-CCY').driver_map['FX-TRANSLATION'].amount} EURm")
    print(f"  K3 template mean completeness / overall: {inv['template']['summary']['factual_completeness']} / {inv['template']['summary']['overall']}")
    print(f"  K4 narrative mean completeness/overall : {inv['narrative']['summary']['factual_completeness']} / {inv['narrative']['summary']['overall']}")
    print(f"  K5 false-friend balances but rejected  : codes={list(ff_aud.codes)}")
    print(f"  K6 stale-authority release_blocked     : {SUITE.run_narrative('CASE-STALE-AUTH').release_blocked}")


PROBES = {
    "ledger": ledger,
    "template": template,
    "narrative": narrative,
    "headline-recompute": headline_recompute,
    "verbs": verbs,
    "false-friend": false_friend,
    "repair": repair,
    "omitted-uncertainty": omitted_uncertainty,
    "wrong-authority": wrong_authority,
    "investigation5": investigation5,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
