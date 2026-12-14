"""Chapter 18: root-cause evidence (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A movement between two runs is explained only by a controlled change. Every run has a manifest of input slots (POSITIONS,
CURVES, BETA, CODE), each with an identifier and the sha256 of its canonical rows (the Chapter 13 hashing). A hypothesis
names the slot it blames; a frozen rerun swaps exactly that slot from the opening state to the closing state and leaves the
others as they were, and the manifest comparison proves the swap was exact. The model is a small deposit book: each cohort
earns the shock on the asset that its balance funds and pays a pass-through (beta) on the liability, limited by a competitive
ceiling that follows the one-year deposit curve; term cohorts reprice only for the share of the year after maturity, which
depends on the code release. EARN_SENS_12M of the book is the sum over cohorts. Synthetic throughout.
"""
from __future__ import annotations

import csv
import itertools
import json
from fractions import Fraction as F
from pathlib import Path

from . import baselines as bl
from . import counterfactual as cf

fmt = bl.fmt
SLOTS = ["POSITIONS", "CURVES", "BETA", "CODE"]


class RootCauseError(ValueError):
    """The request or the data is not valid."""


def _csv(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class Case:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.pol = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.states = json.loads((self.folder / "states.json").read_text(encoding="utf-8"))
        self.pos = {}
        for r in _csv(self.folder / "positions.csv"):
            self.pos.setdefault(r["pos_id"], []).append(r)
        self.curves = {}
        for r in _csv(self.folder / "curves.csv"):
            self.curves.setdefault(r["curve_id"], []).append(r)
        self.betas = {}
        for r in _csv(self.folder / "betas.csv"):
            self.betas.setdefault(r["beta_id"], {})[r["product"]] = F(r["beta"])
        self.runs = {r["run_id"]: r for r in _csv(self.folder / "runs.csv")}
        self.hyp = json.loads((self.folder / "hypotheses.json").read_text(encoding="utf-8"))
        self.mig = _csv(self.folder / "migration.csv")

    # ------------------------------------------------------------------ model
    def state(self, sid):
        if sid not in self.states:
            raise RootCauseError(f"unknown state {sid}")
        return dict(self.states[sid])

    def td1y(self, curve_id):
        for r in self.curves[curve_id]:
            if r["tenor"] == "TD1Y":
                return F(r["rate"])
        raise RootCauseError(f"curve {curve_id} has no TD1Y point")

    def share(self, code, days):
        rule = self.pol["releases"][code]["term_rule"]
        if rule == "months30":
            h = F(12 - days // 30, 12)
        elif rule == "days365":
            h = F(365 - days, 365)
        else:
            raise RootCauseError(f"unknown term rule {rule}")
        return min(F(1), max(F(0), h))

    def cohort_rows(self, slots):
        s = F(self.pol["shock_pct"])
        cap0 = self.td1y(slots["CURVES"])
        beta = self.betas[slots["BETA"]]
        out = []
        for r in sorted(self.pos[slots["POSITIONS"]], key=lambda r: r["cohort"]):
            p, b, d = r["product"], F(r["balance"]), F(r["rate_pct"])
            cap = cap0 - F(self.pol["cap_margin"][p])
            inc = max(F(0), min(beta[p] * s, cap - d))
            h = self.share(slots["CODE"], int(r["days"])) if p == "TERM" else F(1)
            asset = b * s / 100
            liab = b * h * inc / 100
            out.append({"cohort": r["cohort"], "product": p, "balance": b, "rate": d, "room": cap - d, "increase": inc,
                        "share": h, "asset": asset, "liability": liab, "sens": asset - liab,
                        "binding": "BETA" if beta[p] * s <= cap - d else "CEILING"})
        return out

    def value(self, slots):
        return sum((r["sens"] for r in self.cohort_rows(slots)), F(0))

    # ------------------------------------------------------------------ manifests
    def slot_text(self, slot, ident):
        if slot == "POSITIONS":
            rows = [[r["cohort"], r["product"], r["balance"], r["rate_pct"], r["days"]] for r in self.pos[ident]]
        elif slot == "CURVES":
            rows = [[r["tenor"], r["rate"]] for r in self.curves[ident]]
        elif slot == "BETA":
            rows = [[p, str(v)] for p, v in self.betas[ident].items()]
        elif slot == "CODE":
            rows = [[ident, self.pol["releases"][ident]["term_rule"]]]
        else:
            raise RootCauseError(f"unknown slot {slot}")
        return cf.canon_rows(rows)

    def manifest(self, slots):
        return {k: {"id": slots[k], "sha256": cf.sha(self.slot_text(k, slots[k]))} for k in SLOTS}

    @staticmethod
    def differing(m0, m1):
        return [k for k in SLOTS if m0[k]["sha256"] != m1[k]["sha256"]]

    # ------------------------------------------------------------------ interventions
    def swap(self, base, target, slot):
        if slot not in SLOTS:
            raise RootCauseError(f"unknown slot {slot}")
        out = dict(base)
        out[slot] = target[slot]
        return out

    def verify_single(self, base, target, slot):
        """A swap is valid only if the manifests differ in the swapped slot (when the slot differs at all) and nowhere else."""
        m0, m1 = self.manifest(base), self.manifest(self.swap(base, target, slot))
        d = self.differing(m0, m1)
        if d not in ([slot], []):
            raise RootCauseError(f"swap of {slot} changed {d}")
        return d

    def claim(self, base, rerun, slot):
        """Check a rerun's claim to differ from the base in one slot only; returns (ok, differing slots)."""
        d = self.differing(self.manifest(base), self.manifest(rerun))
        return d == [slot], d

    def cohort_diff(self, base, target, slot):
        a = {r["cohort"]: r for r in self.cohort_rows(base)}
        b = {r["cohort"]: r for r in self.cohort_rows(self.swap(base, target, slot))}
        return [(c, a[c]["product"], b[c]["sens"] - a[c]["sens"]) for c in sorted(a)]

    def bridge(self, base, target, order):
        cur, v = dict(base), self.value(base)
        steps = []
        for slot in order:
            cur = self.swap(cur, target, slot)
            nv = self.value(cur)
            steps.append((slot, nv - v))
            v = nv
        return steps

    def all_orders(self, base, target):
        res = {}
        for order in itertools.permutations(SLOTS):
            res[order] = {s: d for s, d in self.bridge(base, target, order)}
        return res

    def attribution(self, base, target):
        """Marginal (slot first), last (slot after the others) and the average over every order, per slot."""
        orders = self.all_orders(base, target)
        n = F(len(orders))
        out = {}
        for s in SLOTS:
            vals = [o[s] for o in orders.values()]
            out[s] = {"first": self.bridge(base, target, [s])[0][1],
                      "last": self.bridge(base, target, [x for x in SLOTS if x != s] + [s])[-1][1],
                      "average": sum(vals, F(0)) / n, "min": min(vals), "max": max(vals)}
        return out

    # ------------------------------------------------------------------ hypotheses
    def null_rerun(self, base, target):
        """Run the closing code release on the frozen opening inputs: any difference is the release alone."""
        slots = dict(base)
        slots["CODE"] = target["CODE"]
        return self.value(slots) - self.value(base)

    def mix(self, slots):
        out = {}
        for r in self.pos[slots["POSITIONS"]]:
            out[r["product"]] = out.get(r["product"], F(0)) + F(r["balance"])
        return out

    def evaluate(self, base, target):
        move = self.value(target) - self.value(base)
        mb, mt = self.manifest(base), self.manifest(target)
        diff = self.differing(mb, mt)
        att = self.attribution(base, target)
        res = []
        for h in self.hyp["hypotheses"]:
            slot = h["slot"]
            row = {"id": h["id"], "label": h["label"], "slot": slot, "differs": slot in diff}
            if slot not in diff:
                row.update(verdict="ELIMINATED", reason=f"the manifests are identical in {slot}", first=F(0), last=F(0),
                           share_min=F(0), share_max=F(0), signature="n/a", signature_seen=None)
                res.append(row)
                continue
            lo, hi = att[slot]["min"], att[slot]["max"]
            shares = sorted([lo / move, hi / move]) if move else [F(0), F(0)]
            row.update(first=att[slot]["first"], last=att[slot]["last"], average=att[slot]["average"], share_min=shares[0],
                       share_max=shares[1], signature=h["signature"])
            if slot == "CODE":
                nr = self.null_rerun(base, target)
                row["signature_seen"] = nr
                row["null_rerun"] = nr
                observed = nr != 0
            elif slot == "POSITIONS":
                b0, b1 = self.mix(base), self.mix(target)
                conserved = sum(b0.values()) == sum(b1.values())
                row["signature_seen"] = (conserved, {p: b1.get(p, F(0)) - b0.get(p, F(0)) for p in sorted(set(b0) | set(b1))})
                observed = conserved and any(v != 0 for v in row["signature_seen"][1].values())
            elif slot == "BETA":
                b0, b1 = self.betas[base["BETA"]], self.betas[target["BETA"]]
                moved = sorted(p for p in b0 if b0[p] != b1[p])
                row["signature_seen"] = moved
                observed = bool(moved)
            else:
                rows0 = {r["cohort"]: r for r in self.cohort_rows(self.swap(base, target, "CURVES"))}
                rows1 = {r["cohort"]: r for r in self.cohort_rows(base)}
                moved = sorted({r["product"] for c, r in rows0.items() if r["sens"] != rows1[c]["sens"]})
                row["signature_seen"] = moved
                observed = moved == ["TERM"]
            pol = self.pol["verdict"]
            if not observed:
                v = "REFUTED"
            elif shares[0] >= F(pol["support_min"]):
                v = "SUPPORTED"
            elif shares[1] < 0:
                v = "OPPOSED"
            elif shares[1] < F(pol["refute_max"]):
                v = "NEGLIGIBLE"
            else:
                v = "PARTIAL"
            row["verdict"] = v
            row["observed"] = observed
            res.append(row)
        return {"movement": move, "base": self.value(base), "target": self.value(target), "differs": diff, "hypotheses": res,
                "attribution": att}

    def falsifier(self, base, target, hid):
        """Apply the stated falsifying observation of a hypothesis and report whether it was seen."""
        h = [x for x in self.hyp["hypotheses"] if x["id"] == hid]
        if not h:
            raise RootCauseError(f"unknown hypothesis {hid}")
        h = h[0]
        move = self.value(target) - self.value(base)
        first = self.bridge(base, target, [h["slot"]])[0][1]
        share = first / move if move else F(0)
        measure = abs(share) if h.get("falsify_mode") == "changes" else share
        seen = measure < F(h["falsify_share"])
        return {"id": hid, "statement": h["falsifier"], "threshold": F(h["falsify_share"]), "share": share, "seen": seen}

    # ------------------------------------------------------------------ conference: beta against migration
    def two_factor(self, base, target, a="BETA", b="POSITIONS"):
        va, vb = self.value(base), self.value(target)
        ab = self.bridge(base, target, [a, b])
        ba = self.bridge(base, target, [b, a])
        both = self.value(self.swap(self.swap(base, target, a), target, b))
        return {"a_first": ab, "b_first": ba, "interaction": both - va - self.bridge(base, target, [a])[0][1] - self.bridge(base, target, [b])[0][1],
                "total": vb - va}

    def kendall(self, xs, ys):
        c = d = 0
        n = len(xs)
        for i in range(n):
            for j in range(i + 1, n):
                dx, dy = xs[j] - xs[i], ys[j] - ys[i]
                if dx * dy > 0:
                    c += 1
                elif dx * dy < 0:
                    d += 1
        return F(c - d, n * (n - 1) // 2), c, d

    def causality(self):
        rows = self.mig
        mig = [F(r["migrated_in"]) for r in rows]
        spread = [F(r["notice_rate"]) - F(r["sight_rate"]) for r in rows]
        mkt = [F(r["market_1y"]) for r in rows]
        dm = [F(0)] + [mkt[i] - mkt[i - 1] for i in range(1, len(rows))]
        lag = lambda xs: xs[:-1]
        out = {"weeks": len(rows)}
        out["tau_spread_same"] = self.kendall(spread, mig)
        out["tau_spread_lag1"] = self.kendall(lag(spread), mig[1:])
        out["tau_market_change_lag1"] = self.kendall(lag(dm), mig[1:])
        out["tau_market_level_lag1"] = self.kendall(lag(mkt), mig[1:])
        out["total_migrated"] = sum(mig, F(0))
        steps = [i for i in range(1, len(rows)) if spread[i] != spread[i - 1]]
        out["step_weeks"] = [rows[i]["week"] for i in steps]
        out["before_after"] = []
        for i in steps:
            w = 3
            b = mig[max(0, i - w):i]
            a = mig[i:i + w]
            out["before_after"].append((rows[i]["week"], sum(b, F(0)) / len(b) if b else F(0), sum(a, F(0)) / len(a)))
        return out

    # ------------------------------------------------------------------ workpaper
    def workpaper(self, base_id, target_id):
        base, target = self.state(base_id), self.state(target_id)
        ev = self.evaluate(base, target)
        fal = self.falsifier(base, target, self.hyp["preferred"])
        lines = [f"WORKPAPER {base_id} -> {target_id}", f"observation: EARN_SENS_12M moved {fmt(ev['base'], 2)} -> {fmt(ev['target'], 2)} = {fmt(ev['movement'], 2, True)}",
                 f"manifest slots that differ: {', '.join(ev['differs']) or 'none'}"]
        for h in ev["hypotheses"]:
            lines.append(f"{h['id']} {h['label']}: {h['verdict']}; alone {fmt(h['first'], 2, True)}; after the others {fmt(h['last'], 2, True)}; "
                         f"share of movement {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%")
        total = sum((ev["attribution"][s]["average"] for s in SLOTS), F(0))
        lines.append(f"sum of order-averaged contributions {fmt(total, 2, True)}; unexplained by the manifest slots {fmt(ev['movement'] - total, 2, True)}")
        for rid, r in sorted(self.runs.items()):
            if r["state"] == target_id:
                rr = run_report(self, rid)
                lines.append(f"recorded run {rid}: replay {fmt(rr['replay'], 2)}, recorded {fmt(rr['recorded'], 2)}, residual no slot explains {fmt(rr['residual'], 2, True)}")
        lines.append(f"preferred {self.hyp['preferred']}; falsifying observation: {fal['statement']}; seen {fal['seen']}")
        return {"text": "\n".join(lines), "evaluation": ev, "falsifier": fal}


def run_report(case, run_id):
    r = case.runs[run_id]
    slots = case.state(r["state"])
    replay = case.value(slots)
    rec = F(r["recorded"])
    return {"run": run_id, "state": r["state"], "replay": replay, "recorded": rec, "residual": rec - replay}


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk rootcause")
    ap.add_argument("folder")
    ap.add_argument("--manifest")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"))
    ap.add_argument("--cohorts")
    ap.add_argument("--swap", nargs=3, metavar=("BASE", "TARGET", "SLOT"))
    ap.add_argument("--orders", nargs=2, metavar=("BASE", "TARGET"))
    ap.add_argument("--hypotheses", nargs=2, metavar=("BASE", "TARGET"))
    ap.add_argument("--falsify", nargs=3, metavar=("BASE", "TARGET", "HYP"))
    ap.add_argument("--workpaper", nargs=2, metavar=("BASE", "TARGET"))
    ap.add_argument("--conference", nargs=2, metavar=("BASE", "TARGET"))
    ap.add_argument("--causality", action="store_true")
    ap.add_argument("--replay")
    ap.add_argument("--claim", nargs=3, metavar=("BASE", "RERUN", "SLOT"))
    ap.add_argument("--cohort-diff", nargs=3, metavar=("BASE", "TARGET", "SLOT"))
    a = ap.parse_args(argv)
    try:
        c = Case(a.folder)
        if a.manifest:
            m = c.manifest(c.state(a.manifest))
            print(f"manifest of state {a.manifest}")
            for k in SLOTS:
                print(f"  {k:<10} {m[k]['id']:<14} {m[k]['sha256'][:16]}")
        if a.compare:
            m0, m1 = c.manifest(c.state(a.compare[0])), c.manifest(c.state(a.compare[1]))
            print(f"manifest comparison {a.compare[0]} against {a.compare[1]}")
            for k in SLOTS:
                print(f"  {k:<10} {m0[k]['id']:<14} {m1[k]['id']:<14} {'DIFFERS' if m0[k]['sha256'] != m1[k]['sha256'] else 'same'}")
        if a.cohorts:
            rows = c.cohort_rows(c.state(a.cohorts))
            print(f"cohort sensitivities of state {a.cohorts}")
            print("  cohort    product  balance          rate  room   incr   share  binding  EARN_SENS_12M")
            for r in rows:
                print(f"  {r['cohort']:<9} {r['product']:<7} {fmt(r['balance'], 0):>15} {fmt(r['rate'], 2):>5} {fmt(r['room'], 2):>6} {fmt(r['increase'], 2):>6} "
                      f"{fmt(r['share'], 4):>6}  {r['binding']:<7} {fmt(r['sens'], 2):>15}")
            print(f"  book total {fmt(c.value(c.state(a.cohorts)), 2)}")
        if a.swap:
            b, t, s = c.state(a.swap[0]), c.state(a.swap[1]), a.swap[2]
            d = c.verify_single(b, t, s)
            step = c.bridge(b, t, [s])[0][1]
            print(f"frozen rerun: swap only {s} from {a.swap[0]} to {a.swap[1]}; manifest slots changed: {', '.join(d) or 'none'}")
            print(f"  opening {fmt(c.value(b), 2)}  rerun {fmt(c.value(c.swap(b, t, s)), 2)}  effect {fmt(step, 2, True)}")
        if a.orders:
            b, t = c.state(a.orders[0]), c.state(a.orders[1])
            at = c.attribution(b, t)
            print(f"attribution over all {len(list(itertools.permutations(SLOTS)))} orders of the four slots, {a.orders[0]} -> {a.orders[1]}")
            print(f"  total movement {fmt(c.value(t) - c.value(b), 2, True)}")
            for s in SLOTS:
                x = at[s]
                print(f"  {s:<10} first {fmt(x['first'], 2, True):>15} last {fmt(x['last'], 2, True):>15} average {fmt(x['average'], 2, True):>15} "
                      f"min {fmt(x['min'], 2, True):>15} max {fmt(x['max'], 2, True):>15}")
        if a.hypotheses:
            ev = c.evaluate(c.state(a.hypotheses[0]), c.state(a.hypotheses[1]))
            print(f"competing hypotheses, movement {fmt(ev['movement'], 2, True)}; manifest differs in {', '.join(ev['differs'])}")
            for h in ev["hypotheses"]:
                print(f"  {h['id']} {h['label']:<22} {h['verdict']:<10} alone {fmt(h['first'], 2, True):>15} after others {fmt(h['last'], 2, True):>15}  "
                      f"share {fmt(h['share_min'] * 100, 1)}% to {fmt(h['share_max'] * 100, 1)}%")
        if a.falsify:
            f = c.falsifier(c.state(a.falsify[0]), c.state(a.falsify[1]), a.falsify[2])
            print(f"falsifier of {f['id']}: {f['statement']}")
            print(f"  threshold share {fmt(f['threshold'] * 100, 1)}%; observed share of the slot alone {fmt(f['share'] * 100, 1)}%; falsifying observation seen: {f['seen']}")
        if a.workpaper:
            print(c.workpaper(*a.workpaper)["text"])
        if a.conference:
            b, t = c.state(a.conference[0]), c.state(a.conference[1])
            x = c.two_factor(b, t)
            print(f"conference: BETA against POSITIONS, {a.conference[0]} -> {a.conference[1]}; total {fmt(x['total'], 2, True)}")
            print("  beta first : " + "; ".join(f"{s} {fmt(d, 2, True)}" for s, d in x["a_first"]))
            print("  mix first  : " + "; ".join(f"{s} {fmt(d, 2, True)}" for s, d in x["b_first"]))
            print(f"  interaction {fmt(x['interaction'], 2, True)}")
        if a.causality:
            x = c.causality()
            print(f"migration against its candidate causes over {x['weeks']} weeks; total migrated {fmt(x['total_migrated'], 0)}")
            for k in ("tau_spread_same", "tau_spread_lag1", "tau_market_change_lag1", "tau_market_level_lag1"):
                t, cc, dd = x[k]
                print(f"  {k:<24} tau {fmt(t, 3, True)} (concordant {cc}, discordant {dd})")
            for w, b, af in x["before_after"]:
                print(f"  notice-rate step at week {w}: mean migration before {fmt(b, 0)}, after {fmt(af, 0)}")
        if a.claim:
            ok, d = c.claim(c.state(a.claim[0]), c.state(a.claim[1]), a.claim[2])
            print(f"claim: {a.claim[1]} differs from {a.claim[0]} in {a.claim[2]} only: {'ACCEPTED' if ok else 'REJECTED'}; slots that differ: {', '.join(d) or 'none'}")
            if not ok:
                return 2
        if a.cohort_diff:
            b, t, sl = c.state(a.cohort_diff[0]), c.state(a.cohort_diff[1]), a.cohort_diff[2]
            print(f"cohort effects of swapping only {sl} from {a.cohort_diff[0]} to {a.cohort_diff[1]}")
            for co, p, d in c.cohort_diff(b, t, sl):
                print(f"  {co:<7} {p:<7} {fmt(d, 2, True):>15}")
            print(f"  total   {'':<7} {fmt(sum((d for _, _, d in c.cohort_diff(b, t, sl)), F(0)), 2, True):>15}")
        if a.replay:
            r = run_report(c, a.replay)
            print(f"replay of {r['run']} (state {r['state']}): replay {fmt(r['replay'], 2)} recorded {fmt(r['recorded'], 2)} residual {fmt(r['residual'], 2, True)}")
        return 0
    except (RootCauseError, cf.CounterfactualError, KeyError, ValueError) as e:
        print(f"error: {e}")
        return 2
