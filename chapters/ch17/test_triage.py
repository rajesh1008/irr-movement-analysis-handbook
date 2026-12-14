"""Chapter 17 tests: desk triage (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import json
import subprocess
import sys
from datetime import date
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import triage as tr

ROOT = Path(__file__).resolve().parents[1]
D17 = ROOT / "data" / "ch17"
T = tr.Triage(D17)
D = date.fromisoformat
DAY = D("2027-02-01")
OR = json.loads((D17 / "oracle.json").read_text())


def items(dd, **kw):
    return {i["segment"]: i for i in T.day(D(dd) if isinstance(dd, str) else dd, **kw)["items"]}


def test_large_explained_change_is_reviewed_not_escalated():
    it = items(DAY)["MTG-FIXED"]
    assert it["class"] == "EXPLAINED" and it["band"] == "LARGE" and it["priority"] == "P3" and it["route"] == "REVIEW"
    assert it["residual"] == F("-3200")


def test_acceptance_small_untrustworthy_movement_is_escalated():
    it = items(DAY)["DEP-TERM"]
    assert abs(it["z"]) < F("3.5") and it["band"] == "SMALL" and it["matrix_priority"] == "P4"
    assert it["priority"] == "P1" and it["route"] == "BLOCKED"
    assert set(it["failures"]["CRV-DEP"]) == {"STALE-SOURCE", "UNCHANGED-WHILE-REFERENCE-MOVED"}


def test_without_integrity_the_stale_item_is_merely_logged():
    assert items(DAY, use_integrity=False)["DEP-TERM"]["route"] == "LOG"


def test_one_escalation_per_failing_feed():
    dy = T.day(DAY)
    assert [e["source"] for e in dy["escalations"]] == ["CRV-DEP"]
    assert dy["escalations"][0]["items"] == ["DEP-TERM"]


def test_incomplete_feed_blocks_only_its_readers():
    it = items("2026-12-15")
    assert it["MTG-FIXED"]["route"] == "BLOCKED" and it["MTG-FIXED"]["failures"] == {"POS-MTG": ["INCOMPLETE-FEED"]}
    assert all(v["route"] != "BLOCKED" for k, v in it.items() if k != "MTG-FIXED")


def test_flat_day_is_not_stale():
    flat = [d for d in T.dates[1:] if T.src.get((d, "CRV-XTS")) and T.src[(d, "CRV-XTS")]["payload"] == T.src[(T.prev_date(d), "CRV-XTS")]["payload"]]
    assert flat and all(T.feed_checks(d, "CRV-XTS") == [] for d in flat)


def test_stale_timestamp_alone_is_hard():
    t = tr.Triage(D17, {"reference_move_pct": "1"})
    assert t.feed_checks(DAY, "CRV-DEP") == ["STALE-SOURCE"]


def test_missing_feed_is_hard():
    t = tr.Triage(D17)
    del t.src[(DAY, "POS-MTG")]
    it = {i["segment"]: i for i in t.day(DAY)["items"]}
    assert it["MTG-FIXED"]["failures"]["POS-MTG"] == ["MISSING-SOURCE"] and it["MTG-FIXED"]["route"] == "BLOCKED"


@pytest.mark.parametrize("x,band", [("0", "SMALL"), ("24999.99", "SMALL"), ("25000", "MEDIUM"), ("-99999.99", "MEDIUM"),
                                    ("100000", "LARGE"), ("-1250000", "LARGE")])
def test_bands_are_inclusive_lower_bounds(x, band):
    assert T.band(F(x)) == band


@pytest.mark.parametrize("exp,cls,pri", [("-1246800", "EXPLAINED", "P3"), ("-1240000", "EXPLAINED", "P3"),
                                         ("-1200000", "PARTIAL", "P2"), ("-900000", "PARTIAL", "P1")])
def test_event_tolerance(exp, cls, pri):
    t = tr.Triage(D17)
    t.events[(DAY, "MTG-FIXED")][0] = dict(t.events[(DAY, "MTG-FIXED")][0], expected=exp)
    it = t.item("MTG-FIXED", DAY)
    assert (it["class"], it["priority"]) == (cls, pri)


def test_matrix_monotone_in_band_for_each_class():
    order = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
    for cls, row in T.pol["matrix"].items():
        v = [order[row[b]] for b in ("SMALL", "MEDIUM", "LARGE")]
        assert v == sorted(v, reverse=True)


def test_hard_condition_dominates_every_matrix_cell():
    t = tr.Triage(D17)
    for cls in t.pol["matrix"]:
        for band in ("SMALL", "MEDIUM", "LARGE"):
            t.pol["matrix"][cls][band] = "P4"
    assert {i["segment"]: i for i in t.day(DAY)["items"]}["DEP-TERM"]["priority"] == "P1"


def test_items_agree_with_oracle():
    for day in ("2027-02-01", "2026-12-15"):
        for s, it in items(day).items():
            o = OR[day][s]
            assert (it["class"], it["band"], it["matrix_priority"], it["priority"], it["route"]) == \
                (o["class"], o["band"], o["matrix"], o["final"], o["route"])


def test_replay_agrees_with_oracle():
    for c, o in OR["replay"].items():
        r = T.replay(int(c))
        assert (len(r["caught"]), len(r["missed"]), r["minutes"], str(r["miss_cost"])) == (o["caught"], o["missed"], o["minutes"], o["miss_cost"])


def test_triage_catches_source_incidents_that_rankings_cannot():
    tri = T.replay(120, "triage")
    sco = T.replay(120, "score")
    assert len(tri["missed"]) == 0
    assert (D("2026-12-15"), "MTG-FIXED") in sco["missed"] and (DAY, "DEP-TERM") in sco["missed"]


def test_more_capacity_never_misses_more_for_triage():
    prev = None
    for c in T.pol["capacity_grid"]:
        m = len(T.replay(c)["missed"])
        if prev is not None and c >= 90:
            assert m <= prev
        prev = m


def test_log_chain_verifies_and_detects_edits():
    es = T.log_entries(DAY)
    ok, i, _ = tr.verify_log(es)
    assert ok
    bad = [dict(e) for e in es]
    bad[3]["route"] = "LOG"
    ok, i, _ = tr.verify_log(bad)
    assert not ok and i == 3
    bad[3]["hash"] = tr.chain_hash(bad[3]["prev"], bad[3])
    ok, i, _ = tr.verify_log(bad)
    assert not ok and i == 4


def test_log_entries_open_and_undecided():
    assert all(e["status"] == "OPEN" and e["decided_by"] is None for e in T.log_entries(DAY))


def test_unknown_override_rejected():
    with pytest.raises(tr.TriageError):
        tr.Triage(D17, {"nope": 1})


def run(*args):
    return subprocess.run([sys.executable, "-m", "irr_walk", *args], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")},
                          capture_output=True, text=True)


def test_cli_write_and_verify(tmp_path):
    p = tmp_path / "log.jsonl"
    assert run("triage", "data/ch17", "--log", "2027-02-01", "--write", str(p)).returncode == 0
    assert run("triage", "data/ch17", "--verify", str(p)).returncode == 0
    lines = p.read_text().splitlines()
    e = json.loads(lines[1])
    e["priority"] = "P1"
    lines[1] = json.dumps(e, sort_keys=True)
    p.write_text("\n".join(lines) + "\n")
    q = run("triage", "data/ch17", "--verify", str(p))
    assert q.returncode == 2 and "LOG BROKEN" in q.stdout


def test_cli_unknown_ranking_rejected():
    q = run("triage", "data/ch17", "--replay", "60", "--rank", "nope")
    assert q.returncode == 2 and "REJECTED" in q.stdout


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch17_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH17 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["morning", "bands", "classes", "matrix", "explained", "wrong-event", "feeds", "flat", "acceptance",
                                   "no-integrity", "escalations", "queue", "sweep", "rankings", "surge", "log", "tamper", "closure",
                                   "mutual", "key-answers", "practicum"])
def test_lab_probe_runs(probe):
    p = subprocess.run([sys.executable, "labs/ch17_triage.py", probe], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")},
                       capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.strip()


def test_escalation_sorts_before_every_item_even_p1():
    t = tr.Triage(D17)
    t.events[(DAY, "MTG-FIXED")][0] = dict(t.events[(DAY, "MTG-FIXED")][0], expected="-1000000.00")
    q, _ = t.queue(DAY)
    labels = [x[4] for x in q]
    assert labels[0] == "ESC CRV-DEP" and labels[1] == "P1 MTG-FIXED"


def test_lower_bands_do_not_lose_the_escalation_at_ninety_minutes():
    bands = [["SMALL", "0"], ["MEDIUM", "5000"], ["LARGE", "20000"]]
    r = tr.Triage(D17, {"bands": bands}).replay(90)
    assert (DAY, "DEP-TERM") in r["caught"] and not r["missed"]


def test_renewed_timestamp_with_old_payload_is_still_hard():
    t = tr.Triage(D17)
    t.src[(DAY, "CRV-DEP")] = dict(t.src[(DAY, "CRV-DEP")], as_of="2027-02-01T18:20:00")
    assert t.feed_checks(DAY, "CRV-DEP") == ["UNCHANGED-WHILE-REFERENCE-MOVED"]
    assert t.item("DEP-TERM", DAY)["route"] == "BLOCKED"


def test_partial_event_is_placed_by_residual():
    t = tr.Triage(D17)
    t.events[(DAY, "MTG-FIXED")][0] = dict(t.events[(DAY, "MTG-FIXED")][0], expected="-1000000.00")
    it = t.item("MTG-FIXED", DAY)
    assert it["class"] == "PARTIAL" and it["residual"] == F("-250000") and it["priority"] == "P1"
