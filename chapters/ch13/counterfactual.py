"""Chapter 13: counterfactual reruns (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A counterfactual rerun changes exactly one input of a recorded run and leaves every other input as it was. This module
makes "exactly one" checkable. Every run writes a manifest: for each input slot (positions, lineage tables, curve version,
exchange rate, assumption version, method version, valuation terms, code) the identifier of the version used and the
sha256 of its canonical rows. A swap is valid only if the manifests of the baseline and the rerun differ in the swapped
slot and in no other. The valuation is the Chapter 12 bridge model, extended with a curve schema: from schema 2 a curve
carries a basis_bp field that only the new model reader (METHOD version 2) can read. Asking the old reader (METHOD
version 1) to read a schema 2 curve is an impossible hybrid and is refused; a compatible rerun feeds it a schema 1
projection through a declared adapter, and what the old reader cannot see is recorded as an unidentified component.
"""
from __future__ import annotations

import csv
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path

from . import bridge as br
from . import lineage as ln

SRC = Path(__file__).resolve()


class CounterfactualError(ValueError):
    """The requested rerun is not a valid intervention."""


class HybridError(CounterfactualError):
    """The requested state mixes versions that no model can run together."""


def _csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def canon_rows(rows) -> str:
    """Canonical text: each row's fields joined by '|', numbers as exact fractions, rows sorted, LF endings."""
    out = []
    for r in rows:
        cells = []
        for c in r:
            c = str(c).strip()
            try:
                f = F(c)
                cells.append(f"{f.numerator}/{f.denominator}" if f.denominator != 1 else str(f.numerator))
            except (ValueError, ZeroDivisionError):
                cells.append(c)
        out.append("|".join(cells))
    return "\n".join(sorted(out)) + "\n"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def raw_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class CfBook(br.Book):
    def __init__(self, folder13, folder12=None, fx_path=None, lineage_cutoff=None):
        folder13 = Path(folder13)
        super().__init__(folder12 or folder13 / ".." / "ch12")
        self.f13 = folder13
        self.cfg13 = json.loads((folder13 / "policy.json").read_text(encoding="utf-8"))
        self.curve13 = _csv(folder13 / "curve_quotes.csv")
        self.fx_path = Path(fx_path) if fx_path else self.folder / "fx.csv"
        self.fx = {r["rate_id"]: br.fr(r["rate"]) for r in _csv(self.fx_path)}
        self.cutoff = lineage_cutoff
        if lineage_cutoff:
            self.lb.successors = [r for r in self.lb.successors if r["known_at"] <= lineage_cutoff]

    # ------------------------------------------------------------ curve versions with schemas
    def curve_rows_of(self, curve_id):
        base = curve_id.split("#")[0]
        rows = [r for r in self.curve13 if r["curve_id"] == base]
        if not rows:
            raise br.BridgeError(f"curve version {base} is not in the quote file")
        if curve_id.endswith("#S1"):
            rows = [dict(r, schema="1", basis_bp="") for r in rows]
        return rows

    def curve_schema(self, curve_id):
        return max(int(r["schema"]) for r in self.curve_rows_of(curve_id))

    def zero_curve(self, curve_id, reader=None):
        rows = self.curve_rows_of(curve_id)
        if reader is not None and self.curve_schema(curve_id) > self.cfg13["model_readers"][str(reader)]["schema_max"]:
            raise HybridError(f"model reader {reader} cannot read curve {curve_id}: schema {self.curve_schema(curve_id)} carries the field basis_bp that reader {reader} does not know")
        want = {1: "12M", 2: "2Y", 3: "3Y", 5: "5Y"}
        z = {}
        for y, t in want.items():
            q = [r for r in rows if r["tenor"] == t]
            if not q:
                raise br.BridgeError(f"{curve_id} has no {t} pillar")
            b = br.fr(q[0]["basis_bp"]) / 10000 if q[0].get("basis_bp") else F(0)
            z[y] = br.fr(q[0]["quote"]) / 100 + b
        z[4] = (z[3] + z[5]) / 2
        return z

    def state_rows(self, state):
        pop = self.population(state["POSITIONS"])
        curve = self.zero_curve(state["CURVES"], reader=state["METHOD"])
        fx = self.fx[state["FX"]]
        return {k: fx * self.value_position(k, b, curve, state["ASSUMPTIONS"], state["METHOD"]) for k, b in pop.items()}

    def input_dates(self, state):
        return super().input_dates(dict(state, CURVES=state["CURVES"].split("#")[0]))

    # ------------------------------------------------------------ slots and manifests
    def lineage_rows(self, d0, d1):
        cut = self.cutoff or f"{d1}T23:59:59"
        d0, d1 = ln._d(d0), ln._d(d1)
        succ = [r for r in self.lb.successors if d0 < ln._d(r["effective_date"]) <= d1 and r["known_at"] <= cut]
        evs = [r for r in self.lb.events if d0 < ln._d(r["effective_date"]) <= d1]
        return [[r["old_key"], r["new_key"], r["relation"], r["effective_date"], r["known_at"]] for r in succ] + \
               [["EVENT", r["key"], r["effective_date"]] for r in evs]

    def slot_text(self, slot, state):
        if slot == "POSITIONS":
            return canon_rows([[k, str(v)] for k, v in self.population(state["POSITIONS"]).items()])
        if slot == "LINEAGE":
            d0, d1 = self.cfg["pair"]
            return canon_rows(self.lineage_rows(d0, d1))
        if slot == "CURVES":
            return canon_rows([[r["curve_id"].split("#")[0], r["tenor"], r["quote"], r["schema"], r["basis_bp"]] for r in self.curve_rows_of(state["CURVES"])])
        if slot == "FX":
            rows = [r for r in _csv(self.fx_path) if r["rate_id"] == state["FX"]]
            return canon_rows([[r["rate_id"], r["rate"], r["as_of"]] for r in rows])
        if slot == "ASSUMPTIONS":
            rows = [r for r in _csv(self.folder / "assumptions.csv") if int(r["version"]) == state["ASSUMPTIONS"]]
            return canon_rows([[r["param_id"], r["version"], r["cls"], r["cpr"], r["effective_from"]] for r in rows])
        if slot == "METHOD":
            rows = [r for r in _csv(self.folder / "methods.csv") if int(r["version"]) == state["METHOD"]]
            return canon_rows([[r["method_id"], r["version"], r["cls"], r["accrual_num"], r["accrual_den"]] for r in rows] + [["reader", state["METHOD"]]])
        if slot == "TERMS":
            return canon_rows([[r["key"], r["cls"], r["coupon"], r["years"]] for r in _csv(self.folder / "terms.csv")])
        if slot == "CODE":
            return (SRC.parent / "bridge.py").read_text(encoding="utf-8")
        raise CounterfactualError(f"unknown slot {slot}")

    def manifest(self, run_id, purpose, state, adapter=None):
        slots = {}
        for s in self.cfg13["slots"]:
            t = self.slot_text(s, state)
            ident = state.get(s) if s in state else {"LINEAGE": "successor+events known by " + (self.cutoff or "the end of the current date"), "TERMS": "terms.csv", "CODE": "bridge.py"}[s]
            slots[s] = {"id": str(ident), "sha256": sha(t)}
        if adapter:
            slots["ADAPTER"] = {"id": adapter, "sha256": sha(self.cfg13["adapter"]["rule"])}
        v = self.value(state)
        return {"run_id": run_id, "purpose": purpose, "hash_policy": "HP-1", "state": dict(state), "slots": slots,
                "value": br.money(v), "value_exact": f"{v.numerator}/{v.denominator}"}


def compare(base: dict, cf: dict, swapped: str, declared_adapter=False) -> dict:
    """The acceptance check: only the swapped slot may differ between two manifests (and an adapter declared for it may appear)."""
    changed, unexpected, missing = [], [], []
    for s, v in base["slots"].items():
        w = cf["slots"].get(s)
        if w is None:
            missing.append(s)
        elif w["sha256"] != v["sha256"]:
            changed.append(s)
    for s in cf["slots"]:
        if s not in base["slots"]:
            changed.append(s)
    for s in changed:
        if s == swapped or (s == "ADAPTER" and declared_adapter):
            continue
        unexpected.append(s)
    ok = swapped in changed and not unexpected and not missing
    return {"ok": ok, "changed": changed, "unexpected": unexpected, "missing": missing, "swapped_changed": swapped in changed}


def apply_swap(state, slot, to):
    if slot not in ("POSITIONS", "CURVES", "FX", "ASSUMPTIONS", "METHOD"):
        raise CounterfactualError(f"{slot} is not a factor that can be swapped; slots outside the five are held fixed")
    if "+" in str(to):
        raise HybridError(f"{to} is not a published version: a curve assembled from tenors of two versions has no identifier, no known-at time and no file hash")
    s = dict(state)
    s[slot] = int(to) if slot in ("ASSUMPTIONS", "METHOD") else to
    return s


def rerun_swap(cb: CfBook, base_state, slot, to, adapter=False, base_id="BASE"):
    """Rerun with one slot swapped. With adapter=True a curve the reader cannot read is projected to schema 1 and the
    projection is declared in the manifest."""
    s = apply_swap(base_state, slot, to)
    used = None
    if slot == "CURVES" and adapter and cb.curve_schema(s["CURVES"]) > cb.cfg13["model_readers"][str(s["METHOD"])]["schema_max"]:
        s["CURVES"] = s["CURVES"] + "#S1"
        used = cb.cfg13["adapter"]["id"]
    cb.zero_curve(s["CURVES"], reader=s["METHOD"])     # raises HybridError if the reader cannot read it
    bm = cb.manifest(base_id, "baseline", base_state)
    cm = cb.manifest(f"{base_id}+{slot}", f"swap {slot} to {to}", s, adapter=used)
    return bm, cm, compare(bm, cm, slot, declared_adapter=bool(used))


def compatible_bridge(cb: CfBook, order=None):
    """The Chapter 12 order with every step run by a reader that can read its inputs, and the field the old reader cannot
    see recorded as its own unidentified line."""
    order = list(order or cb.factors)
    if sorted(order) != sorted(cb.factors):
        raise CounterfactualError("the order must name each of the five factors once")
    cur = dict(cb.opening)
    v_prev = cb.value(cur)
    v0 = v_prev
    lines = []
    for f in order:
        to = cb.closing[f]
        if f == "CURVES":
            to = cb.closing["CURVES"] + "#S1"          # the opening reader (METHOD 1) is still in force, so it gets the projection
        cur = cb.with_factor(cur, f, to)
        v = cb.value(cur)
        lines.append((f, v - v_prev))
        v_prev = v
    # the new reader now holds METHOD 2 and the projected curve; releasing the field itself is the last, entangled step
    full = dict(cur, CURVES=cb.closing["CURVES"])
    v_full = cb.value(full)
    lines.append(("UNIDENTIFIED-001 basis_bp", v_full - v_prev))
    return {"opening": v0, "lines": lines, "closing": v_full, "residual": (v_full - v0) - sum((d for _, d in lines), F(0)), "projected_closing": v_prev}


def forbidden_truth(cb: CfBook):
    """Teaching environment only: what the old reader would have reported on the full curve, if it could read it. It is
    computed by letting the reader-2 curve into a reader-1 state, which a production system cannot do."""
    st = dict(cb.opening, CURVES=cb.closing["CURVES"])
    pop = cb.population(st["POSITIONS"])
    curve = CfBook.zero_curve(cb, st["CURVES"], reader=None)
    fx = cb.fx[st["FX"]]
    return fx * sum((cb.value_position(k, b, curve, st["ASSUMPTIONS"], st["METHOD"]) for k, b in pop.items()), F(0))


def diff_rows(path_a, path_b):
    """Row-level differences between two CSV files, after parsing (so line endings and blank-line noise do not show)."""
    a, b = _csv(path_a), _csv(path_b)
    ka, kb = {tuple(r.values()) for r in a}, {tuple(r.values()) for r in b}
    return sorted(ka - kb), sorted(kb - ka)


def hash_pair(path_a, path_b, canon_cols=None):
    """Raw-byte and canonical-row hashes of two files side by side."""
    out = {}
    for name, pth in (("a", path_a), ("b", path_b)):
        rows = _csv(pth)
        out[name] = {"raw": raw_sha(pth), "canonical": sha(canon_rows([list(r.values()) for r in rows]))}
    return out


def beta_rerun(folder13):
    """Chapter 8 register version as the swapped input: PRM-BETA-IA v1 (0.20) against v2 (0.40) through the Chapter 10 engine."""
    from . import value as vl
    folder13 = Path(folder13)
    book = vl.Book(folder13 / ".." / "ch10")
    reg = _csv(folder13 / ".." / "ch08" / "parameters.csv")
    others = canon_rows([[r[k] for k in r] for r in reg if r["param_id"] != "PRM-BETA-IA"])
    files = {"BOOK": [folder13 / ".." / "ch10" / "instruments.json", folder13 / ".." / "ch10" / "value_policy.json"],
             "QUOTES": [folder13 / ".." / "ch07" / "curve_quotes.csv"], "SCENARIOS": [folder13 / ".." / "ch07" / "scenarios.json", folder13 / ".." / "ch09" / "scenarios.json"]}
    out = {}
    for ver in (1, 2):
        row = [r for r in reg if r["param_id"] == "PRM-BETA-IA" and int(r["version"]) == ver][0]
        slots = {k: sha("".join(Path(f).read_text(encoding="utf-8") for f in v)) for k, v in files.items()}
        slots["REGISTER-OTHER"] = sha(others)
        slots["BETA"] = sha(canon_rows([[row["param_id"], row["version"], row["value"], row["effective_from"], row["known_at"]]]))
        r = vl.sensitivity(book, "SCN-PAR-UP-200", behavioural=True, beta=float(row["value"]))
        out[ver] = {"beta": row["value"], "slots": slots, "ev_sens": r["ev_sens"], "base": r["base"]}
    diff = [k for k in out[1]["slots"] if out[1]["slots"][k] != out[2]["slots"][k]]
    return out, diff


# ------------------------------------------------------------------ CLI

def _fmt_state(st):
    return ", ".join(f"{k}={v}" for k, v in st.items())


def _print_manifest(m):
    print(f"manifest {m['run_id']}: {m['purpose']}")
    print(f"  state: {_fmt_state(m['state'])}")
    for s, v in m["slots"].items():
        print(f"  {s:<12}{v['id']:<58}{v['sha256'][:16]}")
    print(f"  value {m['value']} XTR")


def main(argv) -> int:
    if not argv:
        print("usage: irr_walk counterfactual DATA_FOLDER [--manifest opening|closing | --swap SLOT=VERSION [--from opening|closing] [--adapter] | --bridge | --truth | --lineage-cutoff T | --verify FILE --from opening|closing | --write FILE --from ...]")
        return 2
    folder, flags = argv[0], argv[1:]
    try:
        cutoff = flags[flags.index("--lineage-cutoff") + 1] if "--lineage-cutoff" in flags else None
        fx_path = flags[flags.index("--fx-file") + 1] if "--fx-file" in flags else None
        cb = CfBook(folder, fx_path=fx_path, lineage_cutoff=cutoff)
        which = flags[flags.index("--from") + 1] if "--from" in flags else "closing"
        base = dict(cb.opening if which == "opening" else cb.closing)
        if cutoff:
            res, un = cb.gate()
            n = len([r for r in cb.lb.successors if r["known_at"] <= cutoff])
            print(f"lineage as known at {cutoff}: {n} successor rows; unexplained exits: {', '.join(un) or 'none'}")
            if un:
                print(f"REJECTED: the intervention 'restate the lineage as it stood at {cutoff}' leaves {', '.join(un)} unexplained, so no bridge, and no counterfactual rerun, can start")
                return 2
            return 0
        if "--manifest" in flags:
            which = flags[flags.index("--manifest") + 1]
            _print_manifest(cb.manifest(which.upper(), f"observed {which} run", dict(cb.opening if which == "opening" else cb.closing)))
            return 0
        if "--write" in flags:
            path = flags[flags.index("--write") + 1]
            Path(path).write_text(json.dumps(cb.manifest(which.upper(), f"observed {which} run", base), indent=1, sort_keys=True), encoding="utf-8")
            print(f"wrote {Path(path).name}")
            return 0
        if "--verify" in flags:
            stored = json.loads(Path(flags[flags.index("--verify") + 1]).read_text(encoding="utf-8"))
            now = cb.manifest(stored["run_id"], stored["purpose"], stored["state"])
            bad = [s for s, v in stored["slots"].items() if s in now["slots"] and now["slots"][s]["sha256"] != v["sha256"]]
            for s in bad:
                print(f"MISMATCH {s}: stored {stored['slots'][s]['sha256'][:16]} now {now['slots'][s]['sha256'][:16]} (id {stored['slots'][s]['id']})")
            if not bad:
                print(f"manifest {stored['run_id']} matches the inputs present now: {len(stored['slots'])} slots")
            return 2 if bad else 0
        if "--swap" in flags:
            slot, to = flags[flags.index("--swap") + 1].split("=", 1)
            bm, cm, chk = rerun_swap(cb, base, slot, to, adapter="--adapter" in flags)
            _print_manifest(bm)
            _print_manifest(cm)
            print(f"slots that differ: {', '.join(chk['changed']) or 'none'}; unexpected: {', '.join(chk['unexpected']) or 'none'}")
            vb, vc = F(bm["value_exact"].split("/")[0]) / F(bm["value_exact"].split("/")[1]), F(cm["value_exact"].split("/")[0]) / F(cm["value_exact"].split("/")[1])
            print(f"effect of the swap on the value (baseline - rerun): {br.signed(vb - vc)} XTR")
            print("SWAP CHECK:", "PASS" if chk["ok"] else "FAIL")
            return 0 if chk["ok"] else 2
        if "--register-beta" in flags:
            out, diff = beta_rerun(folder)
            for ver in (1, 2):
                o = out[ver]
                print(f"PRM-BETA-IA v{ver}: beta {o['beta']}; EV_SENS under SCN-PAR-UP-200 (behavioural) {o['ev_sens']:+,.2f}; slots " + ", ".join(f"{k} {v[:10]}" for k, v in o["slots"].items()))
            print(f"slots that differ: {', '.join(diff)}; effect of the register version on EV_SENS: {out[2]['ev_sens'] - out[1]['ev_sens']:+,.2f}")
            ok = diff == ["BETA"]
            print("SWAP CHECK:", "PASS" if ok else "FAIL")
            return 0 if ok else 2
        if "--bridge" in flags:
            order = flags[flags.index("--order") + 1].split(",") if "--order" in flags else None
            r = compatible_bridge(cb, order)
            print("Compatible bridge: each step run by a reader that can read its inputs; the field the old reader cannot see is its own line")
            print(f"  {'opening value':<40}{br.signed(r['opening'])}")
            for f, d in r["lines"]:
                print(f"  {f:<40}{br.signed(d)}")
            print(f"  {'sum of the five factor lines':<40}{br.signed(sum((d for _, d in r['lines'][:-1]), F(0)))}")
            print(f"  {'closing value (new reader, full curve)':<40}{br.signed(r['closing'])}")
            print(f"  raw residual {r['residual']}; unidentified line is {'non-zero and recorded' if r['lines'][-1][1] != 0 else 'zero'}")
            return 0 if r["residual"] == 0 else 2
        if "--truth" in flags:
            t = forbidden_truth(cb)
            r = compatible_bridge(cb)
            print(f"old reader on the full curve (teaching environment only): {br.money(t)}; on the projection: {br.money(cb.value(dict(cb.opening, CURVES=cb.closing['CURVES'] + '#S1')))}")
            return 0
        print("nothing to do: give --manifest, --swap, --bridge, --truth or --verify")
        return 2
    except (CounterfactualError, br.BridgeError, ln.LineageError, KeyError, FileNotFoundError, ValueError) as e:
        print(f"REJECTED: {e}")
        return 2
