"""Chapter 9 tests: the earnings exposure engine, scenario pairs, internal transfers, cancellation and the formal
model m(x) = NII_shock(x) - NII_base(x) (Rajesh Ranjan Mahapatra)."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from irr_walk import earnings as er

ROOT = Path(__file__).resolve().parents[1]
D9 = ROOT / "data" / "ch09"


@pytest.fixture(scope="module")
def book():
    return er.Book(D9)


@pytest.fixture(scope="module")
def up(book):
    return er.run_pair(book, "PAIR-PAR-UP-200")


def test_identity_pairs_are_exactly_zero_on_every_line(book):
    for p in ("PAIR-IDENTITY", "PAIR-IDENTITY-SHAPED"):
        r = er.run_pair(book, p)
        assert r["consolidation"]["delta"] == 0.0
        assert all(x["delta"] == 0.0 for x in r["rows"]) and all(sb["amount"] == ss["amount"] for x in r["rows"] for sb, ss in zip(x["seg_base"], x["seg_shock"]))


def test_pair_may_differ_only_in_its_scenario(book):
    with pytest.raises(er.EarningsError, match="may differ only in its scenario"):
        er.run_pair(book, "PAIR-MIXED-PARAMS")


def test_headline_figures(book, up):
    assert round(up["consolidation"]["delta"], 2) == 14696.11
    assert round(er.run_pair(book, "PAIR-PAR-DN-200")["consolidation"]["delta"], 2) == -14886.30
    assert round(er.run_pair(book, "PAIR-TWIST-STEEP")["consolidation"]["delta"], 2) == -2087.20


def test_fixed_lines_never_move(up):
    fixed = [x for x in up["rows"] if x["line_id"] in ("LN-0002:CLIENT", "LN-0003:CLIENT", "HG-0001:HEDGE:FIX", "DP-0004:CLIENT", "LN-0001:CLIENT")]
    assert len(fixed) == 5 and all(x["delta"] == 0.0 for x in fixed)


def test_known_fixing_period_does_not_move(up):
    ln5 = next(x for x in up["rows"] if x["line_id"] == "LN-0005:CLIENT")
    assert ln5["seg_base"][0]["amount"] == ln5["seg_shock"][0]["amount"] and ln5["first_change"].isoformat() == "2027-04-29"


def test_internal_transfers_cancel_at_group_and_unit_margin_is_spread_less_premium(up):
    c = up["consolidation"]
    assert set(c["states"].values()) == {"cancelled"} and abs(c["internal_delta"]) < 1e-9
    com = sum(x["delta"] for x in up["rows"] if x["unit"] == "COMMERCIAL")
    assert abs(com) < 1e-9


def test_unit_deltas_sum_to_group(up):
    units = {}
    for x in up["rows"]:
        units[x["unit"]] = units.get(x["unit"], 0.0) + x["delta"]
    assert abs(sum(units.values()) - up["consolidation"]["delta"]) < 1e-6
    assert round(units["RETAIL"], 2) == 23358.94 and round(units["TREASURY"], 2) == -8662.82


def test_solo_perimeter_leaves_transfers_outside(book):
    r = er.run_pair(book, "PAIR-PAR-UP-200", perimeter=["RETAIL", "COMMERCIAL"])
    assert "NON-CANCELLING" not in r["consolidation"]["states"].values() and "outside" in r["consolidation"]["states"].values()


def test_daycount_mismatch_breaks_cancellation():
    r = er.run_pair(er.Book(D9, "ftp_variant_act360.json"), "PAIR-PAR-UP-200")
    assert len(r["consolidation"]["broken"]) == 54
    assert round(sum(b["net_base"] for b in r["consolidation"]["broken"]), 2) == 480.47


def test_blind_treasury_breaks_cancellation_only_under_shock():
    r = er.run_pair(er.Book(D9, "ftp_variant_blind.json"), "PAIR-PAR-UP-200")
    assert all(abs(b["net_base"]) < 1e-9 for b in r["consolidation"]["broken"])
    assert round(sum(b["net_delta"] for b in r["consolidation"]["broken"]), 2) == 17167.70


def test_unknown_perimeter_and_pair_refused(book):
    with pytest.raises(er.EarningsError):
        er.run_pair(book, "PAIR-PAR-UP-200", perimeter=["NOWHERE"])
    with pytest.raises(er.EarningsError):
        er.run_pair(book, "PAIR-NONE")


def test_curve_after_positions_is_infeasible(book):
    with pytest.raises(er.EarningsError, match="infeasible state"):
        er.run_pair(book, "PAIR-PAR-UP-200", as_of="2027-01-28", curve_id="CRV-XTS-20270129")


def test_chain_telescopes_in_every_feasible_order(book):
    totals = set()
    for order in ("PCM", "PMC", "MPC"):
        c = er.chain(book, order)
        assert abs(sum(s["contribution"] for s in c["steps"]) - (c["m_end"] - c["m0"])) < 1e-9
        totals.add(round(c["m_end"], 6))
    assert len(totals) == 1
    for order in ("CPM", "CMP", "MCP"):
        with pytest.raises(er.EarningsError):
            er.chain(book, order)


def test_missing_model_transition_is_the_residual(book):
    ext = er.m_of(book, book.policy["chain"]["x1"], "PAIR-PAR-UP-200")
    c = er.chain(book, "PC")
    assert round(ext - c["m_end"], 2) == -4144.74


def test_monthly_profile_sums_to_the_total(up):
    assert abs(sum(p[4] for p in er.monthly_profile(up)) - up["consolidation"]["delta"]) < 1e-6


def test_gap_items_approximate_but_do_not_equal_the_engine(book, up):
    g = er.gap_table(book, up, 200)
    tot = sum(x["approx"] for x in g)
    assert abs(tot - up["consolidation"]["delta"]) > 100 and abs(tot - up["consolidation"]["delta"]) < 1000


def test_beta_replacement_reverses_the_twist_sign_between_0_4_and_0_6(book):
    a = er.run_pair(book, "PAIR-TWIST-STEEP", beta=0.4)["consolidation"]["delta"]
    b = er.run_pair(book, "PAIR-TWIST-STEEP", beta=0.6)["consolidation"]["delta"]
    s1 = er.run_pair(book, "PAIR-SHORT-UP-100", beta=0.6)["consolidation"]["delta"]
    s2 = er.run_pair(book, "PAIR-SHORT-UP-100", beta=0.7)["consolidation"]["delta"]
    assert a < 0 < b and s2 < 0 < s1


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch09_oracle.py"), "--check"], capture_output=True, text=True)
    assert p.returncode == 0 and "CH09 ORACLE CHECK: PASS" in p.stdout


def test_cli_exit_codes():
    run = lambda *a: subprocess.run([sys.executable, "-m", "irr_walk", "earnings", str(D9), *a], capture_output=True, text=True,
                                    env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert run("--pair", "PAIR-IDENTITY").returncode == 0 and "every line exactly zero" in run("--pair", "PAIR-IDENTITY").stdout
    assert run("--pair", "PAIR-MIXED-PARAMS").returncode == 2
    assert run("--ftp", "ftp_variant_act360.json").returncode == 2


def test_every_lab_probe_is_registered():
    spec = importlib.util.spec_from_file_location("ch09lab", ROOT / "labs" / "ch09_earnings.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert set(m.PROBES) >= {"identical", "cancel", "formal", "residual", "buckets", "key-answers"}


def test_zero_shift_round_trip_differs_in_last_bits_which_is_why_both_legs_share_the_shift(book):
    from irr_walk import curves as cv
    shifted = book.curve("CRV-XTS-20270129", "SCN-BASE")
    unshifted = cv.build(book.quotes, "CRV-XTS-20270129", book.cal)
    diffs = [abs(a[3] - b[3]) for a, b in zip(shifted.pillars, unshifted.pillars)]
    assert 0.0 < max(diffs) < 1e-15
