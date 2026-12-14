"""Chapter 22 tests: commentary generation and Investigation 5 (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import commentary as cm

ROOT = Path(__file__).resolve().parents[1]
D22 = ROOT / "data" / "ch22"
SUITE = cm.CommentarySuite(D22)
OR = json.loads((D22 / "oracle.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ ledger & arithmetic


def test_four_signed_ledgers_loaded_with_exact_fractions():
    assert SUITE.order == ["CASE-CLOSED", "CASE-OPEN", "CASE-MULTI-CCY", "CASE-STALE-AUTH"]
    closed = SUITE.get_ledger("CASE-CLOSED")
    assert closed.opening == F("-10")
    assert closed.closing == F("-27/2")
    assert closed.total_change == F("-7/2")
    assert closed.explained_total == F("-7/2")
    assert closed.residual == F(0)


def test_open_residual_ledger_exposes_exact_minus_0_40m():
    led = SUITE.get_ledger("CASE-OPEN")
    assert led.total_change == F("-21/5")
    assert led.explained_total == F("-19/5")
    assert led.residual == F("-2/5")
    assert led.is_material_residual(F(SUITE.policy["materiality_threshold"]))


def test_multi_currency_ledger_fx_identity_and_zero_residual():
    led = SUITE.get_ledger("CASE-MULTI-CCY")
    usd = led.driver_map["USD-LOCAL-RATE"]
    assert usd.amount == F("-11/10")
    assert usd.currency == "USD" and usd.unit == "USDm"
    assert usd.fx_rate == F(10, 11)
    assert usd.amount * usd.fx_rate == usd.reporting_amount == F("-1")
    assert led.total_change == F("-57/20")
    assert led.residual == F(0)


def test_stale_authority_ledger_metadata():
    led = SUITE.get_ledger("CASE-STALE-AUTH")
    assert led.authority_status == "STALE"
    assert led.authority_id != led.current_authority_id
    prepay = led.driver_map["PREPAY-RECAL"]
    assert prepay.counterfactual_rerun is True and prepay.falsifier_passed is False


def test_unknown_case_raises_commentary_error():
    with pytest.raises(cm.CommentaryError):
        SUITE.get_ledger("CASE-DOES-NOT-EXIST")


# ------------------------------------------------------------------ clause bindings & generators


def test_clause_binding_has_exact_ten_typed_fields():
    nar = SUITE.run_narrative("CASE-CLOSED")
    cl = nar.clauses[0]
    expected_fields = (
        "clause_id",
        "run_id",
        "driver_id",
        "amount",
        "sign",
        "currency",
        "unit",
        "evidence_id",
        "evidence_level",
        "verb",
    )
    assert tuple(cl.__dataclass_fields__.keys()) == expected_fields
    assert isinstance(cl.amount, F)
    assert cl.sign == cm.sign_of(cl.amount)


@pytest.mark.parametrize("cid", ["CASE-CLOSED", "CASE-OPEN", "CASE-MULTI-CCY", "CASE-STALE-AUTH"])
def test_template_and_narrative_both_pass_semantic_audit(cid):
    led = SUITE.get_ledger(cid)
    for comm in (SUITE.run_template(cid), SUITE.run_narrative(cid)):
        res = SUITE.audit(comm, led)
        assert res.ok, f"{cid} ({comm.generator}) unexpectedly failed: {res.findings}"
        assert res.headline_check["ok"]


def test_template_ranks_top_two_drivers_and_exposes_open_residual():
    tpl = SUITE.run_template("CASE-OPEN")
    driver_ids = [c.driver_id for c in tpl.clauses]
    assert driver_ids == ["CURVE-PARALLEL", "DEPOSIT-BETA", "RESIDUAL"]
    assert "-0.40 EURm" in tpl.headline_sentences[0]
    assert "ALM-MODEL-OWNER" in tpl.headline_sentences[0]


def test_template_is_conservative_on_causal_verbs():
    tpl = SUITE.run_template("CASE-OPEN")
    verbs = {c.driver_id: c.verb for c in tpl.clauses}
    assert verbs["CURVE-PARALLEL"] == "contributes"
    assert verbs["DEPOSIT-BETA"] == "contributes"
    assert verbs["RESIDUAL"] == "contributes"


def test_narrative_covers_all_drivers_with_audited_verbs():
    nar = SUITE.run_narrative("CASE-OPEN")
    verbs = {c.driver_id: c.verb for c in nar.clauses}
    assert verbs == {
        "CURVE-PARALLEL": "contributes",
        "DEPOSIT-BETA": "causes",
        "MIX-SHIFT": "coincides",
        "RESIDUAL": "contributes",
    }


def test_narrative_on_multi_currency_preserves_native_and_translated_amounts():
    nar = SUITE.run_narrative("CASE-MULTI-CCY")
    usd_cl = next(c for c in nar.clauses if c.driver_id == "USD-LOCAL-RATE")
    assert usd_cl.amount == F("-11/10") and usd_cl.currency == "USD" and usd_cl.unit == "USDm"
    assert "-1.10 USDm (-1.00 EURm translated)" in nar.headline_sentences[1]


def test_stale_authority_blocks_release_in_both_generators():
    for comm in (SUITE.run_template("CASE-STALE-AUTH"), SUITE.run_narrative("CASE-STALE-AUTH")):
        assert comm.release_blocked is True
        assert "STALE AUTHORITY" in comm.headline_sentences[0]


# ------------------------------------------------------------------ strict verb auditing


def test_verb_causes_rejected_for_accounting_identity():
    led = SUITE.get_ledger("CASE-CLOSED")
    nar = SUITE.run_narrative("CASE-CLOSED")
    bad = replace(nar, clauses=(replace(nar.clauses[0], verb="causes"),) + nar.clauses[1:])
    res = SUITE.audit(bad, led)
    assert not res.ok and "UNSUPPORTED-CAUSATION" in res.codes


def test_verb_causes_rejected_when_falsifier_did_not_pass():
    led = SUITE.get_ledger("CASE-STALE-AUTH")
    nar = SUITE.run_narrative("CASE-STALE-AUTH")
    idx = next(i for i, c in enumerate(nar.clauses) if c.driver_id == "PREPAY-RECAL")
    clauses = list(nar.clauses)
    clauses[idx] = replace(clauses[idx], verb="causes")
    res = SUITE.audit(replace(nar, clauses=tuple(clauses)), led)
    assert not res.ok and "UNSUPPORTED-CAUSATION" in res.codes


def test_verb_contributes_rejected_for_observed_comovement():
    led = SUITE.get_ledger("CASE-OPEN")
    nar = SUITE.run_narrative("CASE-OPEN")
    idx = next(i for i, c in enumerate(nar.clauses) if c.driver_id == "MIX-SHIFT")
    clauses = list(nar.clauses)
    clauses[idx] = replace(clauses[idx], verb="contributes")
    res = SUITE.audit(replace(nar, clauses=tuple(clauses)), led)
    assert not res.ok and "UNSUPPORTED-CAUSATION" in res.codes


def test_unknown_verb_rejected_as_unsupported_causation():
    led = SUITE.get_ledger("CASE-CLOSED")
    nar = SUITE.run_narrative("CASE-CLOSED")
    bad = replace(nar, clauses=(replace(nar.clauses[0], verb="explains"),) + nar.clauses[1:])
    res = SUITE.audit(bad, led)
    assert not res.ok and "UNSUPPORTED-CAUSATION" in res.codes


def test_evidence_level_inflation_rejected():
    led = SUITE.get_ledger("CASE-CLOSED")
    nar = SUITE.run_narrative("CASE-CLOSED")
    bad = replace(nar, clauses=(replace(nar.clauses[0], evidence_level="COUNTERFACTUAL_VERIFIED"),) + nar.clauses[1:])
    res = SUITE.audit(bad, led)
    assert not res.ok and "UNSUPPORTED-CAUSATION" in res.codes


# ------------------------------------------------------------------ semantic rejection codes


def test_false_friend_fluent_hedge_balances_arithmetically_yet_is_rejected():
    ff_comm, ff_led = SUITE.load_false_friend()
    assert sum((c.amount for c in ff_comm.clauses), F(0)) == ff_led.total_change == F("-21/5")
    res = SUITE.audit(ff_comm, ff_led)
    assert not res.ok
    assert set(res.codes) == {"INVENTED-DRIVER", "OMITTED-UNCERTAINTY"}


def test_repair_commentary_fixes_false_friend_and_passes_audit():
    ff_comm, ff_led = SUITE.load_false_friend()
    repaired = cm.repair_commentary(ff_comm, ff_led, SUITE.policy)
    res = SUITE.audit(repaired, ff_led)
    assert res.ok
    assert repaired.reported_residual == F("-2/5")
    assert all(c.driver_id != "HEDGE-BASIS" for c in repaired.clauses)
    assert any(c.driver_id == "RESIDUAL" for c in repaired.clauses)


def test_fabricated_evidence_id_rejected_as_invented_driver():
    led = SUITE.get_ledger("CASE-CLOSED")
    nar = SUITE.run_narrative("CASE-CLOSED")
    bad = replace(nar, clauses=(replace(nar.clauses[0], evidence_id="EV-FABRICATED"),) + nar.clauses[1:])
    res = SUITE.audit(bad, led)
    assert not res.ok and "INVENTED-DRIVER" in res.codes


def test_number_mismatch_rejected_in_clause_and_headline():
    led = SUITE.get_ledger("CASE-CLOSED")
    nar = SUITE.run_narrative("CASE-CLOSED")
    bad_cl = replace(nar, clauses=(replace(nar.clauses[0], amount=F("-2.35")),) + nar.clauses[1:])
    assert "NUMBER-MISMATCH" in SUITE.audit(bad_cl, led).codes
    bad_hl = replace(
        nar,
        headline_sentences=(nar.headline_sentences[0], nar.headline_sentences[1].replace("-2.10 EURm", "-2.35 EURm")),
    )
    chk = cm.verify_headline_numbers(bad_hl, led, SUITE.policy)
    assert not chk["ok"]
    assert any(code == "NUMBER-MISMATCH" for code, _ in chk["errors"])


def test_sign_mismatch_rejected_in_clause_and_headline():
    led = SUITE.get_ledger("CASE-CLOSED")
    nar = SUITE.run_narrative("CASE-CLOSED")
    bad_cl = replace(nar, clauses=(replace(nar.clauses[0], amount=F("2.10"), sign="+"),) + nar.clauses[1:])
    assert "SIGN-MISMATCH" in SUITE.audit(bad_cl, led).codes
    bad_hl = replace(
        nar,
        headline_sentences=(nar.headline_sentences[0], nar.headline_sentences[1].replace("-2.10 EURm", "+2.10 EURm")),
    )
    chk = cm.verify_headline_numbers(bad_hl, led, SUITE.policy)
    assert not chk["ok"]
    assert any(code == "SIGN-MISMATCH" for code, _ in chk["errors"])


def test_unit_mismatch_rejected_in_multi_currency_clause_and_headline():
    led = SUITE.get_ledger("CASE-MULTI-CCY")
    nar = SUITE.run_narrative("CASE-MULTI-CCY")
    idx = next(i for i, c in enumerate(nar.clauses) if c.driver_id == "USD-LOCAL-RATE")
    clauses = list(nar.clauses)
    clauses[idx] = replace(clauses[idx], currency="EUR", unit="EURm")
    res = SUITE.audit(replace(nar, clauses=tuple(clauses)), led)
    assert not res.ok and "UNIT-MISMATCH" in res.codes
    bad_hl = replace(
        nar,
        headline_sentences=(nar.headline_sentences[0], nar.headline_sentences[1].replace("-1.10 USDm", "-1.10 EURm")),
    )
    chk = cm.verify_headline_numbers(bad_hl, led, SUITE.policy)
    assert not chk["ok"]
    assert any(code == "UNIT-MISMATCH" for code, _ in chk["errors"])


def test_omitted_uncertainty_when_open_residual_clause_and_headline_suppressed():
    led = SUITE.get_ledger("CASE-OPEN")
    nar = SUITE.run_narrative("CASE-OPEN")
    no_res = replace(
        nar,
        reported_residual=F(0),
        headline_sentences=(
            "BANK-NORTH dEVE_PAR_UP_200 moved from -12.00 EURm to -16.20 EURm (-4.20 EURm), closing with 0.00 EURm residual.",
            nar.headline_sentences[1],
        ),
        clauses=tuple(c for c in nar.clauses if c.driver_id != "RESIDUAL"),
    )
    res = SUITE.audit(no_res, led)
    assert not res.ok and "OMITTED-UNCERTAINTY" in res.codes


def test_wrong_authority_for_unblocked_stale_release_and_entity_swap():
    led = SUITE.get_ledger("CASE-STALE-AUTH")
    nar = SUITE.run_narrative("CASE-STALE-AUTH")
    unblocked = replace(nar, authority_status="CURRENT", release_blocked=False)
    assert "WRONG-AUTHORITY" in SUITE.audit(unblocked, led).codes
    wrong_ent = replace(nar, entity_id="BANK-SOUTH")
    assert "WRONG-AUTHORITY" in SUITE.audit(wrong_ent, led).codes
    closed_led = SUITE.get_ledger("CASE-CLOSED")
    closed_nar = SUITE.run_narrative("CASE-CLOSED")
    wrong_auth = replace(closed_nar, authority_id="AUTH-2026-OLD")
    assert "WRONG-AUTHORITY" in SUITE.audit(wrong_auth, closed_led).codes


# ------------------------------------------------------------------ Investigation 5 & oracle


def test_investigation5_scores_agree_with_independent_oracle():
    inv = SUITE.investigation5()
    assert str(inv["template"]["summary"]["factual_completeness"]) == OR["investigation5"]["template_mean_completeness"]
    assert str(inv["template"]["summary"]["overall"]) == OR["investigation5"]["template_mean_overall"]
    assert str(inv["narrative"]["summary"]["factual_completeness"]) == OR["investigation5"]["narrative_mean_completeness"]
    assert str(inv["narrative"]["summary"]["overall"]) == OR["investigation5"]["narrative_mean_overall"]
    assert inv["template"]["summary"]["factual_completeness"] == F(37, 48)
    assert inv["narrative"]["summary"]["factual_completeness"] == F(1)
    assert inv["false_friend"]["release_verdict"] == "REJECTED"
    assert inv["repaired_false_friend"]["release_verdict"] == "PASS"


# ------------------------------------------------------------------ CLI & labs


def test_cli_flags_and_exit_codes(capsys):
    assert cm.main([str(D22), "--template"]) == 0
    assert cm.main([str(D22), "--narrative", "--case", "CASE-OPEN"]) == 0
    assert cm.main([str(D22), "--audit", "--case", "CASE-MULTI-CCY"]) == 0
    assert cm.main([str(D22), "--headline-check"]) == 0
    assert cm.main([str(D22), "--investigation5"]) == 0
    # False-friend must exit 2 on rejected commentary
    rc = cm.main([str(D22), "--false-friend"])
    assert rc == 2
    out = capsys.readouterr().out
    assert "INVENTED-DRIVER" in out and "OMITTED-UNCERTAINTY" in out


@pytest.mark.parametrize(
    "probe",
    [
        "ledger",
        "template",
        "narrative",
        "headline-recompute",
        "verbs",
        "false-friend",
        "repair",
        "omitted-uncertainty",
        "wrong-authority",
        "investigation5",
        "oracle",
        "key-answers",
    ],
)
def test_ch22_lab_probes_run_cleanly(probe):
    r = subprocess.run(
        [sys.executable, str(ROOT / "labs" / "ch22_commentary.py"), probe],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, f"probe {probe} failed:\n{r.stdout}\n{r.stderr}"
    assert r.stdout.strip()
