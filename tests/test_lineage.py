"""Chapter 11 tests: snapshot lineage, joins, successor handling and the comparable-population reconciliation
(Rajesh Ranjan Mahapatra)."""
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

from irr_walk import lineage as ln

ROOT = Path(__file__).resolve().parents[1]
D11 = ROOT / "data" / "ch11"


@pytest.fixture(scope="module")
def bk():
    return ln.Book(D11)


@pytest.fixture(scope="module")
def km():
    return ln.load_keymap(D11 / "key_map.csv")


def test_main_pair_counts_and_zero_residual(bk):
    res = ln.classify(bk, "2027-01-28", "2027-01-29")
    counts = {}
    for x in res["lines"]:
        counts[x["class"]] = counts.get(x["class"], 0) + 1
    assert counts == {"CONTINUING": 10, "INCEPTION": 3, "MERGED": 2, "REMOVED": 1, "RUNOFF": 2, "SPLIT": 1, "SUCCEEDED": 1}
    rec = ln.reconcile(res)
    assert all(v["ok"] for v in rec.values())
    assert rec["asset"]["opening"] == D("4827709.39") and rec["asset"]["closing"] == D("5005709.39")
    assert rec["asset"]["parts"]["inceptions"] == D("545000.00")


def test_sunday_maturity_needs_the_calendar_roll(bk):
    bk.adjusted_maturity = False
    try:
        res = ln.classify(bk, "2027-01-28", "2027-01-29")
        assert [x["key"] for x in res["lines"] if x["class"] == "UNEXPLAINED"] == ["DP-0003"]
        assert not ln.reconcile(res)["liability"]["ok"] or ln.reconcile(res)["liability"]["parts"]["unexplained exits"] == D("-800000.00")
    finally:
        bk.adjusted_maturity = True


def test_inner_join_hides_inception_and_runoff(bk):
    res = ln.classify(bk, "2027-01-28", "2027-01-29")
    iv = ln.inner_join_view(res)
    assert iv["keys"] == 6
    assert iv["movement"] == D("-2000.00")
    assert iv["closing"] - iv["opening"] == D("178000.00")


def test_full_join_keeps_entrants_and_leavers(bk):
    p, c = ln.snapshot(bk, "2027-01-28"), ln.snapshot(bk, "2027-01-29")
    rows = ln.join(p, c, "full")
    assert len(rows) == 24
    assert sum(1 for r in rows if r["prior"] is None) == 7 and sum(1 for r in rows if r["current"] is None) == 7
    assert len(ln.join(p, c, "inner")) == 10


def test_duplicate_key_in_a_snapshot_is_refused(bk):
    p = ln.snapshot(bk, "2027-01-28")
    with pytest.raises(ln.LineageError):
        ln.join(p + [p[0]], p, "full")


def test_successor_split_conserves_balance(bk):
    res = ln.classify(bk, "2027-01-28", "2027-01-29")
    sp = next(x for x in res["lines"] if x["class"] == "SPLIT")
    assert sp["key"] == "LN-0102" and sp["current"] == sp["prior"] and sp["children"] == ["LN-0202A", "LN-0202B"]


def test_merge_allocates_child_across_parents(bk):
    res = ln.classify(bk, "2027-01-28", "2027-01-29")
    m = [x for x in res["lines"] if x["class"] == "MERGED"]
    assert {x["key"] for x in m} == {"LN-0103", "LN-0104"}
    assert sum(x["current"] for x in m) == next(r for r in res["current"] if r["key"] == "LN-0203")["balance"]


def test_refinance_with_new_money_is_a_succession_movement(bk):
    res = ln.classify(bk, "2027-01-28", "2027-01-29")
    r = next(x for x in res["lines"] if x["key"] == "LN-0101")
    assert r["class"] == "SUCCEEDED" and r["current"] - r["prior"] == D("10000.00")


def test_rollover_pair(bk):
    res = ln.classify(bk, "2027-01-14", "2027-01-15")
    assert [x["key"] for x in res["lines"] if x["class"] == "SUCCEEDED"] == ["DP-0001"]
    assert all(v["ok"] for v in ln.reconcile(res).values())


def test_transfer_removal_pair(bk):
    res = ln.classify(bk, "2027-01-19", "2027-01-21")
    assert ln.reconcile(res)["asset"]["parts"]["removals"] == D("-300000.00")


def test_migration_requires_a_key_map(bk):
    with pytest.raises(ln.LineageError, match="no key map"):
        ln.classify(bk, "2027-01-29", "2027-02-01")


def test_migration_with_map_reconciles(bk, km):
    res = ln.classify(bk, "2027-01-29", "2027-02-01", km)
    rec = ln.reconcile(res)
    assert all(v["ok"] for v in rec.values())
    assert [x["key"] for x in res["lines"] if x["class"] == "RUNOFF"] == ["LN-0001"]


def test_key_map_with_conflict_is_refused():
    with pytest.raises(ln.LineageError, match="LN-0003 maps to both"):
        ln.load_keymap(D11 / "key_map_duplicate.csv")


def test_exact_duplicate_row_is_logged_not_applied(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("old_key,new_key,effective_date\nA,PK-1,2027-02-01\nA,PK-1,2027-02-01\n")
    m = ln.load_keymap(f)
    assert m["forward"] == {"A": "PK-1"} and len(m["log"]) == 1


def test_two_old_keys_to_one_new_key_refused(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("old_key,new_key,effective_date\nA,PK-1,x\nB,PK-1,x\n")
    with pytest.raises(ln.LineageError, match="both map"):
        ln.load_keymap(f)


def test_naive_join_through_dirty_map_inflates_balance(bk):
    rows = ln.snapshot(bk, "2027-02-01")
    import csv
    mrows = list(csv.DictReader(open(D11 / "key_map_duplicate.csv")))
    n, tot = ln.fan_out_join(None, rows, mrows)
    assert n == 19 and abs(tot - 9888373.08) < 0.01


def test_prior_date_must_precede(bk):
    with pytest.raises(ln.LineageError):
        ln.classify(bk, "2027-01-29", "2027-01-28")


def _cli(*a):
    return subprocess.run([sys.executable, "-m", "irr_walk", "lineage", str(D11), *a], capture_output=True, text=True,
                          env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})


def test_cli_main_exits_zero():
    r = _cli()
    assert r.returncode == 0 and "residual     0.00 OK" in r.stdout


def test_cli_unexplained_exit_is_two():
    r = _cli("--unadjusted-maturity")
    assert r.returncode == 2 and "DP-0003" in r.stdout


def test_cli_rejects_pair_crossing_migration_without_map():
    r = _cli("--pair", "migration")
    assert r.returncode == 2 and "REJECTED" in r.stdout


def test_cli_rejects_dirty_map():
    r = _cli("--pair", "migration", "--keymap", str(D11 / "key_map_duplicate.csv"))
    assert r.returncode == 2


def test_oracle_check_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch11_oracle.py"), "--check"], capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and "PASS" in r.stdout


def test_feed_b_keeps_the_rolled_deposit(bk):
    import csv
    b = ln.Book(D11)
    b.feed = {r["position_id"]: D(r["balance"]) for r in csv.DictReader(open(ROOT / "data" / "ch06" / "closing_balances_feed_b.csv"))}
    res = ln.classify(b, "2027-01-28", "2027-01-29")
    assert next(x for x in res["lines"] if x["key"] == "DP-0003")["class"] == "CONTINUING"
    rec = ln.reconcile(res)
    assert all(v["ok"] for v in rec.values()) and rec["liability"]["closing"] == D("2908500.00")


def test_double_exit_is_rejected(bk):
    from irr_walk import cash_flows as cf
    b = ln.Book(D11)
    b.events6 = cf.load_events(ROOT / "data" / "ch06" / "events_double_exit.csv", b.pf)
    with pytest.raises(ln.LineageError, match="double exit"):
        ln.classify(b, "2027-01-17", "2027-01-19")


def test_removing_a_successor_row_creates_a_hole_and_new_facilities():
    b = ln.Book(D11)
    b.successors = [r for r in b.successors if r["old_key"] != "LN-0102"]
    res = ln.classify(b, "2027-01-28", "2027-01-29")
    assert [x["key"] for x in res["lines"] if x["class"] == "UNEXPLAINED"] == ["LN-0102"]
    assert {"LN-0202A", "LN-0202B"} <= {x["key"] for x in res["lines"] if x["class"] == "INCEPTION"}


def test_born_after_migration_key_is_an_inception(bk, km):
    res = ln.classify(bk, "2027-01-29", "2027-02-01", km)
    assert [x["key"] for x in res["lines"] if x["class"] == "INCEPTION"] == ["PK-2401"]
    assert any("born after the migration" in m for m in res["log"])


def test_reconciliation_proves_completeness_not_accuracy():
    b = ln.Book(D11)
    b.extras = [dict(e, balance=("250001.00" if e["key"] == "LN-0201" else e["balance"])) for e in b.extras]
    rec = ln.reconcile(ln.classify(b, "2027-01-28", "2027-01-29"))
    assert rec["asset"]["ok"] and rec["asset"]["parts"]["succession movement"] == D("1.00")
