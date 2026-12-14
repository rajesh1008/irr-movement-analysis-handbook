"""Chapter 15 tests: aggregation traps (Rajesh Ranjan Mahapatra)."""
import json
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import aggregation as ag
from irr_walk import bridge as br
from irr_walk import interactions as ix
from irr_walk import routing as rt

ROOT = Path(__file__).resolve().parents[1]
D15 = ROOT / "data" / "ch15"
ENV = {"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}


@pytest.fixture(scope="module")
def A():
    return ag.Agg(D15)


def cli(*args):
    p = subprocess.run([sys.executable, "-m", "irr_walk", "aggregation", str(D15), *args], capture_output=True, text=True, env=ENV, cwd=ROOT)
    return p.returncode, p.stdout + p.stderr


def test_every_chapter10_position_is_mapped(A):
    assert set(A.matrix()["SCN-PAR-UP-200"]) <= set(A.emap)


def test_group_ties_to_positions_in_every_scenario(A):
    assert all(x == 0 for x in A.tie().values())
    assert all(x == 0 for x in A.tie(0.10).values())


def test_group_figures_and_entity_figures(A):
    be = A.by_entity()
    g = A.group(be)
    assert br.money(g["SCN-PAR-UP-200"]) == "-11,930.38" and br.money(g["SCN-PAR-DN-200"]) == "5,012.59"
    assert br.money(be["BANK-NORTH"]["SCN-PAR-DN-200"]) == "-17,049.76"
    assert br.money(be["BANK-SOUTH"]["SCN-PAR-DN-200"]) == "22,062.35"


def test_worst_of_sums_against_sum_of_worsts(A):
    w = A.worst()
    assert w["group_worst"][0] == "SCN-PAR-UP-200"
    assert w["entity_worst"]["BANK-NORTH"][0] == "SCN-PAR-DN-200" and w["entity_worst"]["BANK-SOUTH"][0] == "SCN-PAR-UP-200"
    assert br.money(w["sum_of_worsts"]) == "-37,221.21" and w["group_worst"][1] > w["sum_of_worsts"]
    assert all(w["sum_of_worsts"] != v for v in w["group"].values())


def test_scenario_switch_changes_headline_with_south_untouched(A):
    r = A.switch(A.pol["beta_what_if"])
    assert r["headline_changed"] and r["changed_entities"] == ["BANK-NORTH"]
    assert r["after"]["group_worst"][0] == "SCN-SHORT-UP-100" and r["before"]["by_entity"]["BANK-SOUTH"] == r["after"]["by_entity"]["BANK-SOUTH"]
    assert br.money(r["after"]["group_worst"][1]) == "-7,591.27"


def test_only_one_position_changes_with_beta(A):
    m0, m1 = A.matrix(), A.matrix(A.pol["beta_what_if"])
    assert sorted({k for s in A.scen for k in m0[s] if m0[s][k] != m1[s][k]}) == ["DP-0002"]


def test_offsets_found_only_where_net_is_below_trigger(A):
    assert [(p[0], p[2]) for p in A.offsets("SCN-PAR-DN-200")["pairs"]] == [("BANK-NORTH", "BANK-SOUTH")]
    for s in ("SCN-PAR-UP-200", "SCN-TWIST-STEEP", "SCN-SHORT-UP-100"):
        assert A.offsets(s)["pairs"] == []
    o = A.offsets("SCN-PAR-DN-200")
    assert not o["group_alert"] and o["local_cases"] == ["BANK-NORTH", "BANK-SOUTH"]


def test_drill_ties_to_entity_and_group(A):
    d = A.drill("SCN-PAR-DN-200")
    be = A.by_entity()
    for e in A.entities:
        assert sum((v for _, v in d[e]), F(0)) == be[e]["SCN-PAR-DN-200"]
    assert d["BANK-NORTH"][0][0] == "DP-0002"


def test_bridge_by_entity_ties_to_raw_ledger(A):
    b = A.bridge_by_entity()
    assert all(v == 0 for v in b["ties"].values())
    assert sum(b["steps"].values(), F(0)) == b["closing"] - b["opening"]


def test_positions_step_by_class_and_entity_sum(A):
    out = A.positions_by_class_entity()
    tot = sum((v for row in out.values() for v in row.values()), F(0))
    assert br.money(tot) == "187,211.33"
    assert br.money(out["SUCCESSION"]["BANK-NORTH"]) == "-748,045.23" and br.money(out["SUCCESSION"]["BANK-SOUTH"]) == "762,117.23"


def test_display_rounding_trap(A):
    r = A.rounding("SCN-PAR-DN-200", places=1)
    assert r["difference"] == F(1, 10)
    assert A.rounding("SCN-PAR-DN-200", places=0)["difference"] == 0


def test_rounded_positions_differ_from_engine_total_by_a_cent(A):
    from irr_walk import value as vl
    r = vl.sensitivity(A.vbook, "SCN-PAR-UP-200", behavioural=True)
    cs = sum(A.matrix()["SCN-PAR-UP-200"].values(), F(0))
    assert br.money(cs) == "-11,930.38" and f"{r['ev_sens']:,.2f}" == "-11,930.37"


def test_mix_trap(A):
    g, (d0, d1, m, tb0, tb1) = A.mix_game()
    assert all(m[d1][e][1] > m[d0][e][1] for e in A.entities) and g.closing < g.opening
    sv = ix.average_orders(g)
    assert sum(sv.values(), F(0)) == g.total and sv["mix"] < 0


def test_transfer_keeps_group_and_changes_entities_and_hashes(A):
    emap = A.transfer("LN-0003", "BANK-SOUTH")
    be0, be1 = A.by_entity(), A.by_entity(emap=emap)
    assert A.group(be0) == A.group(be1) and be0["BANK-NORTH"] != be1["BANK-NORTH"]
    assert A.group_manifest()[0] != A.group_manifest(emap=emap)[0]
    with pytest.raises(ag.AggError):
        A.transfer("XX-1", "BANK-SOUTH")
    with pytest.raises(ag.AggError):
        A.transfer("LN-0003", "BANK-ELSEWHERE")


def test_manifest_reperformance(A):
    be = A.by_entity()
    s = "SCN-PAR-DN-200"
    fig = {e: be[e][s] for e in A.entities}
    assert A.reperform(A.group(be)[s], s, fig)["ok"]
    assert not A.reperform(A.group(be)[s], s, {"BANK-NORTH": fig["BANK-NORTH"]})["ok"]
    assert [e for e in A.entities if A.entity_manifest(e, A.pol["beta_what_if"])[0] != A.entity_manifest(e)[0]] == ["BANK-NORTH"]


def test_hidden_case_two_investigations_one_bridge(A):
    packet = json.loads((ROOT / "data" / "hidden_case" / "author_case_packet.json").read_text())
    for flag in (False, True):
        s = rt.route_movements(packet["group_id"], packet["local_moves"], packet["local_trigger"], packet["group_trigger"], flag)
        assert len(s["local_investigations"]) == 2 and {c["group_bridge_ref"] for c in s["local_investigations"]} == {"GB-GRP"}
    assert A.route_day("D02", True)["group_bridge"]["alert_status"] == "suppressed"


def test_boundary_rule(A):
    assert len(A.route_day("D10")["local_investigations"]) == 2
    assert len(A.route_day("D08")["local_investigations"]) == 0


@pytest.mark.parametrize("policy,exp", [("group-only", (3, 4, 1, 4)), ("local-only", (6, 1, 0, 9)), ("two-level", (6, 1, 1, 13)), ("group-suppressed", (6, 1, 0, 9))])
def test_policy_scores(A, policy, exp):
    r = A.score(policy)
    assert (r["caught"], r["missed"], r["false_alarms"], r["cases"]) == exp


def test_unknown_policy_and_cli_rejections(A):
    with pytest.raises(ag.AggError):
        A.score("nope")
    assert cli("--transfer", "XX-1:BANK-SOUTH")[0] == 2
    assert cli("--route", "D99")[0] == 2
    assert cli("--matrix")[0] == 0 and cli("--worst")[0] == 0 and cli("--tie")[0] == 0 and cli("--bridge")[0] == 0


def test_oracle_check_passes():
    p = subprocess.run([sys.executable, "tools/derive_ch15_oracle.py", "--check"], capture_output=True, text=True, env=ENV, cwd=ROOT)
    assert p.returncode == 0 and "CH15 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["flat", "entities", "worst", "nonadditive", "switch", "heat", "offsets", "bridge", "lineage", "rounding", "mix", "transfer",
                                   "manifests", "motionless", "hidden", "replay", "scoring", "boundary", "suppress", "capacity", "key-answers"])
def test_lab_probes_run(probe):
    p = subprocess.run([sys.executable, "labs/ch15_aggregation.py", probe], capture_output=True, text=True, env=ENV, cwd=ROOT)
    assert p.returncode == 0 and "Traceback" not in p.stderr and p.stdout.strip()


def _variant(tmp_path, edit):
    import shutil
    shutil.copytree(ROOT / "data", tmp_path / "data", ignore=shutil.ignore_patterns("hidden_case"))
    f = tmp_path / "data" / "ch15" / "entities.csv"
    f.write_text(edit(f.read_text(encoding="utf-8")), encoding="utf-8")
    return tmp_path / "data" / "ch15"


def test_mapping_rejects_duplicate_unknown_entity_and_missing_key(tmp_path):
    d = _variant(tmp_path / "a", lambda t: t + "LN-0001,BANK-SOUTH\n")
    with pytest.raises(ag.AggError, match="appears twice"):
        ag.Agg(d)
    d = _variant(tmp_path / "b", lambda t: t.replace("BANK-NORTH", "BANK-WEST", 1))
    with pytest.raises(ag.AggError, match="not an entity"):
        ag.Agg(d)
    d = _variant(tmp_path / "c", lambda t: "\n".join(l for l in t.splitlines() if not l.startswith("DP-0002")) + "\n")
    with pytest.raises(ag.AggError, match="no entity"):
        ag.Agg(d).by_entity()


def test_pair_disappears_when_either_trigger_moves(A):
    assert A.offsets("SCN-PAR-DN-200", group="4000")["pairs"] == []
    assert A.offsets("SCN-PAR-DN-200", local="20000")["pairs"] == []
    rc, out = cli("--offsets", "SCN-PAR-DN-200", "--group-trigger", "4000")
    assert rc == 0 and "no offsetting pair" in out and "group alert True" in out
