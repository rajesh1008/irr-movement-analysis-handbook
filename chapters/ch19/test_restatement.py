"""Chapter 19 tests: data revision and restatement (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra)."""
import csv
import json
import shutil
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import restatement as rs

ROOT = Path(__file__).resolve().parents[1]
D19 = ROOT / "data" / "ch19"
L = rs.Ledger(D19)
LATE = rs.Ledger(D19, "packs_late.csv", "values_late.csv", "decisions_late.csv")
OR = json.loads((D19 / "oracle.json").read_text())


def variant(tmp_path, edit_rows=None, edit_values=None, base="packs.csv"):
    for f in ("consumers.csv", "policy.json", "decisions.csv"):
        shutil.copy(D19 / f, tmp_path / f)
    rows = list(csv.DictReader(open(D19 / base)))
    if edit_rows:
        edit_rows(rows)
    with open(tmp_path / "packs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    vals = list(csv.DictReader(open(D19 / "values.csv")))
    if edit_values:
        edit_values(vals)
    with open(tmp_path / "values.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(vals[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(vals)
    return rs.Ledger(tmp_path)


def test_committed_ledgers_validate_clean():
    assert L.validate() == [] and LATE.validate() == []


def test_hashes_match_and_originals_are_immutable():
    for v in L.order:
        assert L.content_hash(v) == L.rows[v]["content_hash"]


def test_editing_an_original_is_detected_twice(tmp_path):
    e = variant(tmp_path, edit_values=lambda vals: [r.update(closing=str(F(r["closing"]) + 1)) for r in vals if r["version_id"] == "F-0202v1" and r["segment"] == "DEP-SIGHT"])
    codes = {c for c, _ in e.validate()}
    assert {"HASH-MISMATCH", "WALK-IDENTITY"} <= codes


def test_heads_follow_the_clock():
    assert [h["version_id"] for h in L.heads("PACK-2027-02-03", at="2027-02-03T15:00:00")] == ["F-0203v1"]
    assert [h["version_id"] for h in L.heads("PACK-2027-02-03")] == ["F-0203v2"]
    with pytest.raises(rs.RestatementError):
        L.head("PACK-2027-02-03", at="2027-02-01T00:00:00")


def test_missing_edge_gives_two_heads_and_an_ambiguity():
    m = rs.Ledger(D19, "packs_missing_edge.csv")
    assert [c for c, _ in m.validate()] == ["MULTIPLE-HEADS"]
    with pytest.raises(rs.AmbiguousHead):
        m.entitled("SUPERVISORY-RETURN", "PACK-2027-02-03")
    assert m.entitled("FINANCE-LEDGER", "PACK-2027-02-03")[0]["version_id"] == "F-0203v1"


def test_suggested_repair_restores_a_single_head_and_leaves_content_alone(tmp_path):
    m = rs.Ledger(D19, "packs_missing_edge.csv")
    sug = m.suggest_edges()
    assert sug == [("F-0203v2", "F-0203v1")]
    e = variant(tmp_path, base="packs_missing_edge.csv", edit_rows=lambda rows: [r.update(supersedes=o) for r in rows for n, o in sug if r["version_id"] == n])
    assert e.validate() == [] and all(e.content_hash(v) == L.content_hash(v) for v in L.order)


def test_parallel_perimeters_are_not_a_fault():
    p = rs.Ledger(D19, "packs_parallel.csv", "values_parallel.csv")
    assert p.validate() == [] and p.suggest_edges() == []


def test_supersedes_must_name_the_previous_version_of_the_same_pack(tmp_path):
    e = variant(tmp_path, edit_rows=lambda rows: [r.update(supersedes="F-0203v1") for r in rows if r["version_id"] == "F-0202v2"])
    assert "BAD-SUPERSEDES" in {c for c, _ in e.validate()}


def test_availability_before_production_is_rejected(tmp_path):
    e = variant(tmp_path, edit_rows=lambda rows: [r.update(available_from="2027-02-03T18:00:00") for r in rows if r["version_id"] == "F-0202v2"])
    assert "TIME-ORDER" in {c for c, _ in e.validate()}


def test_opening_from_the_future_is_rejected(tmp_path):
    e = variant(tmp_path, edit_rows=lambda rows: [r.update(produced_at="2027-02-04T09:00:00", available_from="2027-02-04T09:00:00", opens_from="F-0203v2") for r in rows if r["version_id"] == "F-0204v1"] and
                [r.update(produced_at="2027-02-03T18:00:00", available_from="2027-02-03T18:00:00") for r in rows if r["version_id"] == "F-0204v1"])
    assert "OPENS-FROM-FUTURE" in {c for c, _ in e.validate()}


def test_duplicate_version_row_is_refused(tmp_path):
    with pytest.raises(rs.RestatementError):
        variant(tmp_path, edit_rows=lambda rows: rows.append(dict(rows[0])))


def test_entitlements_of_the_five_rules():
    e = lambda c, p="PACK-2027-02-03": [x["version_id"] for x in L.entitled(c, p)]
    assert e("ALCO") == ["F-0203v1"] and e("MODEL-BACKTEST") == ["F-0203v1"] and e("SUPERVISORY-RETURN") == ["F-0203v2"]
    assert e("INTERNAL-AUDIT") == ["F-0203v1", "F-0203v2"] and e("FINANCE-LEDGER") == ["F-0203v1"]
    with pytest.raises(rs.RestatementError):
        L.entitled("NOBODY", "PACK-2027-02-03")


def test_latest_depends_on_the_time_asked():
    assert L.entitled("SUPERVISORY-RETURN", "PACK-2027-02-03", "2027-02-03T16:00:00")[0]["version_id"] == "F-0203v1"
    assert L.entitled("SUPERVISORY-RETURN", "PACK-2027-02-03", "2027-02-03T19:00:00")[0]["version_id"] == "F-0203v2"


def test_prompt_propagation_stops_at_the_next_pack():
    p = L.propagate("F-0202v1")
    assert [x["business_date"] for x in p] == ["2027-02-02", "2027-02-03"]


def test_late_propagation_runs_to_the_anchor():
    p = LATE.propagate("F-0202v1")
    assert [x["kind"] for x in p] == ["ROOT", "ROLLED", "ROLLED", "ANCHORED"]


def test_walk_effects_telescope_over_the_late_range():
    eff = LATE.restatements()[0]["effects"]
    assert sum((e["d_movement"] for e in eff), F(0)) == 0
    assert [e["d_movement"] for e in eff][1:3] == [0, 0] and eff[0]["d_movement"] == -eff[-1]["d_movement"] != 0


def test_prompt_range_does_not_telescope():
    eff = L.restatements()[0]["effects"]
    assert sum((e["d_movement"] for e in eff), F(0)) == F("-106600")


def test_predicted_propagation_equals_actual_versions_issued():
    for led in (L, LATE):
        rest = led.restatements()[0]
        assert [p["business_date"] for p in rest["predicted"]] == [e["business_date"] for e in rest["effects"]]


def test_notifications_name_only_the_consumers_entitled_to_something_newer():
    n = {(x["consumer"], x["pack_id"]): x["must_be_told"] for x in L.notify()}
    assert n[("SUPERVISORY-RETURN", "PACK-2027-02-02")] and not n[("ALCO", "PACK-2027-02-03")]
    assert [list(x) for x in sorted([a, b] for (a, b), v in n.items() if v and a == "SUPERVISORY-RETURN")] == OR["prompt"]["must_resubmit"]


def test_clock_level_changes_but_movement_does_not():
    e1, e2 = L.explanation("F-0203v1"), L.explanation("F-0203v2")
    assert e2["closing"] - e1["closing"] == F("106600") and e1["movement"] == e2["movement"] and e1["by_segment"] == e2["by_segment"]


def test_print_both_carries_dates_and_hashes():
    rows = L.print_both("PACK-2027-02-03")
    assert len(rows) == 2 and all(r["available"] and r["hash"] for r in rows) and rows[0]["available"] < rows[1]["available"]


def test_late_ledger_has_no_identical_content_pairs():
    h = [LATE.content_hash(v) for v in LATE.order]
    assert len(set(h)) == len(h)


def test_output_is_deterministic():
    a = [(r["id"], [e["new"] for e in r["effects"]]) for r in L.restatements()]
    assert a == [(r["id"], [e["new"] for e in r["effects"]]) for r in rs.Ledger(D19).restatements()]


def run(*args):
    return subprocess.run([sys.executable, "-m", "irr_walk", *args], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)


def test_cli_commands_and_rejections():
    assert run("restatement", "data/ch19", "--validate", "--ledger", "--notify").returncode == 0
    assert run("restatement", "data/ch19", "--packs", "packs_missing_edge.csv", "--validate").returncode == 2
    assert run("restatement", "data/ch19", "--entitled", "NOBODY", "PACK-2027-02-03").returncode == 2
    assert run("restatement", "data/ch19", "--packs", "packs_missing_edge.csv", "--entitled", "SUPERVISORY-RETURN", "PACK-2027-02-03").returncode == 2


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch19_oracle.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "CH19 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["morning", "immutable", "graph", "heads", "validate", "consumers", "matrix", "opening", "propagate", "anchors", "effects",
                                   "telescope", "both", "ledger", "notify", "clock", "repair", "oracle", "research", "practicum", "key-answers"])
def test_lab_probe_runs(probe):
    p = subprocess.run([sys.executable, "labs/ch19_restatement.py", probe], cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.strip()


def _variant_full(tmp_path, edit_rows=None, edit_values=None, edit_decisions=None, edit_consumers=None):
    shutil.copy(D19 / "policy.json", tmp_path / "policy.json")
    for fname, editor in (("packs.csv", edit_rows), ("values.csv", edit_values), ("decisions.csv", edit_decisions), ("consumers.csv", edit_consumers)):
        rows = list(csv.DictReader(open(D19 / fname)))
        if editor:
            editor(rows)
        with open(tmp_path / fname, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return rs.Ledger(tmp_path)


def test_regression_conflicting_duplicate_value_rejected_not_silent(tmp_path):
    """Inserting an earlier conflicting value for the same (version_id, segment) must raise DUPLICATE-VALUE and keep first-seen."""
    def dup(vals):
        first = dict(vals[0], closing="9999999.00")
        vals.insert(0, first)
    e = _variant_full(tmp_path, edit_values=dup)
    codes = {c for c, _ in e.validate()}
    assert "DUPLICATE-VALUE" in codes


def test_regression_missing_and_extra_segment_no_keyerror(tmp_path):
    """Removing BOND-HTM from parent F-0201v1 must report MISSING-SEGMENT and INCOMPLETE-PARENT instead of crashing with KeyError."""
    e = _variant_full(tmp_path, edit_values=lambda vals: vals[:] and [vals.remove(r) for r in list(vals) if r["version_id"] == "F-0201v1" and r["segment"] == "BOND-HTM"])
    findings = e.validate()
    codes = {c for c, _ in findings}
    assert "MISSING-SEGMENT" in codes and "INCOMPLETE-PARENT" in codes
    assert any("F-0201v1" in m and "BOND-HTM" in m for c, m in findings if c == "MISSING-SEGMENT")

    # Extra segment
    tmp2 = tmp_path / "extra"
    tmp2.mkdir()
    e2 = _variant_full(tmp2, edit_values=lambda vals: vals.append({"version_id": "F-0202v1", "segment": "DERIV-SWAP", "closing": "100.00", "movement": "10.00"}))
    assert "EXTRA-SEGMENT" in {c for c, _ in e2.validate()}


def test_regression_orphan_value_for_unknown_version(tmp_path):
    """Appending values for F-UNKNOWN must be caught by bidirectional version-to-values validation."""
    e = _variant_full(tmp_path, edit_values=lambda vals: vals.append({"version_id": "F-UNKNOWN", "segment": "BOND-HTM", "closing": "100.00", "movement": "0.00"}))
    findings = e.validate()
    assert any(c == "ORPHAN-VALUE" and "F-UNKNOWN" in m for c, m in findings)


def test_regression_duplicate_consumer_rejected(tmp_path):
    e = _variant_full(tmp_path, edit_consumers=lambda rows: rows.append(dict(rows[0], rule="LATEST")))
    assert "DUPLICATE-CONSUMER" in {c for c, _ in e.validate()}


def test_regression_decision_controls_future_repeated_perimeter_breach(tmp_path):
    # 1. Impossible future decision: 2 Feb committee using version first available on 3 Feb
    d1 = tmp_path / "future"
    d1.mkdir()
    e1 = _variant_full(d1, edit_decisions=lambda ds: [d.update(version_used="F-0202v2") for d in ds if d["decision_id"] == "DEC-001"])
    assert "DECISION-FUTURE-VERSION" in {c for c, _ in e1.validate()}

    # 2. Repeated committee decision on same pack/perimeter
    d2 = tmp_path / "repeat"
    d2.mkdir()
    e2 = _variant_full(d2, edit_decisions=lambda ds: ds.append(dict(ds[0], decision_id="DEC-001-DUP", decision_time="2027-02-02T17:00:00", recorded_at="2027-02-02T17:05:00")))
    assert "REPEATED-DECISION" in {c for c, _ in e2.validate()}

    # 3. Out-of-scope perimeter
    d3 = tmp_path / "perim"
    d3.mkdir()
    e3 = _variant_full(d3, edit_decisions=lambda ds: [d.update(perimeter="SUB-NORTH") for d in ds if d["decision_id"] == "DEC-001"])
    assert "DECISION-OUT-OF-PERIMETER" in {c for c, _ in e3.validate()}

    # 4. Breach: using superseded F-0202v1 AFTER F-0202v2 was already available remains flagged even when later head exists
    d4 = tmp_path / "breach"
    d4.mkdir()
    e4 = _variant_full(d4, edit_decisions=lambda ds: [d.update(decision_time="2027-02-03T19:00:00", recorded_at="2027-02-03T19:05:00", version_used="F-0202v1") for d in ds if d["decision_id"] == "DEC-003"])
    assert "DECISION-BREACH" in {c for c, _ in e4.validate()}
    notif = [n for n in e4.notify() if n["decision_id"] == "DEC-003"]
    assert notif and notif[0]["breached_at_decision"] is True and notif[0]["must_be_told"] is True


def test_regression_valid_historical_use_and_availability_boundary():
    """Valid historical use of F-0202v1 before F-0202v2 availability produces zero findings; boundary at 18:30:00 is exact."""
    assert L.validate() == []
    # Before, exactly at, and just after correction F-0202v2 availability (2027-02-03T18:30:00)
    assert L.entitled("SUPERVISORY-RETURN", "PACK-2027-02-02", at="2027-02-03T18:29:59", historical=True)[0]["version_id"] == "F-0202v1"
    assert L.entitled("SUPERVISORY-RETURN", "PACK-2027-02-02", at="2027-02-03T18:30:00", historical=True)[0]["version_id"] == "F-0202v2"
    assert L.entitled("SUPERVISORY-RETURN", "PACK-2027-02-02", at="2027-02-03T18:30:01", historical=True)[0]["version_id"] == "F-0202v2"
    # Strictly historical view on 3 Feb 16:00 must NOT leak 4 Feb or 9 Feb committee decisions or original packs
    with pytest.raises(rs.RestatementError):
        L.entitled("ALCO", "PACK-2027-02-04", at="2027-02-03T16:00:00", historical=True)
    with pytest.raises(rs.RestatementError):
        L.entitled("MODEL-BACKTEST", "PACK-2027-02-09", at="2027-02-03T16:00:00", historical=True)
    # Retrospective view preserves the hindsight lookup explicitly
    assert L.entitled("ALCO", "PACK-2027-02-04", at="2027-02-03T16:00:00", historical=False)[0]["version_id"] == "F-0204v1"
