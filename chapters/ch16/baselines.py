"""Chapter 16: baselines for anomaly detection (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

A movement is the day-on-day change of a segment's measure. The module compares it with a fixed materiality and with a
robust baseline built from prior comparable closes only: the median and the median absolute deviation (MAD) of at most
`window` earlier movements of the same segment, of the same calendar class (month end or ordinary day), on or after the
segment's latest break in history and within `lookback_days`. The robust score is z = (x - median) / scale with
scale = max(1.4826 x MAD, floor_abs, floor_rel x |median|). When there are too few comparables the score is not computed
(status INSUFFICIENT, NEW-PRODUCT or AFTER-BREAK) and the movement is routed on materiality, never on an infinite score.
Every value is an exact Fraction; display rounds half-up.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from fractions import Fraction as F
from pathlib import Path


class BaselineError(ValueError):
    """The request or the data is not valid."""


def _csv(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def fmt(x, places=2, signed=False) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, str):
        return x
    x = F(x)
    n, den = (x * 10 ** places).numerator, (x * 10 ** places).denominator
    r = (2 * abs(n) + den) // (2 * den)
    r = -r if n < 0 else r
    s = f"{abs(r) // 10 ** places:,}" + (f".{abs(r) % 10 ** places:0{places}d}" if places else "")
    if r < 0:
        s = "-" + s
    elif signed and r > 0:
        s = "+" + s
    return s


def median(xs):
    """Median of a non-empty list of Fractions (mean of the two middle values for an even count)."""
    if not xs:
        raise BaselineError("median of an empty list")
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def mad(xs):
    m = median(xs)
    return median([abs(x - m) for x in xs])


class Baseline:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.pol = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.rows = []
        seen = set()
        for r in _csv(self.folder / "history.csv"):
            k = (r["business_date"], r["segment"])
            if k in seen:
                raise BaselineError(f"duplicate close {k[1]} on {k[0]}")
            seen.add(k)
            self.rows.append({"date": d(r["business_date"]), "segment": r["segment"], "x": F(r["movement"]),
                              "month_end": r["month_end"] == "Y"})
        self.rows.sort(key=lambda r: (r["segment"], r["date"]))
        self.seg = {r["segment"]: r for r in _csv(self.folder / "segments.csv")}
        self.breaks = {}
        for b in _csv(self.folder / "breaks.csv"):
            self.breaks.setdefault(b["segment"], []).append((d(b["break_date"]), b["id"], b["reason"]))
        self.incidents = {(d(r["business_date"]), r["segment"]): r for r in _csv(self.folder / "incidents.csv")}
        self.by_seg = {}
        for r in self.rows:
            self.by_seg.setdefault(r["segment"], []).append(r)
        self.dates = sorted({r["date"] for r in self.rows})
        self.scale_k = F(self.pol["mad_scale"])

    # ------------------------------------------------------------------ comparables
    def row(self, segment, date):
        for r in self.by_seg.get(segment, []):
            if r["date"] == date:
                return r
        raise BaselineError(f"no close for {segment} on {date}")

    def seasonal(self, segment):
        """True when the segment declares a month-end class in segments.csv (seasonal = month_end)."""
        return self.seg[segment].get("seasonal", "none") == "month_end"

    def latest_break(self, segment, date):
        bs = [b for b in self.breaks.get(segment, []) if b[0] <= date]
        return max(bs) if bs else None

    def comparables(self, segment, date, pooled=False, ignore_breaks=False, window=None, lookback=None, month_end=None,
                    exclude_incidents=False):
        """Prior comparable closes: strictly earlier, same class unless pooled, after the latest break, within the lookback."""
        if segment not in self.by_seg:
            raise BaselineError(f"unknown segment {segment}")
        window = window or self.pol["window"]
        lookback = self.pol["lookback_days"] if lookback is None else lookback
        me = self.row(segment, date)["month_end"] if month_end is None else month_end
        pooled = pooled or not self.seasonal(segment)
        br = None if ignore_breaks else self.latest_break(segment, date)
        out = []
        for r in self.by_seg[segment]:
            if r["date"] >= date:
                continue
            if not pooled and r["month_end"] != me:
                continue
            if br and r["date"] < br[0]:
                continue
            if lookback and (date - r["date"]).days > lookback:
                continue
            if exclude_incidents and (r["date"], segment) in self.incidents:
                continue
            out.append(r)
        return out[-window:]

    # ------------------------------------------------------------------ scoring
    def score(self, segment, date, pooled=False, ignore_breaks=False, floors=True, window=None, lookback=None, x=None,
              exclude_incidents=False):
        r = self.row(segment, date)
        x = r["x"] if x is None else F(x)
        comp = self.comparables(segment, date, pooled, ignore_breaks, window, lookback, exclude_incidents=exclude_incidents)
        n = len(comp)
        need = self.pol["min_obs_month_end"] if (r["month_end"] and not pooled and self.seasonal(segment)) else self.pol["min_obs"]
        out = {"segment": segment, "date": date, "x": x, "month_end": r["month_end"], "n": n, "need": need,
               "median": None, "mad": None, "scale": None, "z": None, "status": "OK", "floored": False,
               "first": comp[0]["date"] if comp else None, "last": comp[-1]["date"] if comp else None}
        launch = self.seg[segment]["launch"]
        br = None if ignore_breaks else self.latest_break(segment, date)
        if n < need:
            if launch and (date - d(launch)).days <= self.pol["lookback_days"]:
                out["status"] = "NEW-PRODUCT"
            elif br:
                out["status"] = "AFTER-BREAK"
            else:
                out["status"] = "INSUFFICIENT"
            if n:
                out["median"] = median([c["x"] for c in comp])
                out["mad"] = mad([c["x"] for c in comp])
        else:
            xs = [c["x"] for c in comp]
            m, md = median(xs), mad(xs)
            raw = self.scale_k * md
            out.update(median=m, mad=md)
            if floors:
                fa, fr_ = F(self.seg[segment]["floor_abs"]), F(self.pol["floor_rel"]) * abs(m)
                sc = max(raw, fa, fr_)
                out["floored"] = sc != raw
                out["floor_used"] = "none" if sc == raw else ("floor_abs" if sc == fa else "floor_rel")
                out["scale"] = sc
                if out["floored"]:
                    out["status"] = "FLOORED"
                out["z"] = (x - m) / sc
            else:
                out["scale"] = raw
                if raw == 0:
                    out["z"] = "inf" if x != m else "nan"
                    out["status"] = "ZERO-DISPERSION"
                else:
                    out["z"] = (x - m) / raw
        zf = out["z"] if isinstance(out["z"], F) else None
        za = F(self.pol["z_alert"])
        out["robust_alert"] = zf is not None and abs(zf) >= za or out["z"] == "inf"
        out["fixed_alert"] = abs(x) >= F(self.pol["materiality"])
        scoreable = zf is not None
        out["policy_alert"] = bool((scoreable and abs(zf) >= za) or abs(x) >= F(self.pol["hard_cap"])
                                   or (not scoreable and out["status"] != "ZERO-DISPERSION"
                                       and abs(x) >= F(self.pol["new_product_materiality"])))
        out["incident"] = (date, segment) in self.incidents
        return out

    def day(self, date, **kw):
        return [self.score(r["segment"], date, **kw) for r in self.rows if r["date"] == date]

    # ------------------------------------------------------------------ calibration
    def period(self, start=None, end=None):
        a = d(start or self.pol["calibration_from"])
        b = d(end or self.pol["calibration_to"])
        return [r for r in self.rows if a <= r["date"] <= b]

    def all_scores(self, start=None, end=None, **kw):
        return [self.score(r["segment"], r["date"], **kw) for r in sorted(self.period(start, end), key=lambda r: (r["date"], r["segment"]))]

    @staticmethod
    def tally(scores, flag):
        tp = sum(1 for s in scores if flag(s) and s["incident"])
        fp = sum(1 for s in scores if flag(s) and not s["incident"])
        fn = sum(1 for s in scores if not flag(s) and s["incident"])
        return {"alerts": tp + fp, "tp": tp, "fp": fp, "fn": fn}

    def calibrate(self, scores=None):
        scores = scores or self.all_scores()
        zt = []
        for z in self.pol["z_grid"]:
            zz = F(z)
            zt.append((z, self.tally(scores, lambda s, zz=zz: isinstance(s["z"], F) and abs(s["z"]) >= zz)))
        mt = []
        for m in self.pol["materiality_grid"]:
            mm = F(m)
            mt.append((m, self.tally(scores, lambda s, mm=mm: abs(s["x"]) >= mm)))
        pol = self.tally(scores, lambda s: s["policy_alert"])
        return {"n": len(scores), "incidents": sum(1 for s in scores if s["incident"]), "z": zt, "materiality": mt,
                "policy": pol}


# ---------------------------------------------------------------------- printing
def zs(z):
    return fmt(z, 2, signed=True) if isinstance(z, F) else ("n/a" if z is None else z)


def line(s):
    return (f"{s['date']} {s['segment']:<10}{'ME' if s['month_end'] else '  '} x {fmt(s['x'], 2, True):>14}  n {s['n']:>2}"
            f"  median {fmt(s['median'], 2, True):>13}  MAD {fmt(s['mad'], 2):>10}  scale {fmt(s['scale'], 2):>10}"
            f"  z {zs(s['z']):>9}  {s['status']:<12} robust {'ALERT' if s['robust_alert'] else '-':<5}"
            f" fixed {'ALERT' if s['fixed_alert'] else '-':<5} policy {'ALERT' if s['policy_alert'] else '-':<5}"
            f"{'  [incident]' if s['incident'] else ''}")


def chart(cal, width=40):
    out = ["alert calibration chart, robust score thresholds (calibration period, "
           f"{cal['n']} segment-days, {cal['incidents']} labelled incidents)",
           "  |z| >=   alerts  caught  false  missed   bar (# caught, . false alarm)"]
    for z, t in cal["z"]:
        bar = ("#" * t["tp"] + "." * t["fp"])[:width]
        out.append(f"  {z:>6} {t['alerts']:>8} {t['tp']:>7} {t['fp']:>6} {t['fn']:>7}   {bar}")
    out.append("fixed materiality thresholds")
    out.append("  |x| >=   alerts  caught  false  missed   bar")
    for m, t in cal["materiality"]:
        bar = ("#" * t["tp"] + "." * t["fp"])[:width] + ("+" if t["tp"] + t["fp"] > width else "")
        out.append(f"  {int(m):>8,} {t['alerts']:>6} {t['tp']:>7} {t['fp']:>6} {t['fn']:>7}   {bar}")
    p = cal["policy"]
    out.append(f"book policy (robust 3.5, hard cap, materiality for unscoreable): alerts {p['alerts']} caught {p['tp']} "
               f"false {p['fp']} missed {p['fn']}")
    return "\n".join(out)


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="irr_walk baselines")
    ap.add_argument("folder")
    ap.add_argument("--day")
    ap.add_argument("--score", help="SEGMENT@DATE")
    ap.add_argument("--series", help="SEGMENT[:FROM:TO]")
    ap.add_argument("--comparables", help="SEGMENT@DATE")
    ap.add_argument("--pooled", action="store_true")
    ap.add_argument("--ignore-breaks", action="store_true")
    ap.add_argument("--no-floor", action="store_true")
    ap.add_argument("--window", type=int)
    ap.add_argument("--lookback", type=int)
    ap.add_argument("--exclude-incidents", action="store_true")
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--incidents", action="store_true")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--alerts", action="store_true", help="list every alert of the calibration period")
    a = ap.parse_args(argv)
    try:
        b = Baseline(a.folder)
        kw = dict(pooled=a.pooled, ignore_breaks=a.ignore_breaks, floors=not a.no_floor, window=a.window, lookback=a.lookback,
                  exclude_incidents=a.exclude_incidents)
        if a.summary:
            print(f"history {b.dates[0]} to {b.dates[-1]}: {len(b.dates)} business days, {len(b.rows)} segment closes")
            for s, rs in b.by_seg.items():
                me = sum(1 for r in rs if r["month_end"])
                print(f"  {s:<10} closes {len(rs):>4} (month ends {me})  first {rs[0]['date']}  last {rs[-1]['date']}"
                      f"  breaks {[x[1] for x in b.breaks.get(s, [])]}  launch {b.seg[s]['launch'] or '-'}")
            print(f"labelled incidents: {len(b.incidents)}")
            return 0
        if a.comparables:
            s, dd = a.comparables.split("@")
            comp = b.comparables(s, d(dd), a.pooled, a.ignore_breaks, a.window, a.lookback)
            print(f"comparables for {s} on {dd} ({'pooled' if a.pooled else 'same class'}; {len(comp)} closes)")
            for c in comp:
                print(f"  {c['date']} {'ME' if c['month_end'] else '  '} {fmt(c['x'], 2, True):>14}")
            return 0
        if a.score:
            s, dd = a.score.split("@")
            print(line(b.score(s, d(dd), **kw)))
            return 0
        if a.day:
            for s in b.day(d(a.day), **kw):
                print(line(s))
            return 0
        if a.series:
            parts = a.series.split(":")
            s = parts[0]
            lo = d(parts[1]) if len(parts) > 1 else b.dates[0]
            hi = d(parts[2]) if len(parts) > 2 else b.dates[-1]
            for r in b.by_seg[s]:
                if lo <= r["date"] <= hi:
                    print(line(b.score(s, r["date"], **kw)))
            return 0
        if a.calibrate:
            print(chart(b.calibrate(b.all_scores(**kw))))
            return 0
        if a.alerts:
            for s in b.all_scores(**kw):
                if s["robust_alert"] or s["fixed_alert"] or s["policy_alert"]:
                    print(line(s))
            return 0
        if a.incidents:
            for (dd, s), r in sorted(b.incidents.items()):
                sc = b.score(s, dd, **kw)
                print(f"{r['id']} {dd} {s:<10} {r['description']}")
                print("    " + line(sc)[11:])
            return 0
        ap.error("choose an action")
    except BaselineError as e:
        print(f"REJECTED: {e}")
        return 2
    return 0
