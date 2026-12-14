#!/usr/bin/env python3
"""Chapter 13 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch13_counterfactual.py {observed,swap-back,hybrid-mix,hybrid-reader,adapter,bridge,truth,slots,
       acceptance,two-slots,baseline,beta,cutoff,mismatch,reformat,repair,manifest-file,key-answers}
Reads data/ch13 and data/ch12. Synthetic.
"""
import io
import json
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from fractions import Fraction as F
from pathlib import Path

from irr_walk import bridge as br
from irr_walk import counterfactual as cf

ROOT = Path(__file__).resolve().parents[1]
D13 = ROOT / "data" / "ch13"
D12 = ROOT / "data" / "ch12"
CB = cf.CfBook(D13)
M = br.money
S = br.signed
SLOTS = CB.cfg13["slots"]


def run(args, label=None):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cf.main([str(D13)] + args)
    print("$ irr_walk counterfactual data/ch13 " + " ".join(args) + f"   -> exit {rc}")
    print(buf.getvalue().rstrip())
    return rc


def observed():
    run(["--manifest", "opening"])
    run(["--manifest", "closing"])


def swap_back():
    run(["--swap", "CURVES=CRV-XTS-20270128", "--from", "closing"])


def hybrid_mix():
    run(["--swap", "CURVES=CRV-XTS-20270128+CRV-XTS-20270129", "--from", "closing"])


def hybrid_reader():
    run(["--swap", "CURVES=CRV-XTS-20270129", "--from", "opening"])


def adapter():
    run(["--swap", "CURVES=CRV-XTS-20270129", "--from", "opening", "--adapter"])


def bridge():
    run(["--bridge"])


def bridge_reordered():
    run(["--bridge", "--order", "METHOD,ASSUMPTIONS,FX,CURVES,POSITIONS"])


def truth():
    st = dict(CB.opening, CURVES=CB.closing["CURVES"])
    proj = CB.value(dict(CB.opening, CURVES=CB.closing["CURVES"] + "#S1"))
    full = cf.forbidden_truth(CB)
    print(f"opening state, closing curve: reader 1 on the schema 1 projection {M(proj)}; the same logic on the full curve (teaching environment only) {M(full)}")
    print(f"basis effect measured in the opening state {S(full - proj)}; measured in the closing state {S(CB.value(CB.closing) - CB.value(dict(CB.closing, CURVES=CB.closing['CURVES'] + '#S1')))}")


def slots():
    base = CB.opening
    print(f"{'swap from opening':<34}{'slots that differ':<26}{'unexpected':<12}{'effect on value':>18}")
    for slot, to in (("POSITIONS", CB.closing["POSITIONS"]), ("CURVES", CB.closing["CURVES"]), ("FX", CB.closing["FX"]), ("ASSUMPTIONS", 2), ("METHOD", 2)):
        bm, cm, chk = cf.rerun_swap(CB, base, slot, to, adapter=True)
        eff = F(cm["value_exact"].split("/")[0]) / F(cm["value_exact"].split("/")[1]) - F(bm["value_exact"].split("/")[0]) / F(bm["value_exact"].split("/")[1])
        print(f"{slot + ' = ' + str(to):<34}{', '.join(chk['changed']):<26}{', '.join(chk['unexpected']) or 'none':<12}{S(eff, 18)}")


def acceptance():
    bm, cm, chk = cf.rerun_swap(CB, CB.closing, "CURVES", CB.opening["CURVES"], base_id="CLOSING")
    print(f"{'slot':<13}{'baseline':<26}{'rerun':<26}{'hash equal'}")
    for s in SLOTS:
        a, b = bm["slots"][s], cm["slots"][s]
        print(f"{s:<13}{a['id'][:24]:<26}{b['id'][:24]:<26}{'yes' if a['sha256'] == b['sha256'] else 'NO  ' + a['sha256'][:8] + ' -> ' + b['sha256'][:8]}")
    print(f"changed {chk['changed']}; unexpected {chk['unexpected']}; acceptance {'PASS' if chk['ok'] else 'FAIL'}")


def two_slots():
    s = dict(CB.closing, CURVES=CB.opening["CURVES"], FX=CB.opening["FX"])
    bm = CB.manifest("CLOSING", "baseline", CB.closing)
    cm = CB.manifest("CLOSING+CURVES", "curve swap, but the FX slot also moved", s)
    chk = cf.compare(bm, cm, "CURVES")
    print(f"slots that differ: {chk['changed']}; unexpected: {chk['unexpected']}; acceptance {'PASS' if chk['ok'] else 'FAIL'}")
    print(f"value with the curve alone swapped {M(CB.value(dict(CB.closing, CURVES=CB.opening['CURVES'])))}; with FX also swapped {M(CB.value(s))}")


def baseline():
    for label, base in (("opening", CB.opening), ("closing", CB.closing)):
        a = CB.value(base)
        if label == "opening":
            b = CB.value(dict(base, CURVES=CB.closing["CURVES"] + "#S1"))
        else:
            b = CB.value(dict(base, CURVES=CB.opening["CURVES"]))
        print(f"curve intervention from the {label} baseline: {M(a)} -> {M(b)}; effect {S(b - a)}")
    e0 = CB.value(dict(CB.opening, CURVES=CB.closing["CURVES"] + "#S1")) - CB.value(CB.opening)
    e1 = CB.value(CB.closing) - CB.value(dict(CB.closing, CURVES=CB.opening["CURVES"]))
    print(f"Both read as the effect of moving the curve from the opening to the closing version: opening baseline {S(e0)}, closing baseline {S(e1)}; the two differ by {S(e1 - e0)}.")


def beta():
    run(["--register-beta"])


def cutoff():
    run(["--lineage-cutoff", "2027-01-29T10:15:00"])
    run(["--lineage-cutoff", "2027-01-29T12:00:00"])


def _tmp():
    d = Path(tempfile.mkdtemp(prefix="cf13_"))
    shutil.copytree(ROOT / "data", d / "data")
    return d


def mismatch():
    d = _tmp()
    mf = d / "closing.manifest.json"
    cf.main([str(d / "data" / "ch13"), "--write", str(mf), "--from", "closing"])
    print("manifest written from the files as they stand; every slot verifies:")
    run_in(d, ["--verify", str(mf)])
    fx = d / "data" / "ch12" / "fx.csv"
    fx.write_text(fx.read_text().replace("0.8135", "0.8136"), encoding="utf-8")
    print("-- someone edits the closing rate in fx.csv from 0.8135 to 0.8136 --")
    rc = run_in(d, ["--verify", str(mf)])
    a, b = cf.diff_rows(D12 / "fx.csv", fx)
    print("rows only in the original file:", [list(x)[:5] for x in a])
    print("rows only in the edited file:  ", [list(x)[:5] for x in b])
    bad = cf.CfBook(d / "data" / "ch13", fx_path=fx)
    print(f"closing value from the edited file {M(bad.value(bad.closing))}; from the recorded file {M(CB.value(CB.closing))}; the unnoticed edit would have moved the headline by {S(bad.value(bad.closing) - CB.value(CB.closing))}")
    return d, mf


def run_in(d, args):
    buf = io.StringIO()
    # the temporary copy keeps ch12 beside ch13, which is where CfBook looks
    with redirect_stdout(buf):
        rc = cf.main([str(d / "data" / "ch13")] + args)
    print("$ irr_walk counterfactual <copy>/ch13 " + " ".join(a if not a.startswith("/") else "<copy>/" + Path(a).name for a in args) + f"   -> exit {rc}")
    print(buf.getvalue().rstrip())
    return rc


def reformat():
    d = _tmp()
    mf = d / "closing.manifest.json"
    cf.main([str(d / "data" / "ch13"), "--write", str(mf), "--from", "closing"])
    fx = d / "data" / "ch12" / "fx.csv"
    raw = fx.read_bytes()
    fx.write_bytes(raw.replace(b"\n", b"\r\n").replace(b"0.8135", b"0.81350") + b"\r\n")
    print("-- the file is saved by a spreadsheet: CRLF line endings, 0.81350 for 0.8135, a trailing blank line --")
    print(f"raw sha256 before {cf.raw_sha(D12 / 'fx.csv')[:16]}, after {cf.raw_sha(fx)[:16]}")
    run_in(d, ["--verify", str(mf)])


def repair():
    d, mf = mismatch()
    fx = d / "data" / "ch12" / "fx.csv"
    shutil.copy(D12 / "fx.csv", fx)
    print("-- the original file is restored from version control, and the check is run again --")
    rc = run_in(d, ["--verify", str(mf)])
    run_in(d, ["--swap", "CURVES=CRV-XTS-20270128", "--from", "closing"])
    return rc


def manifest_file():
    d = _tmp()
    mf = d / "opening.manifest.json"
    cf.main([str(d / "data" / "ch13"), "--write", str(mf), "--from", "opening"])
    m = json.loads(mf.read_text())
    print(f"keys: {', '.join(m)}; slots: {', '.join(m['slots'])}; value_exact {m['value_exact'][:30]}...")
    print(f"bytes in the manifest file: {len(mf.read_bytes())}")


def key_answers():
    bm, cm, chk = cf.rerun_swap(CB, CB.closing, "CURVES", CB.opening["CURVES"])
    print(f"swap-back: changed {chk['changed']}, value {bm['value']} -> {cm['value']}")
    r = cf.compatible_bridge(CB)
    print("bridge: " + "; ".join(f"{f} {S(d)}" for f, d in r["lines"]) + f"; residual {r['residual']}")
    out, diff = cf.beta_rerun(D13)
    print(f"beta: {out[1]['ev_sens']:+,.2f} -> {out[2]['ev_sens']:+,.2f}; differing slots {diff}")


PROBES = {"observed": observed, "swap-back": swap_back, "hybrid-mix": hybrid_mix, "hybrid-reader": hybrid_reader, "adapter": adapter, "bridge": bridge, "bridge-reordered": bridge_reordered,
          "truth": truth, "slots": slots, "acceptance": acceptance, "two-slots": two_slots, "baseline": baseline, "beta": beta, "cutoff": cutoff,
          "mismatch": lambda: mismatch() and None, "reformat": reformat, "repair": lambda: repair() and None, "manifest-file": manifest_file, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print("usage: ch13_counterfactual.py {" + ",".join(PROBES) + "}")
        raise SystemExit(2)
    PROBES[sys.argv[1]]()
