"""Chapter 13 tests: counterfactual reruns (Rajesh Ranjan Mahapatra)."""
import json
import shutil
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path

import pytest

from irr_walk import bridge as br
from irr_walk import counterfactual as cf

ROOT = Path(__file__).resolve().parents[1]
D13 = ROOT / "data" / "ch13"
ENV = {"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}


@pytest.fixture(scope="module")
def cb():
    return cf.CfBook(D13)


def cli(*args, folder=D13):
    p = subprocess.run([sys.executable, "-m", "irr_walk", "counterfactual", str(folder), *args], capture_output=True, text=True, env=ENV, cwd=ROOT)
    return p.returncode, p.stdout + p.stderr


def test_closing_value_matches_chapter12_less_basis(cb):
    b12 = br.Book(ROOT / "data" / "ch12")
    full = cb.value(cb.closing)
    proj = cb.value(dict(cb.closing, CURVES=cb.closing["CURVES"] + "#S1"))
    assert proj == b12.value(b12.closing)
    assert full != proj and br.money(full) == "4,300,481.74"


def test_opening_unchanged_by_schema_one(cb):
    b12 = br.Book(ROOT / "data" / "ch12")
    assert cb.value(cb.opening) == b12.value(b12.opening)


def test_reader_one_refuses_schema_two(cb):
    with pytest.raises(cf.HybridError):
        cb.value(dict(cb.opening, CURVES=cb.closing["CURVES"]))


def test_reader_two_reads_both_schemas(cb):
    assert cb.value(dict(cb.closing, CURVES=cb.opening["CURVES"])) > 0


def test_mixed_curve_refused(cb):
    with pytest.raises(cf.HybridError):
        cf.apply_swap(cb.closing, "CURVES", "CRV-XTS-20270128+CRV-XTS-20270129")


def test_non_factor_slot_cannot_be_swapped(cb):
    with pytest.raises(cf.CounterfactualError):
        cf.apply_swap(cb.closing, "CODE", "x")


def test_swap_changes_only_the_swapped_slot(cb):
    for slot, to in (("POSITIONS", "2027-01-28"), ("CURVES", cb.opening["CURVES"]), ("FX", cb.opening["FX"]), ("ASSUMPTIONS", 1), ("METHOD", 1)):
        if slot == "METHOD":
            continue    # method 1 cannot read the closing curve; covered by the adapter test
        bm, cm, chk = cf.rerun_swap(cb, cb.closing, slot, to)
        assert chk["ok"] and chk["changed"] == [slot], slot


def test_method_swap_back_is_refused(cb):
    with pytest.raises(cf.HybridError):
        cf.rerun_swap(cb, cb.closing, "METHOD", 1)


def test_adapter_declared_and_checked(cb):
    bm, cm, chk = cf.rerun_swap(cb, cb.opening, "CURVES", cb.closing["CURVES"], adapter=True)
    assert chk["ok"] and chk["changed"] == ["CURVES", "ADAPTER"] and "ADAPTER" in cm["slots"]


def test_two_slot_change_fails_acceptance(cb):
    bm = cb.manifest("A", "b", cb.closing)
    cm = cb.manifest("B", "c", dict(cb.closing, CURVES=cb.opening["CURVES"], FX=cb.opening["FX"]))
    chk = cf.compare(bm, cm, "CURVES")
    assert not chk["ok"] and chk["unexpected"] == ["FX"]


def test_unchanged_run_is_not_a_swap(cb):
    bm = cb.manifest("A", "b", cb.closing)
    assert not cf.compare(bm, bm, "CURVES")["ok"]


def test_compatible_bridge_closes_exactly(cb):
    r = cf.compatible_bridge(cb)
    assert r["residual"] == 0 and r["lines"][-1][0].startswith("UNIDENTIFIED-001") and r["lines"][-1][1] != 0
    assert br.money(r["lines"][-1][1]) == "-1,528.57"


def test_unidentified_depends_on_state(cb):
    a = cf.forbidden_truth(cb) - cb.value(dict(cb.opening, CURVES=cb.closing["CURVES"] + "#S1"))
    b = cb.value(cb.closing) - cb.value(dict(cb.closing, CURVES=cb.closing["CURVES"] + "#S1"))
    assert a != b and a < 0 and b < 0


def test_canonical_hash_ignores_format_not_content():
    assert cf.sha(cf.canon_rows([["a", "0.8135"]])) == cf.sha(cf.canon_rows([["a", "0.81350"]]))
    assert cf.sha(cf.canon_rows([["a", "0.8135"]])) != cf.sha(cf.canon_rows([["a", "0.8136"]]))
    assert cf.sha(cf.canon_rows([["a", "1"], ["b", "2"]])) == cf.sha(cf.canon_rows([["b", "2"], ["a", "1"]]))


def test_manifest_verify_detects_edit_and_ignores_reformat(tmp_path):
    shutil.copytree(ROOT / "data", tmp_path / "data")
    d = tmp_path / "data" / "ch13"
    mf = tmp_path / "m.json"
    assert cli("--write", str(mf), "--from", "closing", folder=d)[0] == 0
    fx = tmp_path / "data" / "ch12" / "fx.csv"
    orig = fx.read_bytes()
    fx.write_bytes(orig.replace(b"\n", b"\r\n").replace(b"0.8135", b"0.81350"))
    assert cli("--verify", str(mf), folder=d)[0] == 0
    fx.write_bytes(orig.replace(b"0.8135", b"0.8136"))
    rc, out = cli("--verify", str(mf), folder=d)
    assert rc == 2 and "MISMATCH FX" in out and "MISMATCH POSITIONS" not in out
    fx.write_bytes(orig)
    assert cli("--verify", str(mf), folder=d)[0] == 0


def test_beta_register_swap():
    out, diff = cf.beta_rerun(D13)
    assert diff == ["BETA"] and round(out[1]["ev_sens"], 2) == -11930.37 and round(out[2]["ev_sens"], 2) == -26822.00


def test_lineage_cutoff_gate():
    rc, out = cli("--lineage-cutoff", "2027-01-29T10:15:00")
    assert rc == 2 and "LN-0102" in out
    assert cli("--lineage-cutoff", "2027-01-29T12:00:00")[0] == 0


def test_cli_swap_and_rejections():
    assert cli("--swap", "CURVES=CRV-XTS-20270128", "--from", "closing")[0] == 0
    rc, out = cli("--swap", "CURVES=CRV-XTS-20270129", "--from", "opening")
    assert rc == 2 and "REJECTED" in out and "basis_bp" in out
    assert cli("--swap", "CURVES=CRV-XTS-20270129", "--from", "opening", "--adapter")[0] == 0
    assert cli("--bridge")[0] == 0


def test_oracle_check():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "derive_ch13_oracle.py"), "--check"], capture_output=True, text=True, cwd=ROOT, env=ENV)
    assert p.returncode == 0 and "CH13 ORACLE CHECK: PASS" in p.stdout


@pytest.mark.parametrize("probe", ["observed", "swap-back", "hybrid-mix", "hybrid-reader", "adapter", "bridge", "bridge-reordered", "truth", "slots", "acceptance", "two-slots",
                                   "baseline", "beta", "cutoff", "mismatch", "reformat", "repair", "manifest-file", "key-answers"])
def test_labs_run(probe):
    p = subprocess.run([sys.executable, str(ROOT / "labs" / "ch13_counterfactual.py"), probe], capture_output=True, text=True, cwd=ROOT, env=ENV)
    assert p.returncode == 0 and "Traceback" not in p.stdout + p.stderr and p.stdout.strip()
