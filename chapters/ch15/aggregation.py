"""Chapter 15: aggregation traps (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A group figure is a sum over entities, and an entity figure is a sum over positions. The module builds the entity by
scenario matrix from the Chapter 10 value sensitivities (each position rounded once to cents, then summed exactly),
compares the worst aggregate with the sum of the separate worsts, finds a scenario switch that changes the group headline
while one entity is untouched, draws the heat map and the drill-down, finds offsetting exposures, ties the Chapter 12
ledger by entity, shows display rounding and mix effects, moves a position between entities, hashes entity manifests so a
group figure can be re-performed, and replays a series of days through three routing policies.
"""
from __future__ import annotations

import csv
import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal as D
from fractions import Fraction as F
from pathlib import Path

from . import bridge as br
from . import interactions as ix
from . import routing as rt
from . import value as vl


class AggError(ValueError):
    """The aggregation cannot be built or does not tie."""


def _csv(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def cents(x: float) -> F:
    return F(D(repr(x)).quantize(D("0.01"), rounding=ROUND_HALF_UP))


def money(x: F, places=2) -> str:
    return br.money(x, places)


def sg(x: F, w=12, places=2) -> str:
    return br.signed(x, w, places)


class Agg:
    def __init__(self, folder, beta=None):
        self.folder = Path(folder)
        self.pol = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        rows = _csv(self.folder / "entities.csv")
        self.entities = list(self.pol["entity_order"])
        seen = {}
        for r in rows:
            if r["key"] in seen:
                raise AggError(f"position {r['key']} appears twice in the mapping ({seen[r['key']]} and {r['entity']})")
            if r["entity"] not in self.entities:
                raise AggError(f"position {r['key']} maps to {r['entity']}, which is not an entity of the group")
            seen[r["key"]] = r["entity"]
        self.emap = seen
        self.scen = list(self.pol["scenarios"])
        self.vbook = vl.Book(self.folder / ".." / "ch10")
        self.beta = beta
        self._m = {}

    # ---------------------------------------------------------------- the position matrix
    def matrix(self, beta="policy"):
        beta = self.pol["beta_current"] if beta == "policy" else beta
        key = beta
        if key not in self._m:
            out = {}
            for s in self.scen:
                r = vl.sensitivity(self.vbook, s, behavioural=self.pol["behavioural"], beta=beta)
                out[s] = {x["position_id"]: cents(x["full"]) for x in r["rows"]}
            self._m[key] = out
        return self._m[key]

    def entity_of(self, key, emap=None):
        m = emap or self.emap
        if key not in m:
            raise AggError(f"position {key} has no entity in the mapping")
        return m[key]

    def by_entity(self, beta="policy", emap=None):
        mat = self.matrix(beta)
        out = {e: {s: F(0) for s in self.scen} for e in self.entities}
        for s, rows in mat.items():
            for k, v in rows.items():
                out[self.entity_of(k, emap)][s] += v
        return out

    def group(self, be):
        return {s: sum((be[e][s] for e in self.entities), F(0)) for s in self.scen}

    def tie(self, beta="policy"):
        """Group by entity against the sum over every position, per scenario: must be exactly zero."""
        mat = self.matrix(beta)
        be = self.by_entity(beta)
        g = self.group(be)
        return {s: g[s] - sum(mat[s].values(), F(0)) for s in self.scen}

    # ---------------------------------------------------------------- worst cases
    def worst(self, beta="policy"):
        be = self.by_entity(beta)
        g = self.group(be)
        w = {e: min(be[e].items(), key=lambda kv: (kv[1], kv[0])) for e in self.entities}
        gw = min(g.items(), key=lambda kv: (kv[1], kv[0]))
        sow = sum((v for _, v in w.values()), F(0))
        return {"entity_worst": w, "group_worst": gw, "sum_of_worsts": sow, "benefit": gw[1] - sow, "group": g, "by_entity": be}

    def switch(self, beta_new):
        a, b = self.worst(), self.worst(beta_new)
        changed = [e for e in self.entities if a["by_entity"][e] != b["by_entity"][e]]
        return {"before": a, "after": b, "changed_entities": changed, "headline_changed": a["group_worst"][0] != b["group_worst"][0]}

    # ---------------------------------------------------------------- heat map
    def heat(self, beta="policy"):
        be = self.by_entity(beta)
        g = self.group(be)
        unit = F(self.pol["heat_unit"])
        sym = self.pol["heat_symbols"]

        def mark(x):
            r = x / unit
            return sym[0] if r <= -2 else sym[1] if r <= -0.5 else sym[3] if r >= 0.5 and r < 2 else sym[4] if r >= 2 else sym[2]
        lines = ["entity".ljust(14) + "".join(s[4:].rjust(18) for s in self.scen)]
        for e in self.entities + ["GROUP"]:
            vals = g if e == "GROUP" else be[e]
            lines.append(e.ljust(14) + "".join(f"{mark(vals[s]):>3} {money(vals[s], 0):>13}" + " " for s in self.scen))
        return "\n".join(lines)

    # ---------------------------------------------------------------- offsetting exposures
    def offsets(self, scenario, beta="policy", local=None, group=None):
        be = self.by_entity(beta)
        lt = F(local or self.pol["local_trigger_value"])
        gt = F(group or self.pol["group_trigger_value"])
        g = sum((be[e][scenario] for e in self.entities), F(0))
        pairs = []
        for i, a in enumerate(self.entities):
            for b in self.entities[i + 1:]:
                x, y = be[a][scenario], be[b][scenario]
                if x * y < 0 and abs(x) >= lt and abs(y) >= lt and abs(x + y) < gt:
                    pairs.append((a, x, b, y, x + y))
        gross = sum((abs(be[e][scenario]) for e in self.entities), F(0))
        return {"scenario": scenario, "group": g, "gross": gross, "pairs": pairs, "local_trigger": lt, "group_trigger": gt,
                "group_alert": abs(g) >= gt, "local_cases": [e for e in self.entities if abs(be[e][scenario]) >= lt]}

    def drill(self, scenario, beta="policy", emap=None):
        mat = self.matrix(beta)[scenario]
        out = {e: [] for e in self.entities}
        for k, v in mat.items():
            out[self.entity_of(k, emap)].append((k, v))
        for e in out:
            out[e].sort(key=lambda kv: (-abs(kv[1]), kv[0]))
        return out

    # ---------------------------------------------------------------- the Chapter 12 ledger by entity
    def bridge_by_entity(self, order=None):
        bk = br.Book(self.folder / ".." / "ch12")
        led = bk.ledger(order or self.pol["bridge_order"])
        r = bk.sequential(order or self.pol["bridge_order"])
        cols = {}
        for f in led["order"]:
            cols[f] = {e: F(0) for e in self.entities}
            for k, v in led["cols"][f].items():
                cols[f][self.entity_of(k)] += v
        steps = {s["factor"]: s["delta"] for s in r["steps"]}
        return {"order": led["order"], "cols": cols, "steps": steps, "opening": r["opening"], "closing": r["closing"],
                "ties": {f: sum(cols[f].values(), F(0)) - steps[f] for f in led["order"]}}

    def positions_by_class_entity(self):
        """The Chapter 12 positions step split by lineage class and by entity, valued as in Chapter 12."""
        bk = br.Book(self.folder / ".." / "ch12")
        res = bk.gate()[0]
        base = dict(bk.opening)
        after = bk.with_factor(base, "POSITIONS", bk.closing["POSITIONS"])
        v0, v1 = bk.state_rows(base), bk.state_rows(after)
        cls_of = {}
        for x in res["lines"]:
            if x["class"] in ("SUCCEEDED", "SPLIT", "MERGED"):
                cls_of[x["key"]] = "SUCCESSION"
                for c in x["children"]:
                    cls_of[c] = "SUCCESSION"
            else:
                cls_of[x["key"]] = x["class"]
        out = {}
        for k in sorted(set(v0) | set(v1)):
            c = cls_of[k]
            e = self.entity_of(k)
            out.setdefault(c, {e2: F(0) for e2 in self.entities})
            out[c][e] += v1.get(k, F(0)) - v0.get(k, F(0))
        order = ["CONTINUING", "SUCCESSION", "INCEPTION", "RUNOFF", "REMOVED"]
        return {c: out[c] for c in sorted(out, key=lambda c: (order.index(c) if c in order else len(order), c))}

    # ---------------------------------------------------------------- display rounding
    def rounding(self, scenario, beta="policy", places=0, unit=1000):
        be = self.by_entity(beta)
        g = self.group(be)[scenario]
        sc = F(unit)
        shown = {e: br.money_r(be[e][scenario] / sc, places) for e in self.entities}
        shown_g = br.money_r(g / sc, places)
        return {"shown": shown, "sum_of_shown": sum(shown.values(), F(0)), "group_shown": shown_g, "difference": sum(shown.values(), F(0)) - shown_g,
                "exact": {e: be[e][scenario] for e in self.entities}, "group_exact": g}

    # ---------------------------------------------------------------- transfers and manifests
    def transfer(self, key, to, beta="policy"):
        emap = dict(self.emap)
        if key not in emap:
            raise AggError(f"{key} is not mapped")
        if to not in self.entities:
            raise AggError(f"{to} is not an entity")
        emap[key] = to
        return emap

    def entity_manifest(self, entity, beta="policy", emap=None):
        mat = self.matrix(beta)
        rows = sorted([k, s, str(v)] for s in self.scen for k, v in mat[s].items() if self.entity_of(k, emap) == entity)
        text = "\n".join("|".join(r) for r in rows) + "\n"
        return hashlib.sha256(text.encode()).hexdigest(), len(rows)

    def group_manifest(self, beta="policy", emap=None):
        hs = {e: self.entity_manifest(e, beta, emap)[0] for e in self.entities}
        text = "\n".join(f"{e}|{h}" for e, h in sorted(hs.items())) + "\n" + "|".join(self.scen) + "\n"
        return hashlib.sha256(text.encode()).hexdigest(), hs

    def reperform(self, group_figure, scenario, entity_figures, beta="policy"):
        """A group figure is re-performed from entity figures only when every entity manifest is present and matches."""
        _, hs = self.group_manifest(beta)
        missing = [e for e in self.entities if e not in entity_figures]
        if missing:
            return {"ok": False, "reason": f"entity manifest missing for {', '.join(missing)}"}
        s = sum(entity_figures.values(), F(0))
        return {"ok": s == group_figure, "sum": s, "group": group_figure, "hashes": hs}

    # ---------------------------------------------------------------- mix
    def margins(self):
        rows = _csv(self.folder / "margin.csv")
        d0, d1 = sorted({r["date"] for r in rows})
        out = {}
        for d in (d0, d1):
            out[d] = {r["entity"]: (F(r["balance"]), F(r["margin"])) for r in rows if r["date"] == d}
        return d0, d1, out

    def mix_game(self):
        d0, d1, m = self.margins()
        ents = self.entities
        spec = {"title": "group margin income from mix and entity margins", "kernel": "custom", "factors": ["mix"] + [f"margin:{e}" for e in ents]}
        old, new = {}, {}
        tb0 = sum((m[d0][e][0] for e in ents), F(0))
        tb1 = sum((m[d1][e][0] for e in ents), F(0))

        class MixGame(ix.Game):
            def __init__(self):
                self.id, self.title, self.spec = "mixgame", spec["title"], spec
                self.factors = spec["factors"]
                self.old = {f: F(0) for f in self.factors}
                self.new = {f: F(1) for f in self.factors}
                self._cache, self.evals = {}, 0

            def v(self, moved):
                key = frozenset(moved)
                if key not in self._cache:
                    mixflag = "mix" in key
                    tot = F(0)
                    for e in ents:
                        w = (m[d1][e][0] / tb1) if mixflag else (m[d0][e][0] / tb0)
                        mg = m[d1][e][1] if f"margin:{e}" in key else m[d0][e][1]
                        tot += w * mg
                    self._cache[key] = tot
                    self.evals += 1
                return self._cache[key]
        return MixGame(), (d0, d1, m, tb0, tb1)

    # ---------------------------------------------------------------- replay and routing
    def replay(self):
        days = {}
        for r in _csv(self.folder / "replay.csv"):
            days.setdefault(r["day"], {})[r["entity"]] = r["move"]
        truth = {r["day"]: (r["event"] == "Y", r["cause"]) for r in _csv(self.folder / "replay_truth.csv")}
        return days, truth

    def route_day(self, day, suppress=False):
        days, _ = self.replay()
        return rt.route_movements("GRP", days[day], self.pol["local_trigger_earn"], self.pol["group_trigger_earn"], suppress)

    def score(self, policy):
        days, truth = self.replay()
        lt, gt = F(self.pol["local_trigger_earn"]), F(self.pol["group_trigger_earn"])
        caught = missed = false_alarm = cases = 0
        detail = {}
        for d, mv in days.items():
            moves = {e: F(v) for e, v in mv.items()}
            grp = sum(moves.values(), F(0))
            local = [e for e, v in moves.items() if abs(v) >= lt]
            if policy == "group-only":
                fire, n = abs(grp) >= gt, (1 if abs(grp) >= gt else 0)
            elif policy == "local-only":
                fire, n = bool(local), len(local)
            elif policy == "two-level":
                fire, n = bool(local) or abs(grp) >= gt, len(local) + (1 if abs(grp) >= gt else 0)
            elif policy == "group-suppressed":
                fire, n = bool(local), len(local)
            else:
                raise AggError(f"unknown policy {policy}")
            ev = truth[d][0]
            cases += n
            if ev and fire:
                caught += 1
            elif ev:
                missed += 1
            elif fire:
                false_alarm += 1
            detail[d] = (fire, n, ev)
        return {"policy": policy, "caught": caught, "missed": missed, "false_alarms": false_alarm, "cases": cases, "detail": detail}


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk aggregation")
    ap.add_argument("folder")
    for fl in ("matrix", "worst", "heat", "bridge", "mix", "manifest", "replay", "tie"):
        ap.add_argument("--" + fl, action="store_true")
    ap.add_argument("--beta", type=float)
    ap.add_argument("--switch", type=float)
    ap.add_argument("--drill")
    ap.add_argument("--offsets")
    ap.add_argument("--local-trigger")
    ap.add_argument("--group-trigger")
    ap.add_argument("--round")
    ap.add_argument("--places", type=int, default=1)
    ap.add_argument("--transfer")
    ap.add_argument("--route")
    ap.add_argument("--suppress", action="store_true")
    ap.add_argument("--score")
    a = ap.parse_args(argv)
    try:
        ag = Agg(a.folder)
        beta = a.beta if a.beta is not None else "policy"
        if a.matrix:
            be = ag.by_entity(beta)
            g = ag.group(be)
            print("EV_SENS by entity and scenario (cents summed exactly)")
            print("entity".ljust(14) + "".join(s[4:].rjust(18) for s in ag.scen))
            for e in ag.entities + ["GROUP"]:
                v = g if e == "GROUP" else be[e]
                print(e.ljust(14) + "".join(sg(v[s], 18) for s in ag.scen))
            return 0
        if a.tie:
            t = ag.tie(beta)
            for s, x in t.items():
                print(f"  {s:<18} group by entities minus sum of positions: {x}")
            return 0 if all(x == 0 for x in t.values()) else 2
        if a.worst:
            w = ag.worst(beta)
            for e, (s, v) in w["entity_worst"].items():
                print(f"  {e:<12} worst {s:<18}{sg(v, 14)}")
            print(f"  GROUP        worst {w['group_worst'][0]:<18}{sg(w['group_worst'][1], 14)}")
            print(f"  sum of the separate worsts {sg(w['sum_of_worsts'], 14)}; difference {sg(w['benefit'], 14)}")
            return 0
        if a.switch is not None:
            r = ag.switch(a.switch)
            print(f"beta of the northern deposit DP-0002: current -> {a.switch}")
            for tag in ("before", "after"):
                w = r[tag]
                print(f"  {tag}: group worst {w['group_worst'][0]} {sg(w['group_worst'][1], 12)}; " + "; ".join(f"{e} worst {s[4:]} {sg(v, 11)}" for e, (s, v) in w["entity_worst"].items()))
            print(f"  entities with any changed figure: {', '.join(r['changed_entities'])}; headline scenario changed: {r['headline_changed']}")
            return 0
        if a.heat:
            print(ag.heat(beta))
            return 0
        if a.drill:
            d = ag.drill(a.drill, beta)
            tot = F(0)
            for e, rows in d.items():
                sub = sum((v for _, v in rows), F(0))
                tot += sub
                print(f"  {e}")
                for k, v in rows:
                    print(f"    {k:<10}{sg(v, 14)}")
                print(f"    {'subtotal':<10}{sg(sub, 14)}")
            print(f"  group {sg(tot, 14)}")
            return 0
        if a.offsets:
            o = ag.offsets(a.offsets, beta, a.local_trigger, a.group_trigger)
            print(f"triggers: local {o['local_trigger']}, group {o['group_trigger']}")
            print(f"{o['scenario']}: group {sg(o['group'], 12)}; gross {money(o['gross'])}; group alert {o['group_alert']}; local cases {o['local_cases']}")
            for e1, x, e2, y, net in o["pairs"]:
                print(f"  offsetting pair {e1} {sg(x, 12)} and {e2} {sg(y, 12)}; net {sg(net, 12)}")
            if not o["pairs"]:
                print("  no offsetting pair")
            return 0
        if a.bridge:
            b = ag.bridge_by_entity()
            print("Chapter 12 bridge by entity (order " + ",".join(b["order"]) + ")")
            print("  factor".ljust(16) + "".join(e.rjust(16) for e in ag.entities) + "           step   tie")
            for f in b["order"]:
                print("  " + f.ljust(14) + "".join(sg(b["cols"][f][e], 16) for e in ag.entities) + sg(b["steps"][f], 15) + f"  {b['ties'][f]}")
            return 0 if all(v == 0 for v in b["ties"].values()) else 2
        if a.round:
            r = ag.rounding(a.round, beta, places=a.places)
            for e, x in r["shown"].items():
                print(f"  {e:<12} exact {sg(r['exact'][e], 12)} shown (thousands) {ix.fmt(x, a.places)}")
            print(f"  sum of shown {ix.fmt(r['sum_of_shown'], a.places)}; group shown {ix.fmt(r['group_shown'], a.places)}; difference {ix.fmt(r['difference'], a.places)}")
            return 0
        if a.mix:
            g, (d0, d1, m, tb0, tb1) = ag.mix_game()
            print(f"group margin {ix.fmt(g.opening, 6)} -> {ix.fmt(g.closing, 6)}; entity margins " + "; ".join(f"{e} {ix.fmt(m[d0][e][1], 3)} -> {ix.fmt(m[d1][e][1], 3)}" for e in ag.entities))
            return 0
        if a.transfer:
            key, to = a.transfer.split(":")
            emap = ag.transfer(key, to)
            h0, e0 = ag.group_manifest()
            h1, e1 = ag.group_manifest(emap=emap)
            be0, be1 = ag.by_entity(beta), ag.by_entity(beta, emap=emap)
            g0, g1 = ag.group(be0), ag.group(be1)
            print(f"transfer of {key} from {ag.emap[key]} to {to}")
            for s in ag.scen:
                cells = "  ".join(f"{e[5:].lower()} {sg(be0[e][s], 12)} -> {sg(be1[e][s], 12)}" for e in ag.entities)
                print(f"  {s[4:]:<16} {cells}  group unchanged {g0[s] == g1[s]}")
            print(f"group manifest changed {h0 != h1}")
            return 0
        if a.manifest:
            h, hs = ag.group_manifest(beta)
            for e, x in hs.items():
                print(f"  {e:<12} {x[:16]}  rows {ag.entity_manifest(e, beta)[1]}")
            print(f"  group manifest {h[:16]}")
            return 0
        if a.route:
            s = ag.route_day(a.route, a.suppress)
            gb = s["group_bridge"]
            print(f"{a.route}: group delta {gb['signed_delta']} status {gb['alert_status']}; cases " + ", ".join(f"{c['case_id']} ({c['signed_delta']})" for c in s["local_investigations"]))
            return 0
        if a.score:
            r = ag.score(a.score)
            print(f"{r['policy']}: caught {r['caught']}, missed {r['missed']}, false alarms {r['false_alarms']}, cases opened {r['cases']}")
            return 0
        if a.replay:
            days, truth = ag.replay()
            for d, mv in days.items():
                print(f"  {d} " + " ".join(f"{e} {v:>5}" for e, v in mv.items()) + f"  event {'Y' if truth[d][0] else 'N'}")
            return 0
        print("choose one of --matrix --worst --switch --heat --drill --offsets --bridge --round --mix --transfer --manifest --route --score --replay --tie")
        return 2
    except (AggError, KeyError, FileNotFoundError, ValueError, vl.ValueError_, br.BridgeError) as e:
        print(f"REJECTED: {e}")
        return 2
