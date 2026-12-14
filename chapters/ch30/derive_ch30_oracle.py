#!/usr/bin/env python3
"""Derive the Chapter 30 oracle independently of src/irr_walk/capstone.py.

Reads data/ch30 raw CSV/JSON files directly, re-prices both dates via independent exact Fraction arithmetic,
derives the ordered counterfactual bridge for EARN_SENS_12M and EV_SENS across BANK-NORTH, BANK-SOUTH, and GROUP,
verifies transfer zero-sum, binding floor nonlinearity, quiet group headline vs local triggers, open material
residual forcing HOLD_CAUSAL_CLOSURE, mid-defence beta=0.55 shift, and post-approval vintage hash drift.
Usage: python3 tools/derive_ch30_oracle.py [--check]
"""
from __future__ import annotations

import csv
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "ch30"
METRICS = ("EARN_SENS_12M", "EV_SENS")
PERIMETERS = ("BANK-NORTH", "BANK-SOUTH", "GROUP")


def _fs(x: F) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def _r2(x: F) -> str:
    n, d = (x * 100).numerator, (x * 100).denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    return f"{'-' if r < 0 else ''}{abs(r) // 100}.{abs(r) % 100:02d}"


def _pv_sum(bal: F, cpn: F, mat: int, rate: F) -> F:
    tot = F(0)
    for t in range(1, mat + 1):
        cf = bal * cpn + (bal if t == mat else F(0))
        tot += cf / ((F(1) + rate) ** t)
    return tot


def _eval_book(rows, curves, fx_map, shock: F, beta_override=None, ignore_floor=False):
    out = {m: {p: F(0) for p in PERIMETERS} for m in METRICS}
    for r in rows:
        ccy, ent = r["currency"], r["entity"]
        fx = F(fx_map[ccy])
        sgn = F(1) if r["side"] == "asset" else F(-1)
        bal = F(r["balance"])
        pils = curves[ccy]["pillars"]
        k = r["kind"]

        if k == "fixed":
            mat = int(r["maturity_years"])
            cpn = F(r["rate"])
            y = F(pils[str(mat)])
            ev = sgn * (_pv_sum(bal, cpn, mat, y + shock) - _pv_sum(bal, cpn, mat, y))
            earn = sgn * bal * shock * max(F(0), F(1) - F(mat))
        elif k == "floating":
            ry = F(r["reset_years"])
            earn = sgn * bal * shock * max(F(0), F(1) - ry)
            if ry == 0:
                ev = F(0)
            else:
                y1 = F(pils["1"])
                cf = bal * (F(1) + (y1 + F(r["spread"])) * ry)
                ev = sgn * (cf / (F(1) + (y1 + shock) * ry) - cf / (F(1) + y1 * ry))
        elif k == "floored_deposit":
            beta = F(beta_override) if beta_override is not None else F(r["beta"])
            mgn, flr = F(r["margin"]), F(r["floor_rate"])
            bmat = int(r["behavioural_maturity_years"])
            r0, rd = F(pils["0"]), F(pils[str(bmat)])
            if ignore_floor:
                pb = beta * r0 + mgn
                ps = beta * (r0 + shock) + mgn
            else:
                pb = max(flr, beta * r0 + mgn)
                ps = max(flr, beta * (r0 + shock) + mgn)
            earn = sgn * bal * (ps - pb)
            ev = sgn * (_pv_sum(bal, ps, bmat, rd + shock) - _pv_sum(bal, pb, bmat, rd))
        else:
            raise ValueError(k)

        out["EARN_SENS_12M"][ent] += earn * fx
        out["EARN_SENS_12M"]["GROUP"] += earn * fx
        out["EV_SENS"][ent] += ev * fx
        out["EV_SENS"]["GROUP"] += ev * fx
    return out


def derive() -> dict:
    pol = json.loads((D / "policy.json").read_text(encoding="utf-8"))
    crvs = json.loads((D / "curves.json").read_text(encoding="utf-8"))
    fx = json.loads((D / "fx_rates.json").read_text(encoding="utf-8"))
    asm = json.loads((D / "assumptions.json").read_text(encoding="utf-8"))
    rep = json.loads((D / "reported_close.json").read_text(encoding="utf-8"))
    pos_t0 = list(csv.DictReader(open(D / "positions_t0.csv", newline="", encoding="utf-8")))
    pos_t1 = list(csv.DictReader(open(D / "positions_t1.csv", newline="", encoding="utf-8")))

    shock = F(int(asm["shock_bp"]), 10000)
    c0 = {"XTS": crvs[pol["xts_curve_open"]], "XTR": crvs[pol["xtr_curve_open"]]}
    c1_v1 = {"XTS": crvs[pol["xts_curve_close_v1"]], "XTR": crvs[pol["xtr_curve_close"]]}
    c1_v2 = {"XTS": crvs[pol["xts_curve_close_v2"]], "XTR": crvs[pol["xtr_curve_close"]]}
    fx0, fx1 = fx[pol["open_date"]], fx[pol["close_date"]]

    pos_tfr = [dict(p, entity="BANK-SOUTH") if p["position_id"] == pol["transfer_position_id"] else dict(p) for p in pos_t0]

    s0 = _eval_book(pos_t0, c0, fx0, shock)
    s1 = _eval_book(pos_tfr, c0, fx0, shock)
    s2 = _eval_book(pos_t1, c0, fx0, shock)
    s3 = _eval_book(pos_t1, c1_v1, fx0, shock)
    s4 = _eval_book(pos_t1, c1_v2, fx0, shock)
    s5 = _eval_book(pos_t1, c1_v2, fx1, shock)

    bridge = {}
    residuals = {}
    routing = {}
    for m in METRICS:
        bridge[m] = {}
        residuals[m] = {}
        mp = pol["metrics"][m]
        lt, gt = F(mp["local_trigger"]), F(mp["group_trigger"])
        tol, esc = F(mp["residual_tolerance"]), F(mp["residual_escalation"])
        for per in PERIMETERS:
            op = F(rep[pol["open_date"]][m][per])
            cl = F(rep[pol["close_date"]][m][per])
            assert op == s0[m][per]
            unexp = cl - s5[m][per]
            bridge[m][per] = {
                "opening": _fs(op),
                "opening_2dp": _r2(op),
                "ENTITY_TRANSFER": _fs(s1[m][per] - s0[m][per]),
                "VOLUME_AND_MIX": _fs(s2[m][per] - s1[m][per]),
                "CURVE_MOVE_INITIAL": _fs(s3[m][per] - s2[m][per]),
                "CURVE_REVISION_XTS": _fs(s4[m][per] - s3[m][per]),
                "FX_TRANSLATION": _fs(s5[m][per] - s4[m][per]),
                "modelled_close": _fs(s5[m][per]),
                "UNEXPLAINED": _fs(unexp),
                "UNEXPLAINED_2dp": _r2(unexp),
                "closing": _fs(cl),
                "closing_2dp": _r2(cl),
                "observed_total_move": _fs(cl - op),
                "observed_total_move_2dp": _r2(cl - op),
            }
            residuals[m][per] = {
                "amount": _fs(unexp),
                "material": abs(unexp) > tol,
                "exceeds_escalation": abs(unexp) > esc,
            }
        n_mv = F(rep[pol["close_date"]][m]["BANK-NORTH"]) - F(rep[pol["open_date"]][m]["BANK-NORTH"])
        s_mv = F(rep[pol["close_date"]][m]["BANK-SOUTH"]) - F(rep[pol["open_date"]][m]["BANK-SOUTH"])
        g_mv = F(rep[pol["close_date"]][m]["GROUP"]) - F(rep[pol["open_date"]][m]["GROUP"])
        routing[m] = {
            "group_headline": "ESCALATE" if abs(g_mv) >= gt else "ROUTINE",
            "BANK-NORTH": "ESCALATE" if abs(n_mv) >= lt else "ROUTINE",
            "BANK-SOUTH": "ESCALATE" if abs(s_mv) >= lt else "ROUTINE",
            "quiet_group_hiding_local": (abs(n_mv) >= lt and abs(s_mv) >= lt and n_mv * s_mv < 0 and abs(g_mv) < gt),
        }

    # Floor nonlinearity on DEP-FLOOR-01
    dep_t0 = [p for p in pos_t0 if p["position_id"] == "DEP-FLOOR-01"]
    dep_t1 = [p for p in pos_t1 if p["position_id"] == "DEP-FLOOR-01"]
    f_open_fl = _eval_book(dep_t0, c0, fx0, shock, ignore_floor=False)
    f_open_ln = _eval_book(dep_t0, c0, fx0, shock, ignore_floor=True)
    f_cls_fl = _eval_book(dep_t1, c1_v2, fx1, shock, ignore_floor=False)
    f_cls_ln = _eval_book(dep_t1, c1_v2, fx1, shock, ignore_floor=True)

    # Beta 0.55 mid-defence shift
    s0_b = _eval_book(pos_t0, c0, fx0, shock, beta_override="0.55")
    s5_b = _eval_book(pos_t1, c1_v2, fx1, shock, beta_override="0.55")
    beta_shift = {}
    for m in METRICS:
        unexp_g = F(rep[pol["close_date"]][m]["GROUP"]) - s5[m]["GROUP"]
        orig_mv = (s5[m]["GROUP"] + unexp_g) - s0[m]["GROUP"]
        rev_mv = (s5_b[m]["GROUP"] + unexp_g) - s0_b[m]["GROUP"]
        beta_shift[m] = {
            "group_opening_diff": _fs(s0_b[m]["GROUP"] - s0[m]["GROUP"]),
            "group_closing_diff": _fs(s5_b[m]["GROUP"] - s5[m]["GROUP"]),
            "group_move_diff": _fs(rev_mv - orig_mv),
            "group_move_diff_2dp": _r2(rev_mv - orig_mv),
        }

    return {
        "pack_id": pol["pack_id"],
        "disposition": "HOLD_CAUSAL_CLOSURE",
        "bridge": bridge,
        "residuals": residuals,
        "routing": routing,
        "floor_nonlinearity": {
            "open_earn_diff": _fs(f_open_fl["EARN_SENS_12M"]["GROUP"] - f_open_ln["EARN_SENS_12M"]["GROUP"]),
            "close_earn_diff": _fs(f_cls_fl["EARN_SENS_12M"]["GROUP"] - f_cls_ln["EARN_SENS_12M"]["GROUP"]),
            "curve_move_earn_floored": _fs(f_cls_fl["EARN_SENS_12M"]["GROUP"] - f_open_fl["EARN_SENS_12M"]["GROUP"]),
            "curve_move_earn_linear": _fs(f_cls_ln["EARN_SENS_12M"]["GROUP"] - f_open_ln["EARN_SENS_12M"]["GROUP"]),
        },
        "beta_055_shift": beta_shift,
    }


def main() -> int:
    fresh = derive()
    if "--check" not in sys.argv:
        (D / "oracle.json").write_text(json.dumps(fresh, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote data/ch30/oracle.json")
        return 0

    stored = json.loads((D / "oracle.json").read_text(encoding="utf-8"))
    ok_stored = stored == fresh
    print(f"stored oracle equals fresh derivation: {ok_stored}")

    sys.path.insert(0, str(ROOT / "src"))
    from irr_walk import capstone as cap

    eng = cap.CapstoneEngine(D)
    pack = eng.build_pack()

    checks = []
    checks.append(("disposition_hold", pack["disposition"] == "HOLD_CAUSAL_CLOSURE" and pack["causal_closure_withheld"]))

    # Bridge exact equality on every metric, perimeter, and step
    bridge_ok = True
    for m in METRICS:
        for per in PERIMETERS:
            row = pack["ledger"]["metrics"][m][per]
            o = fresh["bridge"][m][per]
            bridge_ok &= (
                _fs(row["opening"]) == o["opening"]
                and _fs(row["closing"]) == o["closing"]
                and _fs(row["modelled_close"]) == o["modelled_close"]
                and _fs(row["unexplained"]) == o["UNEXPLAINED"]
                and _fs(row["observed_total_move"]) == o["observed_total_move"]
                and row["exact_tie_out"]
            )
            for step_name in ("ENTITY_TRANSFER", "VOLUME_AND_MIX", "CURVE_MOVE_INITIAL", "CURVE_REVISION_XTS", "FX_TRANSLATION"):
                bridge_ok &= _fs(row["steps_by_name"][step_name]) == o[step_name]
    checks.append(("bridge_exact", bridge_ok))

    # Independent benchmark repricer agrees exactly
    checks.append(("benchmark_exact", pack["benchmark"]["all_within_tolerance"] and pack["benchmark"]["exact_zero_diff"]))

    # Transfer zero-sum at GROUP
    tfr_ok = all(
        pack["transfer_reconciliation"]["by_metric"][m]["nets_to_zero"]
        for m in METRICS
    ) and pack["transfer_reconciliation"]["by_metric"]["EV_SENS"]["BANK-NORTH"] != F(0)
    checks.append(("transfer_zero_sum", tfr_ok))

    # Floor nonlinearity
    fl = pack["floor_analysis"]
    fl_ok = (
        fl["dates"]["open"]["floor_binds_base"]
        and fl["dates"]["close_v2"]["floor_binds_base"]
        and _fs(fl["dates"]["open"]["earn_nonlinearity"]) == fresh["floor_nonlinearity"]["open_earn_diff"]
        and _fs(fl["dates"]["close_v2"]["earn_nonlinearity"]) == fresh["floor_nonlinearity"]["close_earn_diff"]
        and _fs(fl["curve_move_earn_floored"]) == fresh["floor_nonlinearity"]["curve_move_earn_floored"]
        and _fs(fl["curve_move_earn_linear"]) == fresh["floor_nonlinearity"]["curve_move_earn_linear"]
    )
    checks.append(("floor_nonlinearity", fl_ok))

    # Quiet group hiding opposing local breaches + all three routing dispositions
    rt = pack["routing"]
    rt_ok = set(rt["dispositions_observed"]) == {"ESCALATE", "HOLD", "ROUTINE"}
    for m in METRICS:
        mr = rt["by_metric"][m]
        ro = fresh["routing"][m]
        rt_ok &= (
            mr["group_headline_routing"] == ro["group_headline"]
            and mr["quiet_group_hiding_local_breaches"] == ro["quiet_group_hiding_local"]
            and mr["local_routing"]["BANK-NORTH"]["routing"] == ro["BANK-NORTH"]
            and mr["local_routing"]["BANK-SOUTH"]["routing"] == ro["BANK-SOUTH"]
            and mr["residual_routing"] == "HOLD"
        )
    checks.append(("routing_and_quiet_group", rt_ok))

    # Mid-defence beta=0.55 shift
    vb = eng.vary_deposit_beta("0.55")
    vb_ok = (
        vb["floor_binds_open_orig"] is True
        and vb["floor_binds_open_revised"] is False
        and vb["revised_signature_sha256"] != vb["original_signature_sha256"]
    )
    for m in METRICS:
        dm = vb["diff_by_metric"][m]
        vo = fresh["beta_055_shift"][m]
        vb_ok &= (
            _fs(dm["group_opening_diff"]) == vo["group_opening_diff"]
            and _fs(dm["group_closing_diff"]) == vo["group_closing_diff"]
            and _fs(dm["group_move_diff"]) == vo["group_move_diff"]
        )
    checks.append(("vary_beta_055", vb_ok))

    # Post-approval vintage change gate
    pv = eng.simulate_post_approval_vintage_change()
    pv_ok = (
        pv["error_code"] == "VINTAGE-CHANGED-POST-APPROVAL"
        and pv["release_allowed"] is False
        and pv["new_evidence_pack_id"] != pv["blocked_draft_pack_id"]
        and pv["original_decision_intact"] is True
        and pv["approved_vintage_hash"] != pv["current_vintage_hash"]
    )
    checks.append(("post_approval_vintage", pv_ok))

    all_ok = ok_stored and all(flag for _, flag in checks)
    for name, flag in checks:
        print(f"  check {name:<25}: {flag}")
    print(f"CH30 ORACLE CHECK: {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
