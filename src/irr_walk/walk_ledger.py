"""Chapter 4: what counts as a walk (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A walk ledger holds one measure for one entity, currency, basis, scenario and unit at line level (one row per
position group) across a chain of states: the opening run, recorded counterfactual runs and one or more closes.
A driver is a pair of consecutive states; its contribution is the sum over lines of (to - from). The residual is the
close minus the last state of the chain. Everything is exact Decimal arithmetic on values typed as strings.

Functions: load_ledger (validates that every state foots), labels, bridge, line_matrix, pencil, locate_hole,
partition_by_owner, cohort_split, restatement_walk, compare_drivers (two wrong drivers that cancel), reported_check.
"""
from __future__ import annotations

import json
from decimal import Decimal as D
from pathlib import Path

FACTS = ("entity_id", "currency", "basis_id", "scenario_id", "metric_id", "unit")
UNALLOCATED = "UNALLOCATED (held by the walk author)"


class LedgerError(ValueError):
    """The ledger cannot support a walk: it does not foot, a value is missing, or a driver is malformed."""


def _d(v) -> D:
    if isinstance(v, float):
        raise LedgerError("float values are not accepted; type amounts as strings")
    return D(str(v))


def load_ledger(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        led = json.load(fh)
    for f in FACTS:
        if not led.get(f):
            raise LedgerError(f"ledger header lacks {f}")
    ids = [s["state_id"] for s in led["states"]]
    if len(set(ids)) != len(ids):
        raise LedgerError("duplicate state_id")
    led["_state"] = {s["state_id"]: s for s in led["states"]}
    for ln in led["lines"]:
        missing = [i for i in ids if i not in ln["values"]]
        if missing:
            raise LedgerError(f"line {ln['line_id']} has no value for {', '.join(missing)}")
        ln["values"] = {k: _d(v) for k, v in ln["values"].items()}
    for s in led["states"]:
        foot = sum((ln["values"][s["state_id"]] for ln in led["lines"]), D(0))
        if foot != _d(s["total"]):
            raise LedgerError(f"state {s['state_id']} does not foot: lines sum to {foot}, run total {s['total']}")
        s["total"] = _d(s["total"])
    prev = led["opening_state"]
    for drv in led["drivers"]:
        if drv["from"] != prev:
            raise LedgerError(f"driver {drv['driver_id']} starts at {drv['from']}, expected {prev}: the chain is broken")
        prev = drv["to"]
    if "reported_bridge" in led:
        led["reported_bridge"] = {k: (v if k == "source" else _d(v)) for k, v in led["reported_bridge"].items()}
    return led


def total(led, state) -> D:
    return led["_state"][state]["total"]


def last_state(led) -> str:
    return led["drivers"][-1]["to"] if led["drivers"] else led["opening_state"]


def labels(led, close=None) -> list[dict]:
    """Role of every state: opening, counterfactual, close, superseded close; with restatement links."""
    close = close or led["default_close"]
    chain = [led["opening_state"]] + [d["to"] for d in led["drivers"]]
    out = []
    for s in led["states"]:
        sid = s["state_id"]
        if sid == led["opening_state"]:
            role = "opening"
        elif sid == close:
            role = "close"
        elif s.get("superseded_by"):
            role = "superseded close (kept, not used)"
        elif sid in chain:
            role = "counterfactual in chain"
        else:
            role = "other"
        rest = f"restates {s['supersedes']}" if s.get("supersedes") else ("superseded by " + s["superseded_by"] if s.get("superseded_by") else "original")
        out.append({"state_id": sid, "role": role, "run_id": s["run_id"], "kind": s["kind"], "business_date": s["business_date"],
                    "known_at": s["known_at"], "engine_version": s["engine_version"], "assumption_set": s["assumption_set"],
                    "total": s["total"], "restatement": rest})
    return out


def bridge(led, close=None) -> dict:
    close = close or led["default_close"]
    o = led["opening_state"]
    steps, run = [], total(led, o)
    for drv in led["drivers"]:
        delta = total(led, drv["to"]) - total(led, drv["from"])
        run += delta
        steps.append({"driver_id": drv["driver_id"], "delta": delta, "cumulative": run, "evidence": led["_state"][drv["to"]]["run_id"]})
    movement = total(led, close) - total(led, o)
    explained = sum((s["delta"] for s in steps), D(0))
    return {"opening": total(led, o), "close": total(led, close), "close_state": close, "movement": movement, "steps": steps,
            "explained": explained, "residual": movement - explained}


def line_matrix(led, close=None) -> list[dict]:
    close = close or led["default_close"]
    last = last_state(led)
    rows = []
    for ln in led["lines"]:
        v = ln["values"]
        r = {"line_id": ln["line_id"], "product": ln["product"], "owner": ln["owner"], "cohort": ln["cohort"],
             "open": v[led["opening_state"]], "close": v[close], "residual": v[close] - v[last]}
        for drv in led["drivers"]:
            r[drv["driver_id"]] = v[drv["to"]] - v[drv["from"]]
        rows.append(r)
    return rows


def _f(x: D, w=7) -> str:
    return f"{x:+.2f}".rjust(w) if x != 0 else "   .  ".rjust(w)


def pencil(led, close=None) -> str:
    """The pencil bridge: lines across, drivers down, cross-footed both ways."""
    close = close or led["default_close"]
    rows = line_matrix(led, close)
    drv = [d["driver_id"] for d in led["drivers"]]
    head = f"{'line':<5}{'product':<34}{'open':>7}" + "".join(f"{d[:9]:>10}" for d in drv) + f"{'unalloc':>9}{'close':>7}  across"
    out = [head, "-" * len(head)]
    col = {k: D(0) for k in ["open", "residual", "close"] + drv}
    across_ok = True
    for r in rows:
        across = r["open"] + sum((r[d] for d in drv), D(0)) + r["residual"]
        ok = across == r["close"]
        across_ok &= ok
        for k in col:
            col[k] += r[k]
        out.append(f"{r['line_id']:<5}{r['product'][:33]:<34}{_f(r['open'])}" + "".join(_f(r[d], 10) for d in drv)
                   + _f(r["residual"], 9) + _f(r["close"]) + ("  ties" if ok else "  BREAK"))
    out.append("-" * len(head))
    out.append(f"{'':<5}{'column totals':<34}{_f(col['open'])}" + "".join(_f(col[d], 10) for d in drv) + _f(col["residual"], 9) + _f(col["close"]))
    b = bridge(led, close)
    down = b["opening"] + sum((s["delta"] for s in b["steps"]), D(0)) + b["residual"]
    out.append(f"cross-foot: every row ties across: {across_ok}; totals down {b['opening']:+} "
               + " ".join(f"{s['delta']:+}" for s in b["steps"]) + f" {b['residual']:+} = {down:+}; run total of close = {b['close']:+}; "
               + f"grand totals agree: {down == b['close'] and col['close'] == b['close']}")
    return "\n".join(out)


def locate_hole(led, close=None) -> dict:
    """Where the residual sits: which lines carry it and which run attributes differ between chain end and close."""
    close = close or led["default_close"]
    last = led["_state"][last_state(led)]
    c = led["_state"][close]
    lines = [(r["line_id"], r["product"], r["owner"], r["residual"]) for r in line_matrix(led, close) if r["residual"] != 0]
    diffs = [f"{k}: chain end {last[k]} vs close {c[k]}" for k in ("engine_version", "assumption_set") if last[k] != c[k]]
    if c.get("supersedes"):
        diffs.append(f"close is a restatement: {c['run_id']} supersedes {c['supersedes']}")
    return {"between": (last["run_id"], c["run_id"]), "residual": c["total"] - last["total"], "lines": lines, "untested_transitions": diffs}


def partition_by_owner(led, close=None) -> list[tuple[str, str, D]]:
    close = close or led["default_close"]
    acc: dict[tuple[str, str], D] = {}
    for r in line_matrix(led, close):
        for drv in led["drivers"]:
            owner = r["owner"] if drv["owner"] == "line" else drv["owner"]
            key = (drv["driver_id"], owner)
            acc[key] = acc.get(key, D(0)) + r[drv["driver_id"]]
        acc[("RESIDUAL", UNALLOCATED)] = acc.get(("RESIDUAL", UNALLOCATED), D(0)) + r["residual"]
    return [(k[0], k[1], v) for k, v in acc.items()]


def cohort_split(led, driver="POSITION", close=None) -> dict:
    out: dict[str, D] = {}
    for r in line_matrix(led, close):
        out[r["cohort"]] = out.get(r["cohort"], D(0)) + r[driver]
    return out


def restatement_walk(led) -> dict | None:
    """If the close restates an earlier run held in the ledger, the per-line difference between the two."""
    c = led["_state"][led["default_close"]]
    if not c.get("supersedes"):
        return None
    old = next((s for s in led["states"] if s["run_id"] == c["supersedes"]), None)
    if old is None:
        raise LedgerError(f"superseded run {c['supersedes']} is not in the ledger")
    lines = [(ln["line_id"], ln["values"][c["state_id"]] - ln["values"][old["state_id"]]) for ln in led["lines"]]
    return {"from": old["run_id"], "to": c["run_id"], "delta": c["total"] - old["total"], "lines": [x for x in lines if x[1] != 0]}


def compare_drivers(candidate, reference) -> dict:
    """Recompute each driver from an independent reference chain and report the error of the candidate's lines."""
    for f in FACTS:
        if candidate[f] != reference[f]:
            raise LedgerError(f"ledgers differ on {f}: not the same walk")
    cb, rb = bridge(candidate), bridge(reference, candidate["default_close"])
    ref = {s["driver_id"]: s["delta"] for s in rb["steps"]}
    rows, err_sum = [], D(0)
    for s in cb["steps"]:
        e = s["delta"] - ref[s["driver_id"]]
        err_sum += e
        rows.append((s["driver_id"], s["delta"], ref[s["driver_id"]], e))
    per_line = []
    cm, rm = {r["line_id"]: r for r in line_matrix(candidate)}, {r["line_id"]: r for r in line_matrix(reference, candidate["default_close"])}
    for lid in cm:
        for drv in ref:
            e = cm[lid][drv] - rm[lid][drv]
            if e != 0:
                per_line.append((lid, drv, e))
    nonzero = [r for r in rows if r[3] != 0]
    return {"drivers": rows, "error_sum": err_sum, "candidate_residual": cb["residual"], "reference_residual": rb["residual"],
            "per_line": per_line, "cancelling": len(nonzero) >= 2 and err_sum == 0}


def reported_check(led) -> dict:
    """Compare a reported bridge (e.g. the committee spreadsheet) with drivers recomputed from the line ledger."""
    rep = led.get("reported_bridge")
    if rep is None:
        raise LedgerError("ledger has no reported_bridge")
    b = bridge(led)
    rows, err_sum = [], D(0)
    for s in b["steps"]:
        r = rep.get(s["driver_id"], D(0))
        rows.append((s["driver_id"], r, s["delta"], r - s["delta"]))
        err_sum += r - s["delta"]
    rep_total = sum((v for k, v in rep.items() if k != "source"), D(0))
    return {"source": rep.get("source"), "drivers": rows, "error_sum": err_sum, "reported_closes": rep_total == b["movement"],
            "cancelling": err_sum == 0 and sum(1 for r in rows if r[3] != 0) >= 2}


def render_bridge(led, close=None) -> str:
    b = bridge(led, close)
    o = led["_state"][led["opening_state"]]
    c = led["_state"][b["close_state"]]
    out = [f"WALK LEDGER {led['ledger_id']}",
           " | ".join(f"{f} {led[f]}" for f in FACTS),
           f"  opening  {o['run_id']:<22} {o['business_date']}  {b['opening']:+.2f}"]
    for i, s in enumerate(b["steps"], 1):
        out.append(f"  {i:>2} {s['driver_id']:<14} {s['delta']:+.2f}  -> {s['cumulative']:+.2f}  [{s['evidence']}]")
    out.append(f"     {'UNALLOCATED':<14} {b['residual']:+.2f}  -> {b['close']:+.2f}  [no evidence run]")
    out.append(f"  close    {c['run_id']:<22} {c['business_date']}  {b['close']:+.2f}")
    out.append(f"movement {b['movement']:+} = explained {b['explained']:+} + unallocated {b['residual']:+}")
    return "\n".join(out)


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk ledger", description="Chapter 4: pencil bridge and walk ledger checks")
    ap.add_argument("path")
    ap.add_argument("--close", help="state id of the close (default: ledger default_close)")
    ap.add_argument("--pencil", action="store_true", help="print the cross-footed pencil bridge")
    ap.add_argument("--labels", action="store_true", help="label opening, counterfactuals, close and restatements")
    ap.add_argument("--hole", action="store_true", help="locate the evidence hole that holds the residual")
    ap.add_argument("--owners", action="store_true", help="partition every driver by owner")
    ap.add_argument("--cohorts", action="store_true", help="split the position driver by cohort")
    ap.add_argument("--restatement", action="store_true", help="per-line difference between the close and the run it supersedes")
    ap.add_argument("--reference", help="independent reference ledger: recompute each driver and report errors")
    ap.add_argument("--reported", action="store_true", help="check the ledger's reported bridge against the line ledger")
    a = ap.parse_args(argv)
    try:
        led = load_ledger(a.path)
        close = a.close or led["default_close"]
        if close not in led["_state"]:
            raise LedgerError(f"no state {close}")
        if a.labels:
            for x in labels(led, close):
                print(f"{x['state_id']:<11} {x['role']:<33} {x['run_id']:<22} {x['kind']:<14} bd {x['business_date']} known {x['known_at']} "
                      f"{x['engine_version']}/{x['assumption_set']} {x['total']:+.2f}  {x['restatement']}")
            return 0
        if a.pencil:
            print(pencil(led, close))
            return 0
        if a.hole:
            h = locate_hole(led, close)
            print(f"residual {h['residual']:+} sits between {h['between'][0]} (end of chain) and {h['between'][1]} (close)")
            for lid, prod, owner, r in h["lines"]:
                print(f"  carried by {lid} {prod} ({owner}): {r:+}")
            if not h["lines"]:
                print("  no line carries a residual")
            for t in h["untested_transitions"]:
                print("  untested transition: " + t)
            print("lines carrying it sum to", f"{sum((x[3] for x in h['lines']), D(0)):+}")
            return 0
        if a.owners:
            for drv, owner, v in partition_by_owner(led, close):
                print(f"  {drv:<13} {owner:<40} {v:+.2f}")
            print(f"  {'total':<54} {sum((x[2] for x in partition_by_owner(led, close)), D(0)):+.2f}")
            return 0
        if a.cohorts:
            for k, v in cohort_split(led, close=close).items():
                print(f"  POSITION from {k:<15} {v:+.2f}")
            return 0
        if a.restatement:
            r = restatement_walk(led)
            if r is None:
                print("close is not a restatement")
                return 0
            print(f"restatement {r['from']} -> {r['to']}: {r['delta']:+}")
            for lid, v in r["lines"]:
                print(f"  {lid} {v:+}")
            return 0
        if a.reference:
            ref = load_ledger(a.reference)
            c = compare_drivers(led, ref)
            print(f"candidate {led['ledger_id']} against reference {ref['ledger_id']}")
            for d, got, want, e in c["drivers"]:
                print(f"  {d:<10} candidate {got:+.2f}  reference {want:+.2f}  error {e:+.2f}")
            print(f"  sum of driver errors {c['error_sum']:+}; candidate residual {c['candidate_residual']:+}; reference residual {c['reference_residual']:+}")
            for lid, d, e in c["per_line"]:
                print(f"  line {lid} {d}: error {e:+}")
            print("VERDICT: " + ("CANCELLING ERRORS - the bridge closes but two drivers are wrong" if c["cancelling"] else
                                 ("DRIVERS AGREE" if all(r[3] == 0 for r in c["drivers"]) else "DRIVER ERRORS (do not cancel)")))
            return 0
        if a.reported:
            c = reported_check(led)
            print(f"reported bridge: {c['source']}")
            for d, rep, rec, e in c["drivers"]:
                print(f"  {d:<13} reported {rep:+.2f}  recomputed {rec:+.2f}  error {e:+.2f}")
            print(f"  reported bridge closes: {c['reported_closes']}; sum of errors {c['error_sum']:+}")
            print("VERDICT: " + ("CANCELLING ERRORS - closes, two drivers wrong" if c["cancelling"] else "no cancelling pair"))
            return 0
        print(render_bridge(led, close))
        return 0
    except LedgerError as e:
        print(f"REJECTED: {e}")
        return 2
