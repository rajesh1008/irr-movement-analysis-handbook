#!/usr/bin/env python3
"""Chapter 16 probes (The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Usage: PYTHONPATH=src python3 labs/ch16_baselines.py PROBE
Probes: fixed lookahead by-hand scale windows masking zero floors seasonal season-test sparse break new-product
        acceptance chart choose blind retail key-answers
Reads data/ch16. Synthetic.
"""
import statistics
import sys
from datetime import date
from fractions import Fraction as F
from pathlib import Path

from irr_walk import baselines as bl

ROOT = Path(__file__).resolve().parents[1]
B = bl.Baseline(ROOT / "data" / "ch16")
fmt, zs = bl.fmt, bl.zs
D = date.fromisoformat


def fixed():
    m = F(B.pol["materiality"])
    print(f"fixed materiality {fmt(m, 0)} XTS on the calibration period {B.pol['calibration_from']} to {B.pol['calibration_to']}")
    sc = B.period()
    hits = [r for r in sc if abs(r["x"]) >= m]
    print(f"  segment-days {len(sc)}; alerts {len(hits)}")
    for r in hits:
        inc = B.incidents.get((r["date"], r["segment"]))
        print(f"    {r['date']} {r['segment']:<10} {fmt(r['x'], 2, True):>14} {'month end' if r['month_end'] else 'ordinary day':<13}"
              f" {inc['id'] if inc else 'not an incident'}")
    print("  labelled incidents in the period and what the fixed threshold did:")
    for (dd, s), inc in sorted(B.incidents.items()):
        if D(B.pol["calibration_from"]) <= dd <= D(B.pol["calibration_to"]):
            x = B.row(s, dd)["x"]
            print(f"    {inc['id']} {s:<10} {fmt(x, 2, True):>14}  {'ALERT' if abs(x) >= m else 'missed'}")


def lookahead():
    s, dd = "MTG-FIXED", D("2027-01-20")
    prior = [r["x"] for r in B.comparables(s, dd)]
    rows = B.by_seg[s]
    i = [k for k, r in enumerate(rows) if r["date"] == dd][0]
    centred = [r["x"] for r in rows[i - 10:i + 10]]
    x = B.row(s, dd)["x"]
    for name, xs in (("prior comparable closes only (20 before the day)", prior),
                     ("centred window: 10 before, the day itself and 9 after", centred)):
        m, md = bl.median(xs), bl.mad(xs)
        sc = max(B.scale_k * md, F(B.seg[s]["floor_abs"]))
        print(f"{name}: median {fmt(m, 2, True)}, MAD {fmt(md, 2)}, scale {fmt(sc, 2)}, z {zs((x - m) / sc)}")
    print(f"  the centred window contains {sum(1 for r in rows[i - 10:i + 10] if r['date'] > dd)} closes that were not known on {dd}")


def by_hand():
    xs = [F(v) for v in (-1200, -800, -500, -300, 100, 400, 25000)]
    print("seven movements:", ", ".join(fmt(x, 0, True) for x in xs))
    mean = sum(xs, F(0)) / len(xs)
    sd = F(statistics.stdev([float(x) for x in xs])).limit_denominator(100)
    m = bl.median(xs)
    devs = sorted(abs(x - m) for x in xs)
    print(f"  mean {fmt(mean, 2, True)}; sample standard deviation {fmt(sd, 2)}")
    print(f"  median {fmt(m, 0, True)}; absolute deviations from it, sorted: {', '.join(fmt(v, 0) for v in devs)}")
    print(f"  MAD {fmt(bl.mad(xs), 0)}; scaled MAD 1.4826 x MAD = {fmt(B.scale_k * bl.mad(xs), 2)}")
    x = F(25000)
    print(f"  score of +25,000 against all seven: mean/sd {fmt((x - mean) / sd, 2, True)}; median/scaled MAD {fmt((x - m) / (B.scale_k * bl.mad(xs)), 2, True)}")
    six = xs[:6]
    print(f"  without the outlier: mean {fmt(sum(six, F(0)) / 6, 2, True)}, median {fmt(bl.median(six), 0, True)}, MAD {fmt(bl.mad(six), 0)}")


def scale():
    q = statistics.NormalDist().inv_cdf(0.75)
    print(f"third quartile of the standard normal: {q:.6f}; its reciprocal {1 / q:.6f}; the book uses {B.pol['mad_scale']}")
    import random
    rng = random.Random(16)
    xs = [F(round(rng.gauss(0, 1000), 2)) for _ in range(2000)]
    sd = statistics.pstdev([float(x) for x in xs])
    print(f"2,000 seeded normal draws with standard deviation 1,000: sample sd {sd:,.2f}; 1.4826 x MAD {float(B.scale_k * bl.mad(xs)):,.2f}")
    ys = xs[:1900] + [F(50000)] * 100
    sd2 = statistics.pstdev([float(x) for x in ys])
    print(f"replace 5% of them with +50,000: sample sd {sd2:,.2f}; 1.4826 x MAD {float(B.scale_k * bl.mad(ys)):,.2f}")


def windows():
    print("window length against detection (calibration period, floors on)")
    print("  window  alerts caught false missed   z INC-0120   z INC-1215")
    for w in (5, 10, 20, 40, 60):
        sc = B.all_scores(window=w)
        t = B.tally(sc, lambda s: isinstance(s["z"], F) and abs(s["z"]) >= F(B.pol["z_alert"]))
        a = B.score("MTG-FIXED", D("2027-01-20"), window=w)
        b = B.score("MTG-FIXED", D("2026-12-15"), window=w)
        print(f"  {w:>6} {t['alerts']:>7} {t['tp']:>6} {t['fp']:>5} {t['fn']:>6} {zs(a['z']):>12} {zs(b['z']):>12}")


def masking():
    s = "DEP-SIGHT"
    print("days after INC-1014 (-150,000.00 on 2026-10-14): robust score against a mean and standard deviation score")
    print("  date         x               robust z  robust z (incident excluded)  mean/sd z  mean/sd z (excluded)")
    for dd in ("2026-10-15", "2026-10-16", "2026-10-19", "2026-10-20"):
        dd = D(dd)
        r = B.score(s, dd)
        r2 = B.score(s, dd, exclude_incidents=True)
        out = []
        for ex in (False, True):
            xs = [float(c["x"]) for c in B.comparables(s, dd, exclude_incidents=ex)]
            out.append((float(r["x"]) - statistics.mean(xs)) / statistics.stdev(xs))
        print(f"  {dd} {fmt(r['x'], 2, True):>14} {zs(r['z']):>10} {zs(r2['z']):>18} {out[0]:>22.2f} {out[1]:>16.2f}")
    xs = [float(c["x"]) for c in B.comparables(s, D("2026-10-15"))]
    xe = [float(c["x"]) for c in B.comparables(s, D("2026-10-15"), exclude_incidents=True)]
    print(f"  window on 2026-10-15: sd with the incident {statistics.stdev(xs):,.2f}, without {statistics.stdev(xe):,.2f};"
          f" MAD with {fmt(bl.mad([F(x) for x in map(str, xs)]), 2)}, without {fmt(bl.mad([F(x) for x in map(str, xe)]), 2)}")
    sim = F(-150000)
    a = B.score(s, D("2026-10-15"), x=sim)
    print(f"  a repeat of -150,000.00 on 2026-10-15 would score {zs(a['z'])} on the robust baseline;"
          f" mean/sd z {(-150000 - statistics.mean(xs)) / statistics.stdev(xs):.2f}")


def zero():
    dd = D("2027-01-13")
    for fl in (False, True):
        r = B.score("BOND-HTM", dd, floors=fl)
        print(("without floors: " if not fl else "with floors:    ") + bl.line(r))
    print("  comparables of BOND-HTM:", sorted({fmt(c["x"], 2) for c in B.comparables("BOND-HTM", dd)}))
    for x in ("350", "2000", "-1750"):
        r = B.score("BOND-HTM", dd, x=x)
        print(f"  a movement of {fmt(F(x), 2, True):>10} would score {zs(r['z'])} ({'alert' if r['robust_alert'] else 'no alert'})")


def floors():
    print("effect of the floors over the calibration period, by segment")
    print("  segment     days floored  of which floor_abs  floor_rel   alerts with floors  alerts without floors")
    sc_on = B.all_scores()
    sc_off = B.all_scores(floors=False)
    za = F(B.pol["z_alert"])
    for s in B.by_seg:
        on = [x for x in sc_on if x["segment"] == s]
        off = [x for x in sc_off if x["segment"] == s]
        fl = [x for x in on if x["floored"]]
        a_on = sum(1 for x in on if isinstance(x["z"], F) and abs(x["z"]) >= za)
        a_off = sum(1 for x in off if (isinstance(x["z"], F) and abs(x["z"]) >= za) or x["z"] == "inf")
        print(f"  {s:<10} {len(fl):>5} {sum(1 for x in fl if x['floor_used'] == 'floor_abs'):>16} "
              f"{sum(1 for x in fl if x['floor_used'] == 'floor_rel'):>10} {a_on:>14} {a_off:>20}")


def seasonal():
    for dd in ("2027-01-29", "2026-12-31", "2026-11-30"):
        for pooled in (False, True):
            r = B.score("DEP-SIGHT", D(dd), pooled=pooled)
            print(("seasonal class: " if not pooled else "pooled:         ") + bl.line(r))
    r = B.score("DEP-SIGHT", D("2027-02-01"), pooled=True)
    print("first day after the month end, pooled window: " + bl.line(r)[11:])
    me = [c for c in B.comparables("DEP-SIGHT", D("2027-01-28"), pooled=True)]
    print(f"  pooled window of 2027-01-28 holds {sum(1 for c in me if c['month_end'])} month-end close(s) among {len(me)}")


def season_test():
    print("is the month end a different population? (all closes before 2027-01-29)")
    print("  segment     n(ME)  median ME       n(ord)  median ord     scale ord    gap/scale  declared")
    for s, rs in B.by_seg.items():
        rs = [r for r in rs if r["date"] < D("2027-01-29")]
        me = [r["x"] for r in rs if r["month_end"]]
        od = [r["x"] for r in rs if not r["month_end"]]
        if len(me) < 3 or len(od) < 8:
            print(f"  {s:<10} {len(me):>5}  too few closes to test")
            continue
        m1, m0 = bl.median(me), bl.median(od)
        sc = max(B.scale_k * bl.mad(od), F(B.seg[s]["floor_abs"]))
        print(f"  {s:<10} {len(me):>5} {fmt(m1, 2, True):>12} {len(od):>8} {fmt(m0, 2, True):>12} {fmt(sc, 2):>12} "
              f"{fmt(abs(m1 - m0) / sc, 2):>10}  {B.seg[s]['seasonal']}")


def sparse():
    s, dd = "SME-LOAN", D("2026-11-20")
    comp = B.comparables(s, dd)
    print(f"{s} reports on Fridays only; comparables for {dd}: {len(comp)} closes from {comp[0]['date']} to {comp[-1]['date']}"
          f" ({(dd - comp[0]['date']).days} calendar days)")
    for lb in (190, 120, 60, 28):
        r = B.score(s, dd, lookback=lb)
        print(f"  lookback {lb:>3} days: n {r['n']:>2} status {r['status']:<12} z {zs(r['z'])}")
    r = B.score("MTG-FIXED", dd)
    print(f"  a daily segment on the same date: MTG-FIXED window from {r['first']} to {r['last']} ({(dd - r['first']).days} calendar days)")


def brk():
    s = "DEP-TERM"
    print(f"{s}: {B.breaks[s][0][1]} on {B.breaks[s][0][0]} ({B.breaks[s][0][2]})")
    pre = [r["x"] for r in B.by_seg[s] if r["date"] < D("2026-11-02")]
    post = [r["x"] for r in B.by_seg[s] if D("2026-11-02") <= r["date"] <= D("2027-01-29")]
    print(f"  before: n {len(pre)} median {fmt(bl.median(pre), 2, True)} scaled MAD {fmt(B.scale_k * bl.mad(pre), 2)}")
    print(f"  after:  n {len(post)} median {fmt(bl.median(post), 2, True)} scaled MAD {fmt(B.scale_k * bl.mad(post), 2)}")
    print("  date        x              break respected               break ignored")
    for r0 in B.by_seg[s]:
        if D("2026-11-02") <= r0["date"] <= D("2026-11-20"):
            a = B.score(s, r0["date"])
            b = B.score(s, r0["date"], ignore_breaks=True)
            print(f"  {r0['date']} {fmt(r0['x'], 2, True):>12}  {a['status']:<12} z {zs(a['z']):>7}  {'ALERT' if a['policy_alert'] else '-':<5}"
                  f"  {b['status']:<6} z {zs(b['z']):>7} {'ALERT' if b['robust_alert'] else '-'}")
    for ib in (False, True):
        sc = [x for x in B.all_scores(start="2026-11-02", end="2027-01-29", ignore_breaks=ib) if x["segment"] == s]
        print(f"  {'break ignored' if ib else 'break respected'}: robust alerts after the break {sum(1 for x in sc if x['robust_alert'])},"
              f" policy alerts {sum(1 for x in sc if x['policy_alert'])}, unscored days {sum(1 for x in sc if x['z'] is None)}")


def new_product():
    s = "MTG-GREEN"
    for r0 in B.by_seg[s]:
        r = B.score(s, r0["date"])
        print(bl.line(r))
    peer = B.score("MTG-FIXED", D("2027-02-01"))
    ratio = F(B.seg[s]["balance"]) / F(B.seg["MTG-FIXED"]["balance"])
    sc = peer["scale"] * ratio
    print(f"counterexample, borrowed scale: peer MTG-FIXED scale {fmt(peer['scale'], 2)} x balance ratio {fmt(ratio, 4)} = {fmt(sc, 2)};"
          f" z of +22,000.00 against a zero median {fmt(F(22000) / sc, 2, True)}")
    print(f"  new-product materiality {fmt(F(B.pol['new_product_materiality']), 0)}: +22,000.00 is "
          f"{'above' if F(22000) >= F(B.pol['new_product_materiality']) else 'below'} it; min_obs {B.pol['min_obs']}")
    d8 = B.by_seg[s][0]["date"]
    print(f"  first scoreable date if the product keeps reporting daily: the {B.pol['min_obs'] + 1}th close after {d8}")


def acceptance():
    for name, (s, dd) in (("rare correct signal", ("MTG-FIXED", "2027-01-20")), ("frequent seasonal change", ("DEP-SIGHT", "2027-01-29"))):
        r = B.score(s, D(dd))
        print(f"{name}: " + bl.line(r))
    m = F(B.pol["materiality"])
    me = [r for r in B.by_seg["DEP-SIGHT"] if r["month_end"] and r["date"] <= D("2027-01-29")]
    print(f"DEP-SIGHT month ends to 2027-01-29: {len(me)}; at or above the fixed materiality: {sum(1 for r in me if abs(r['x']) >= m)};"
          f" robust alerts on them: {sum(1 for r in me if B.score('DEP-SIGHT', r['date'])['robust_alert'])}")
    big = [r for r in B.by_seg["MTG-FIXED"] if abs(r["x"]) >= 20000 and r["date"] <= D("2027-01-29")]
    print(f"MTG-FIXED closes beyond 20,000 in absolute value to 2027-01-29: {[(str(r['date']), fmt(r['x'], 2, True)) for r in big]}")
    r = B.score("DEP-SIGHT", D("2027-01-29"), pooled=True)
    print("the seasonal change against a pooled window: " + bl.line(r)[11:])


def chart():
    print(bl.chart(B.calibrate()))


def choose():
    cal = B.calibrate()
    months = 7
    print(f"calibration period of {months} months; incidents {cal['incidents']}")
    print("  |z| >=  alerts/month  false/month  missed   hypothetical cost (45 min x 3.00 per alert; 25,000 per miss)")
    for z, t in cal["z"]:
        cost = t["alerts"] * 45 * 3 + t["fn"] * 25000
        print(f"  {z:>6} {t['alerts'] / months:>12.2f} {t['fp'] / months:>12.2f} {t['fn']:>7}   {cost:>10,}")
    print("  missed at every threshold from 2.5 upwards:", [k[1] + ' ' + str(k[0]) for k, v in B.incidents.items()
                                                          if D(B.pol['calibration_from']) <= k[0] <= D(B.pol['calibration_to'])
                                                          and abs(B.score(k[1], k[0])['z']) < F('2.5')])


def blind():
    for iid in ("INC-1215", "INC-0201"):
        (dd, s), inc = [(k, v) for k, v in B.incidents.items() if v["id"] == iid][0]
        r = B.score(s, dd)
        print(f"{iid} ({inc['description']}): " + bl.line(r)[11:])
    print("neither score reaches 3.5; both are labelled incidents; the evidence that finds them is in the feeds (Chapter 17)")


def retail():
    """Domestic retail setting: which assumption dominates the residual alerts? Count alerts by segment and cause label."""
    sc = B.all_scores()
    za = F(B.pol["z_alert"])
    print("policy alerts by segment over the calibration period")
    for s in B.by_seg:
        al = [x for x in sc if x["segment"] == s and x["policy_alert"]]
        print(f"  {s:<10} {len(al):>3}  " + ", ".join(f"{x['date']}{'*' if x['incident'] else ''}" for x in al))
    print("  (* = labelled incident)")
    pooled = B.all_scores(pooled=True)
    print(f"if DEP-SIGHT were not declared seasonal: policy alerts {sum(1 for x in pooled if x['policy_alert'])} against "
          f"{sum(1 for x in sc if x['policy_alert'])}; robust alerts {sum(1 for x in pooled if isinstance(x['z'], F) and abs(x['z']) >= za)} "
          f"against {sum(1 for x in sc if isinstance(x['z'], F) and abs(x['z']) >= za)}")


def key_answers():
    for s, dd in (("MTG-FIXED", "2027-01-29"), ("SME-LOAN", "2027-01-29"), ("DEP-TERM", "2026-11-13"), ("DEP-SIGHT", "2026-11-30")):
        print(bl.line(B.score(s, D(dd))))
    r = B.score("DEP-TERM", D("2026-11-13"), ignore_breaks=True)
    print("ignoring the break: " + bl.line(r)[11:])
    xs = [F(v) for v in (-2100, -1900, -1500, -1400, -1100, -600, 14800, 900)]
    print(f"key G1 data: median {fmt(bl.median(xs), 2, True)} MAD {fmt(bl.mad(xs), 2)} scaled {fmt(B.scale_k * bl.mad(xs), 4)}")
    r = B.score("DEP-SIGHT", D("2027-01-29"), x="455000")
    print("a month end of +455,000 on 2027-01-29: " + bl.line(r)[11:])
    r = B.score("DEP-SIGHT", D("2027-01-29"), x="330000")
    print("blind retest, a month end of +330,000 on 2027-01-29: " + bl.line(r)[11:])
    r = B.score("MTG-FIXED", D("2027-01-20"), window=5)
    print("INC-0120 with window 5: " + bl.line(r)[11:])


PROBES = {"fixed": fixed, "lookahead": lookahead, "by-hand": by_hand, "scale": scale, "windows": windows, "masking": masking,
          "zero": zero, "floors": floors, "seasonal": seasonal, "season-test": season_test, "sparse": sparse, "break": brk,
          "new-product": new_product, "acceptance": acceptance, "chart": chart, "choose": choose, "blind": blind,
          "retail": retail, "key-answers": key_answers}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PROBES:
        print("usage: labs/ch16_baselines.py " + "|".join(PROBES))
        sys.exit(2)
    PROBES[sys.argv[1]]()
