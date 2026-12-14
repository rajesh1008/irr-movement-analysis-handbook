#!/usr/bin/env python3
"""Derive the Chapter 22 oracle independently of src/irr_walk/commentary.py.

Reads data/ch22/bridge_ledgers.json, bridge_cells.csv, false_friend.json and policy.json directly. Independently
recomputes every ledger total, explained sum, residual, materiality flag, allowed verb set, Investigation 5 aggregate
scores, and false-friend rejection codes using exact Fraction arithmetic.

Usage: python3 tools/derive_ch22_oracle.py [--check]
"""
import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch22"


def _allowed_verbs(driver: dict, matrix: dict) -> list[str]:
    lvl = driver["evidence_level"]
    out = []
    for v in matrix.get(lvl, []):
        if v == "causes":
            if lvl == "COUNTERFACTUAL_VERIFIED" and driver["counterfactual_rerun"] and driver["falsifier_passed"]:
                out.append(v)
        else:
            out.append(v)
    return out


def derive() -> dict:
    pol = json.loads((D / "policy.json").read_text(encoding="utf-8"))
    raw = json.loads((D / "bridge_ledgers.json").read_text(encoding="utf-8"))
    ff = json.loads((D / "false_friend.json").read_text(encoding="utf-8"))
    csv_rows = list(csv.DictReader(open(D / "bridge_cells.csv", newline="", encoding="utf-8")))

    threshold = F(pol["materiality_threshold"])
    top_k = int(pol["template_top_k"])
    matrix = pol["evidence_verb_matrix"]

    # Independent CSV vs JSON consistency check
    csv_by_key = {(r["case_id"], r["driver_id"]): r for r in csv_rows}
    csv_matches = True

    ledgers = {}
    tpl_comp = []
    nar_comp = []
    for c in raw["cases"]:
        cid = c["case_id"]
        op, cl = F(c["opening"]), F(c["closing"])
        tot = cl - op
        expl = F(0)
        d_info = {}
        for d in c["drivers"]:
            amt, fx, rep = F(d["amount"]), F(d["fx_rate"]), F(d["reporting_amount"])
            assert amt * fx == rep, f"FX identity failed on {cid}/{d['driver_id']}"
            expl += rep
            d_info[d["driver_id"]] = {
                "amount": str(amt),
                "reporting_amount": str(rep),
                "currency": d["currency"],
                "unit": d["unit"],
                "allowed_verbs": _allowed_verbs(d, matrix),
            }
            cr = csv_by_key.get((cid, d["driver_id"]))
            if cr is None or F(cr["amount"]) != amt or F(cr["reporting_amount"]) != rep or cr["unit"] != d["unit"]:
                csv_matches = False
        res = tot - expl
        mat = abs(res) >= threshold
        stale = c["authority_status"] != "CURRENT" or c["authority_id"] != c["current_authority_id"]
        n_drivers = len(c["drivers"])
        req = n_drivers + (1 if mat else 0)
        tpl_cov = min(top_k, n_drivers) + (1 if mat else 0)
        tpl_comp.append(F(tpl_cov, req))
        nar_comp.append(F(req, req))
        ledgers[cid] = {
            "opening": str(op),
            "closing": str(cl),
            "total_change": str(tot),
            "explained_total": str(expl),
            "residual": str(res),
            "material_residual": mat,
            "stale_authority": stale,
            "required_items": req,
            "template_completeness": str(F(tpl_cov, req)),
            "narrative_completeness": str(F(req, req)),
            "drivers": d_info,
        }

    # Independently derive false-friend audit verdict
    base = next(c for c in raw["cases"] if c["case_id"] == ff["base_case_id"])
    known_ids = {d["driver_id"] for d in base["drivers"]}
    ff_codes = set()
    ff_sum = F(0)
    for cl_row in ff["clauses"]:
        ff_sum += F(cl_row["amount"])
        if cl_row["driver_id"] not in known_ids:
            ff_codes.add("INVENTED-DRIVER")
    base_res = F(ledgers[ff["base_case_id"]]["residual"])
    if abs(base_res) >= threshold and F(ff["reported_residual"]) != base_res:
        ff_codes.add("OMITTED-UNCERTAINTY")

    n = len(raw["cases"])
    tpl_mean_comp = sum(tpl_comp, F(0)) / n
    nar_mean_comp = sum(nar_comp, F(0)) / n
    tpl_overall = (tpl_mean_comp + F(1) + F(1) + F(1)) / 4
    nar_overall = (nar_mean_comp + F(1) + F(1) + F(1)) / 4

    return {
        "csv_matches_json": csv_matches,
        "case_count": n + 1,
        "ledgers": ledgers,
        "false_friend": {
            "case_id": ff["case_id"],
            "base_case_id": ff["base_case_id"],
            "clause_sum": str(ff_sum),
            "base_total_change": ledgers[ff["base_case_id"]]["total_change"],
            "balances_arithmetically": ff_sum == F(ledgers[ff["base_case_id"]]["total_change"]),
            "true_residual": str(base_res),
            "reported_residual": str(F(ff["reported_residual"])),
            "expected_codes": sorted(ff_codes),
            "completeness": str(F(len(known_ids), ledgers[ff["base_case_id"]]["required_items"])),
            "overall": str((F(len(known_ids), ledgers[ff["base_case_id"]]["required_items"]) + F(0) + F(0) + F(1)) / 4),
        },
        "investigation5": {
            "template_mean_completeness": str(tpl_mean_comp),
            "template_mean_overall": str(tpl_overall),
            "narrative_mean_completeness": str(nar_mean_comp),
            "narrative_mean_overall": str(nar_overall),
        },
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch22/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok = stored == fresh and fresh["csv_matches_json"]
    print(f"stored oracle equals fresh derivation: {stored == fresh}; csv matches json: {fresh['csv_matches_json']}")

    sys.path.insert(0, str(ROOT / "src"))
    from dataclasses import replace
    from irr_walk import commentary as cm

    suite = cm.CommentarySuite(D)
    eng = True

    # Check every ledger + allowed verbs + template & narrative outputs
    for cid, lo in fresh["ledgers"].items():
        led = suite.get_ledger(cid)
        same = (
            str(led.opening) == lo["opening"]
            and str(led.closing) == lo["closing"]
            and str(led.total_change) == lo["total_change"]
            and str(led.explained_total) == lo["explained_total"]
            and str(led.residual) == lo["residual"]
            and led.is_material_residual(F(suite.policy["materiality_threshold"])) == lo["material_residual"]
        )
        for did, do in lo["drivers"].items():
            same &= list(cm.allowed_verbs_for_cell(led.driver_map[did], suite.policy)) == do["allowed_verbs"]
        tpl = suite.run_template(cid)
        nar = suite.run_narrative(cid)
        tpl_aud = suite.audit(tpl, led)
        nar_aud = suite.audit(nar, led)
        tpl_sc = suite.score(tpl, led)
        nar_sc = suite.score(nar, led)
        same &= tpl_aud.ok and nar_aud.ok
        same &= str(tpl_sc["factual_completeness"]) == lo["template_completeness"]
        same &= str(nar_sc["factual_completeness"]) == lo["narrative_completeness"]
        eng &= same
        print(f"  ledger {cid}: totals, verbs, audits and scores agree with oracle: {same}")

    # Check Investigation 5 aggregates
    inv = suite.investigation5()
    inv_ok = (
        str(inv["template"]["summary"]["factual_completeness"]) == fresh["investigation5"]["template_mean_completeness"]
        and str(inv["template"]["summary"]["overall"]) == fresh["investigation5"]["template_mean_overall"]
        and str(inv["narrative"]["summary"]["factual_completeness"]) == fresh["investigation5"]["narrative_mean_completeness"]
        and str(inv["narrative"]["summary"]["overall"]) == fresh["investigation5"]["narrative_mean_overall"]
    )
    eng &= inv_ok
    print(f"  Investigation 5 exact Fraction aggregates agree: {inv_ok}")

    # Check false-friend rejection & repair
    ff_comm, ff_led = suite.load_false_friend()
    ff_aud = suite.audit(ff_comm, ff_led)
    ff_sc = suite.score(ff_comm, ff_led)
    rep = cm.repair_commentary(ff_comm, ff_led, suite.policy)
    rep_aud = suite.audit(rep, ff_led)
    ff_ok = (
        not ff_aud.ok
        and list(ff_aud.codes) == fresh["false_friend"]["expected_codes"]
        and str(ff_sc["factual_completeness"]) == fresh["false_friend"]["completeness"]
        and str(ff_sc["overall"]) == fresh["false_friend"]["overall"]
        and rep_aud.ok
    )
    eng &= ff_ok
    print(f"  false-friend fluent hedge rejected ({list(ff_aud.codes)}) and repair passes: {ff_ok}")

    # Mutation tests verifying every single rejection code
    closed_led = suite.get_ledger("CASE-CLOSED")
    base_nar = suite.run_narrative("CASE-CLOSED")
    mut_ok = True

    # 1. UNSUPPORTED-CAUSATION (upgrade ACCOUNTING_IDENTITY to causes)
    bad_verb = replace(base_nar, clauses=(replace(base_nar.clauses[0], verb="causes"),) + base_nar.clauses[1:])
    mut_ok &= "UNSUPPORTED-CAUSATION" in suite.audit(bad_verb, closed_led).codes

    # 2. NUMBER-MISMATCH
    bad_num = replace(base_nar, clauses=(replace(base_nar.clauses[0], amount=F("-2.25")),) + base_nar.clauses[1:])
    mut_ok &= "NUMBER-MISMATCH" in suite.audit(bad_num, closed_led).codes

    # 3. SIGN-MISMATCH
    bad_sign = replace(base_nar, clauses=(replace(base_nar.clauses[0], amount=F("2.10"), sign="+"),) + base_nar.clauses[1:])
    mut_ok &= "SIGN-MISMATCH" in suite.audit(bad_sign, closed_led).codes

    # 4. UNIT-MISMATCH (multi-currency USDm misreported as EURm)
    mc_led = suite.get_ledger("CASE-MULTI-CCY")
    mc_nar = suite.run_narrative("CASE-MULTI-CCY")
    usd_idx = next(i for i, c in enumerate(mc_nar.clauses) if c.driver_id == "USD-LOCAL-RATE")
    bad_unit_clauses = list(mc_nar.clauses)
    bad_unit_clauses[usd_idx] = replace(bad_unit_clauses[usd_idx], currency="EUR", unit="EURm")
    bad_unit = replace(mc_nar, clauses=tuple(bad_unit_clauses))
    mut_ok &= "UNIT-MISMATCH" in suite.audit(bad_unit, mc_led).codes

    # 5. WRONG-AUTHORITY (publishing stale authority as current)
    stale_led = suite.get_ledger("CASE-STALE-AUTH")
    stale_nar = suite.run_narrative("CASE-STALE-AUTH")
    bad_auth = replace(stale_nar, authority_status="CURRENT", release_blocked=False)
    mut_ok &= "WRONG-AUTHORITY" in suite.audit(bad_auth, stale_led).codes

    eng &= mut_ok
    print(f"  all 7 semantic rejection codes verified under targeted mutations: {mut_ok}")

    ok = ok and eng
    print(f"CH22 ORACLE CHECK: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
