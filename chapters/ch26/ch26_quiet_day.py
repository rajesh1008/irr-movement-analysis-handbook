#!/usr/bin/env python3
"""Chapter 26 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch26_quiet_day.py PROBE
Probes: headline three-days staged-reveal vintage calendar independent-obs acceptance oracle key-answers
Reads data/ch26.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from irr_walk import quiet_day as qd

ROOT = Path(__file__).resolve().parents[1]
D26 = ROOT / "data" / "ch26"
DET = qd.QuietDayDetector(D26)
fmt = qd.fmt


def headline():
    print("Headline movement table: identical across all three flat days (2027-02-15, 2027-02-16, 2027-02-17)")
    hl = DET.headline("DAY-HOLIDAY")
    print(f"  {'Segment':<12} {'Opening':>14} {'Closing':>14} {'Movement':>12}")
    for r in hl["segments"]:
        print(f"  {r['segment']:<12} {fmt(r['opening']):>14} {fmt(r['closing']):>14} {fmt(r['movement'], 2, True):>12}")
    print(
        f"  {'TOTAL':<12} {fmt(hl['total_opening']):>14} {fmt(hl['total_closing']):>14} "
        f"{fmt(hl['total_movement'], 2, True):>12}"
    )
    cmp = DET.compare_flat_days()
    print(f"Byte-identical displayed figures across all three days: {cmp['displayed_identical']}")
    print(f"Stage-1 action for every day (headline only): {cmp['stage_1_actions']}")


def three_days():
    print("Comparison of the three display-identical flat days")
    for day in qd.FLAT_DAYS:
        rev = DET.staged_reveal(day)
        mv = DET.market_vintage(day)
        cal = DET.calendar_check(day)
        obs = DET.independent_observation(day)
        print(
            f"  {day:<18} date={rev['business_date']} bday={str(cal['is_business_day']):<5} "
            f"vintage={mv['vintage_date']} hash_chg={str(mv['hash_changed']):<5} "
            f"cache={str(mv['cache_hit']):<5} obs={fmt(obs['obs_move_bp'], 2, True):>7}bp "
            f"-> {rev['final_action']} (S{rev['earliest_final_stage']})"
        )


def staged_reveal():
    print("Four-stage evidence reveal: earliest justified action at every stage")
    for day in qd.FLAT_DAYS:
        rev = DET.staged_reveal(day)
        print(f"\n{day} ({rev['business_date']}): final {rev['final_action']} (earliest final: Stage {rev['earliest_final_stage']})")
        for st in rev["stages"]:
            flag = "DECISIVE" if st["decisive"] else "pending"
            print(f"  Stage {st['stage']} [{st['stage_name']:<39}] {st['action']:<30} ({flag})")
            print(f"    {st['reason']}")


def vintage():
    print("Stage 2 evidence: market curve vintage timestamps and canonical SHA-256 payload hashes")
    for day in DET.day_order:
        mv = DET.market_vintage(day)
        print(
            f"  {day:<18} date={mv['business_date']} vintage={mv['vintage_ts']} "
            f"match={str(mv['vintage_matches_date']):<5} hash={mv['computed_hash'][:16]} "
            f"changed={str(mv['hash_changed']):<5} cache={str(mv['cache_hit']):<5} "
            f"max_crv={fmt(mv['max_curve_move_bp'], 2)}bp trades={mv['trades_booked']} "
            f"net_pos={fmt(mv['net_position_change'])}"
        )


def calendar():
    print("Stage 3 evidence: CAL-XTS business calendar and holiday schedule")
    for day in qd.FLAT_DAYS:
        c = DET.calendar_check(day)
        print(
            f"  {day:<18} {c['business_date']} open={str(c['is_business_day']):<5} "
            f"holiday={str(c['holiday_name'] or '-'):<24} prev_bday={c['previous_business_date']} "
            f"vintage_matches_prev={c['vintage_matches_prior_bday']}"
        )


def independent_obs():
    print("Stage 4 evidence: independent external 5Y XTS benchmark observation")
    for day in DET.day_order:
        o = DET.independent_observation(day)
        print(
            f"  {day:<18} {o['business_date']} {o['benchmark_id']} rate={fmt(o['benchmark_rate_pct'], 4)}% "
            f"move={fmt(o['obs_move_bp'], 2, True):>7}bp open={str(o['market_open']):<5} "
            f"within_flat_tol={str(o['within_flat_tolerance']):<5} "
            f"exceeds_stale={o['exceeds_stale_threshold']} ({o['source']})"
        )


def acceptance():
    print("Acceptance challenge: distinguish real flat day from repeated snapshots using source evidence")
    real = DET.staged_reveal("DAY-GENUINE-FLAT")
    replay = DET.staged_reveal("DAY-FROZEN-REPLAY")
    hol = DET.staged_reveal("DAY-HOLIDAY")
    mv_real = DET.market_vintage("DAY-GENUINE-FLAT")
    mv_rep = DET.market_vintage("DAY-FROZEN-REPLAY")
    obs_real = DET.independent_observation("DAY-GENUINE-FLAT")
    obs_rep = DET.independent_observation("DAY-FROZEN-REPLAY")
    print(f"  1. Display tie check: identical={DET.compare_flat_days()['displayed_identical']}")
    print(
        f"  2. Real flat (2027-02-16): fresh vintage={mv_real['vintage_ts']}, hash_changed={mv_real['hash_changed']}, "
        f"obs={fmt(obs_real['obs_move_bp'], 2, True)}bp -> {real['final_action']}"
    )
    print(
        f"  3. Frozen replay (2027-02-17): stale vintage={mv_rep['vintage_ts']}, hash_changed={mv_rep['hash_changed']}, "
        f"cache_hit={mv_rep['cache_hit']}, obs={fmt(obs_rep['obs_move_bp'], 2, True)}bp -> {replay['final_action']}"
    )
    print(f"  4. Holiday (2027-02-15): calendar holiday -> {hol['final_action']} (decisive at Stage {hol['earliest_final_stage']})")
    rc = qd.main([str(D26), "--day", "DAY-FROZEN-REPLAY", "--strict"])
    print(f"  5. Strict CLI exit code on DAY-FROZEN-REPLAY: {rc} (expected 2)")


def oracle():
    spec = importlib.util.spec_from_file_location("ch26_oracle", ROOT / "tools" / "derive_ch26_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = ["derive_ch26_oracle.py", "--check"]
    rc = mod.main()
    if rc != 0:
        raise SystemExit(rc)


def key_answers():
    print("Chapter 26 key answers:")
    cmp = DET.compare_flat_days()
    print(f"  K1. All three flat days have identical 5-segment display (-3,000,000.00 closing, 0.00 move): {cmp['displayed_identical']}")
    print(f"  K2. Stage 1 (headline only) justifies INDETERMINATE on all 3 days: {cmp['stage_1_actions']}")
    print(f"  K3. Stage 2 (+vintage/hash) separates fresh-feed candidate from repeated-hash pair: {cmp['stage_2_actions']}")
    print(f"  K4. Stage 3 (+CAL-XTS) resolves DAY-HOLIDAY -> NO_ACTION_HOLIDAY (earliest final = Stage 3): {cmp['stage_3_actions']}")
    print(f"  K5. Stage 4 (+independent obs: +0.30 bp vs +18.00 bp) resolves open days: {cmp['stage_4_actions']}")
    print(f"  K6. Earliest final stages: {cmp['earliest_final_stages']}")


PROBES = {
    "headline": headline,
    "three-days": three_days,
    "staged-reveal": staged_reveal,
    "vintage": vintage,
    "calendar": calendar,
    "independent-obs": independent_obs,
    "acceptance": acceptance,
    "oracle": oracle,
    "key-answers": key_answers,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print(__doc__)
        sys.exit(2)
    PROBES[sys.argv[1]]()
