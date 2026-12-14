"""Chapter 16 tests: robust baselines (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import json
import random
import subprocess
import sys
from datetime import date
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import baselines as bl

ROOT = Path(__file__).resolve().parents[1]
D16 = ROOT / "data" / "ch16"
B = bl.Baseline(D16)
D = date.fromisoformat
OR = json.loads((D16 / "oracle.json").read_text())


def test_median_odd_even_and_empty():
    assert bl.median([F(3), F(1), F(2)]) == 2
    assert bl.median([F(4), F(1), F(3), F(2)]) == F(5, 2)
    with pytest.raises(bl.BaselineError):
        bl.median([])


def test_mad_by_hand():
    xs = [F(v) for v in (-1200, -800, -500, -300, 100, 400, 25000)]
    assert bl.median(xs) == -300
    assert bl.mad(xs) == 500


@pytest.mark.parametrize("seed", range(5))
def test_median_and_mad_match_brute_force(seed):
    rng = random.Random(seed)
    xs = [F(rng.randint(-10000, 10000), 100) for _ in range(rng.randint(1, 41))]
    s = sorted(xs)
    n = len(s)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    assert bl.median(xs) == med
    dev = sorted(abs(x - med) for x in xs)
    assert bl.mad(xs) == (dev[n // 2] if n % 2 else (dev[n // 2 - 1] + dev[n // 2]) / 2)


def test_median_is_translation_and_scale_equivariant():
    xs = [F(v) for v in (5, -2, 7, 1, 1, 9)]
    assert bl.median([3 * x + 10 for x in xs]) == 3 * bl.median(xs) + 10
    assert bl.mad([3 * x + 10 for x in xs]) == 3 * bl.mad(xs)


def test_comparables_are_strictly_prior():
    for s, dd in (("MTG-FIXED", "2027-01-20"), ("DEP-SIGHT", "2027-01-29"), ("SME-LOAN", "2026-11-20")):
        comp = B.comparables(s, D(dd))
        assert comp and all(c["date"] < D(dd) for c in comp)
        assert len(comp) <= B.pol["window"]


def test_score_does_not_depend_on_future_rows():
    s, dd = "MTG-FIXED", D("2027-01-20")
    before = B.score(s, dd)["z"]
    b2 = bl.Baseline(D16)
    b2.by_seg[s] = [r if r["date"] <= dd else dict(r, x=F(10 ** 7)) for r in b2.by_seg[s]]
    assert b2.score(s, dd)["z"] == before


def test_seasonal_segment_uses_month_end_class_only():
    comp = B.comparables("DEP-SIGHT", D("2027-01-29"))
    assert comp and all(c["month_end"] for c in comp)
    comp = B.comparables("DEP-SIGHT", D("2027-01-28"))
    assert not any(c["month_end"] for c in comp)


def test_non_seasonal_segment_pools_classes():
    comp = B.comparables("MTG-FIXED", D("2027-01-29"))
    assert any(not c["month_end"] for c in comp)


def test_break_excludes_older_closes_and_marks_after_break():
    comp = B.comparables("DEP-TERM", D("2026-11-05"))
    assert all(c["date"] >= D("2026-11-02") for c in comp)
    r = B.score("DEP-TERM", D("2026-11-05"))
    assert r["status"] == "AFTER-BREAK" and r["z"] is None
    assert B.score("DEP-TERM", D("2026-11-05"), ignore_breaks=True)["status"] == "OK"


def test_new_product_is_not_scored_and_never_infinite():
    for r0 in B.by_seg["MTG-GREEN"]:
        r = B.score("MTG-GREEN", r0["date"])
        assert r["status"] == "NEW-PRODUCT" and r["z"] is None


def test_zero_dispersion_floor_and_naive_infinity():
    r = B.score("BOND-HTM", D("2027-01-13"), floors=False)
    assert r["z"] == "inf" and r["status"] == "ZERO-DISPERSION"
    r = B.score("BOND-HTM", D("2027-01-13"))
    assert r["scale"] == 500 and r["z"] == F(350, 500) and not r["robust_alert"]


def test_floor_never_lowers_scale():
    for s in B.by_seg:
        for r0 in B.by_seg[s][-15:]:
            a = B.score(s, r0["date"])
            b = B.score(s, r0["date"], floors=False)
            if isinstance(a["scale"], F) and isinstance(b["scale"], F):
                assert a["scale"] >= b["scale"]


def test_sparse_segment_lookback():
    assert B.score("SME-LOAN", D("2026-11-20"), lookback=28)["status"] == "INSUFFICIENT"
    assert B.score("SME-LOAN", D("2026-11-20"))["n"] == 20


def test_acceptance_rare_signal_and_seasonal_change():
    a = B.score("MTG-FIXED", D("2027-01-20"))
    b = B.score("DEP-SIGHT", D("2027-01-29"))
    assert a["robust_alert"] and not a["fixed_alert"] and a["incident"]
    assert b["fixed_alert"] and not b["robust_alert"] and not b["incident"]
    assert OR["acceptance"]["rare_correct"]["robust_alert"] and not OR["acceptance"]["seasonal"]["robust_alert"]


def test_pooled_window_flags_the_seasonal_change():
    assert B.score("DEP-SIGHT", D("2027-01-29"), pooled=True)["robust_alert"]


def test_calibration_table_matches_oracle():
    cal = B.calibrate()
    for z, t in cal["z"]:
        assert [t["tp"], t["fp"], t["fn"]] == OR["calibration"]["z" + z]
    for m, t in cal["materiality"]:
        assert [t["tp"], t["fp"], t["fn"]] == OR["calibration"]["x" + m]
    assert cal["n"] == OR["calibration"]["segment_days"]


def test_calibration_is_monotone_in_threshold():
    cal = B.calibrate()
    al = [t["alerts"] for _, t in cal["z"]]
    assert al == sorted(al, reverse=True)
    al = [t["alerts"] for _, t in cal["materiality"]]
    assert al == sorted(al, reverse=True)


def test_incident_scores_match_oracle():
    for iid, v in OR["incidents"].items():
        r = B.score(v["segment"], D(v["date"]))
        assert f"{float(r['z']):.6f}" == v["z"] if isinstance(r["z"], F) else r["z"] == v["z"]


def test_the_blind_spot_is_real():
    for s, dd in (("MTG-FIXED", "2026-12-15"), ("DEP-TERM", "2027-02-01")):
        r = B.score(s, D(dd))
        assert r["incident"] and not r["robust_alert"] and not r["fixed_alert"]


def test_duplicate_close_is_rejected(tmp_path):
    for f in ("policy.json", "segments.csv", "breaks.csv", "incidents.csv"):
        (tmp_path / f).write_text((D16 / f).read_text())
    rows = (D16 / "history.csv").read_text().splitlines()
    (tmp_path / "history.csv").write_text("\n".join(rows + [rows[1]]) + "\n")
    with pytest.raises(bl.BaselineError):
        bl.Baseline(tmp_path)


def test_masking_robust_window_barely_moves():
    a = B.score("DEP-SIGHT", D("2026-10-15"))
    b = B.score("DEP-SIGHT", D("2026-10-15"), exclude_incidents=True)
    assert abs(a["scale"] - b["scale"]) < F(200)


def run(*args):
    env = {"PYTHONPATH": str(ROOT / "src")}
    return subprocess.run([sys.executable, "-m", "irr_walk", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def test_cli_rejects_unknown_segment():
    p = run("baselines", "data/ch16", "--score", "NOPE@2027-01-20")
    assert p.returncode == 2 and "REJECTED" in p.stdout


def test_cli_chart():
    p = run("baselines", "data/ch16", "--calibrate")
    assert p.returncode == 0 and "alert calibration chart" in p.stdout


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch16_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH16 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["fixed", "lookahead", "by-hand", "scale", "windows", "masking", "zero", "floors", "seasonal",
                                   "season-test", "sparse", "break", "new-product", "acceptance", "chart", "choose", "blind",
                                   "retail", "key-answers"])
def test_lab_probe_runs(probe):
    p = subprocess.run([sys.executable, "labs/ch16_baselines.py", probe], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")},
                       capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.strip() and "Traceback" not in p.stderr


def test_fixtures_regenerate_identically(tmp_path):
    before = {f: (D16 / f).read_bytes() for f in ("history.csv", "segments.csv", "breaks.csv", "incidents.csv")}
    subprocess.run([sys.executable, "tools/make_ch16_fixtures.py"], cwd=ROOT, check=True, capture_output=True)
    after = {f: (D16 / f).read_bytes() for f in before}
    assert before == after
