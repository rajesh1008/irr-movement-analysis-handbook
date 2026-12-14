"""Chapter 26: implausibly quiet day — stale-feed detection and staged evidence reveal
(The Interest Rate Risk Movement Analysis Handbook, Rajesh Ranjan Mahapatra).

Constructs and audits three flat business dates with identical displayed movements (0.00 across
all five segments):
  - 2027-02-15 (DAY-HOLIDAY): legitimate public holiday on CAL-XTS -> NO_ACTION_HOLIDAY
  - 2027-02-16 (DAY-GENUINE-FLAT): open business day, fresh curve vintage & distinct payload hash,
    independent benchmark move < 0.5 bp, zero net position change -> CONFIRM_GENUINE_FLAT
  - 2027-02-17 (DAY-FROZEN-REPLAY): open business day, replayed/cached curve payload hash and
    stale vintage timestamp while independent benchmark moved +18.0 bp -> BLOCK_STALE_REPLAY_ESCALATE

Every numeric comparison uses exact Fraction arithmetic; payload hashes use canonical SHA-256.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "ch26"

SEG = ("BOND-HTM", "DEP-SIGHT", "DEP-TERM", "MTG-FIXED", "SME-LOAN")
FLAT_DAYS = ("DAY-HOLIDAY", "DAY-GENUINE-FLAT", "DAY-FROZEN-REPLAY")

ACTION_INDETERMINATE = "INDETERMINATE"
ACTION_HOLD_CHECK_CALENDAR = "HOLD_CHECK_CALENDAR"
ACTION_PROVISIONAL_FLAT = "PROVISIONAL_FLAT_VERIFY_OBS"
ACTION_HOLD_STALE_VERIFY_MARKET = "HOLD_STALE_FEED_VERIFY_MARKET"
ACTION_NO_ACTION_HOLIDAY = "NO_ACTION_HOLIDAY"
ACTION_CONFIRM_GENUINE_FLAT = "CONFIRM_GENUINE_FLAT"
ACTION_BLOCK_STALE_REPLAY = "BLOCK_STALE_REPLAY_ESCALATE"
ACTION_INVESTIGATE_FLAT = "INVESTIGATE_UNEXPLAINED_FLAT"
ACTION_HOLD_HOLIDAY_ANOMALY = "HOLD_HOLIDAY_ANOMALY"


class QuietDayError(ValueError):
    """Raised when quiet-day fixture data or arguments are invalid."""


def fr(x) -> F:
    if isinstance(x, F):
        return x
    return F(str(x).strip())


def _date(s) -> dt.date:
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(str(s).strip())


def _ts(s) -> dt.datetime:
    return s if isinstance(s, dt.datetime) else dt.datetime.fromisoformat(str(s).strip())


def fmt(x: F, places: int = 2, signed: bool = False) -> str:
    """Half-up decimal formatting of an exact Fraction (display only)."""
    scaled = x * (10 ** places)
    n, d = scaled.numerator, scaled.denominator
    r = (2 * abs(n) + d) // (2 * d)
    r = -r if n < 0 else r
    whole = abs(r) // (10 ** places)
    frac = abs(r) % (10 ** places)
    s = f"{whole:,}" + (f".{frac:0{places}d}" if places else "")
    if r < 0:
        return "-" + s
    if signed and r > 0:
        return "+" + s
    return s


def canonical_curve_hash(quotes: dict[str, F]) -> str:
    """Deterministic SHA-256 of canonical tenor|exact_rate pairs sorted by tenor."""
    lines = []
    for tenor in sorted(quotes):
        val = fr(quotes[tenor])
        rep = str(val.numerator) if val.denominator == 1 else f"{val.numerator}/{val.denominator}"
        lines.append(f"{tenor}|{rep}")
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _displayed_signature(rows: list[dict], places: int = 2) -> str:
    """Canonical signature of the displayed headline table for equality proofs."""
    parts = []
    for r in sorted(rows, key=lambda x: x["segment"]):
        parts.append(
            f"{r['segment']}|{fmt(r['opening'], places)}|{fmt(r['closing'], places)}|{fmt(r['movement'], places)}"
        )
    return ";".join(parts)


class QuietDayDetector:
    """Stale-feed detector with four-stage evidence reveal."""

    def __init__(self, folder: Path | str = DEFAULT_DATA_DIR):
        self.folder = Path(folder)
        self.policy = json.loads((self.folder / "policy.json").read_text(encoding="utf-8"))
        self.calendar_cfg = json.loads((self.folder / "calendar.json").read_text(encoding="utf-8"))
        self.segments = tuple(self.policy["segments"])
        self.flat_tolerance_bp = fr(self.policy["flat_tolerance_bp"])
        self.stale_external_move_bp = fr(self.policy["stale_external_move_bp"])
        self.display_places = int(self.policy.get("display_places", 2))
        self.weekend = tuple(self.calendar_cfg["weekend"])
        self.holidays = {_date(k): v for k, v in self.calendar_cfg["holidays"].items()}

        self.snapshots: dict[str, list[dict]] = {}
        self.day_dates: dict[str, dt.date] = {}
        self.date_to_day: dict[dt.date, str] = {}
        with open(self.folder / "snapshots.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                day_id = r["day_id"].strip()
                bdate = _date(r["business_date"])
                rec = {
                    "day_id": day_id,
                    "business_date": bdate,
                    "segment": r["segment"].strip(),
                    "opening": fr(r["opening"]),
                    "closing": fr(r["closing"]),
                    "movement": fr(r["movement"]),
                }
                self.snapshots.setdefault(day_id, []).append(rec)
                self.day_dates[day_id] = bdate
                self.date_to_day[bdate] = day_id

        self.day_order = sorted(self.day_dates, key=lambda d: self.day_dates[d])

        self.curve_payloads: dict[str, dict[str, F]] = {}
        self.curve_ids: dict[str, str] = {}
        with open(self.folder / "curve_payloads.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                day_id = r["day_id"].strip()
                self.curve_ids[day_id] = r["curve_id"].strip()
                self.curve_payloads.setdefault(day_id, {})[r["tenor"].strip()] = fr(r["rate_pct"])

        self.vintages: dict[str, dict] = {}
        with open(self.folder / "market_vintages.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                day_id = r["day_id"].strip()
                self.vintages[day_id] = {
                    "day_id": day_id,
                    "business_date": _date(r["business_date"]),
                    "curve_id": r["curve_id"].strip(),
                    "vintage_ts": _ts(r["vintage_ts"]),
                    "feed_status": r["feed_status"].strip(),
                    "cache_hit": r["cache_hit"].strip().upper() == "Y",
                    "payload_hash": r["payload_hash"].strip(),
                    "prior_day_id": r["prior_day_id"].strip() or None,
                    "trades_booked": int(r["trades_booked"]),
                    "net_position_change": fr(r["net_position_change"]),
                }

        self.independent_obs: dict[str, dict] = {}
        with open(self.folder / "independent_obs.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                day_id = r["day_id"].strip()
                self.independent_obs[day_id] = {
                    "day_id": day_id,
                    "business_date": _date(r["business_date"]),
                    "benchmark_id": r["benchmark_id"].strip(),
                    "benchmark_rate_pct": fr(r["benchmark_rate_pct"]),
                    "obs_move_bp": fr(r["obs_move_bp"]),
                    "market_open": r["market_open"].strip().upper() == "Y",
                    "source": r["source"].strip(),
                }

    def resolve_day_id(self, identifier: str) -> str:
        """Accept either a day_id (DAY-HOLIDAY) or an ISO date (2027-02-15)."""
        key = identifier.strip()
        if key in self.snapshots:
            return key
        try:
            d = _date(key)
        except ValueError as exc:
            raise QuietDayError(f"unknown day identifier: {identifier}") from exc
        if d in self.date_to_day:
            return self.date_to_day[d]
        raise QuietDayError(f"no snapshot found for date: {identifier}")

    # ------------------------------------------------------------------ calendar
    def holiday_name(self, d: dt.date | str) -> str | None:
        d = _date(d)
        if d.weekday() in self.weekend:
            return d.strftime("%A")
        return self.holidays.get(d)

    def is_business_day(self, d: dt.date | str) -> bool:
        return self.holiday_name(d) is None

    def previous_business_date(self, d: dt.date | str) -> dt.date:
        cur = _date(d) - dt.timedelta(days=1)
        while not self.is_business_day(cur):
            cur -= dt.timedelta(days=1)
        return cur

    # ------------------------------------------------------------------ validation
    def validate(self) -> list[tuple[str, str]]:
        issues: list[tuple[str, str]] = []
        for day_id in self.day_order:
            rows = self.snapshots[day_id]
            seen_segs = {r["segment"] for r in rows}
            if seen_segs != set(self.segments):
                issues.append(("SEGMENTS", f"{day_id}: expected {sorted(self.segments)}, got {sorted(seen_segs)}"))
            for r in rows:
                if r["closing"] - r["opening"] != r["movement"]:
                    issues.append(
                        ("WALK-IDENTITY", f"{day_id} {r['segment']}: closing - opening != movement")
                    )
            if day_id not in self.vintages:
                issues.append(("MISSING-VINTAGE", f"{day_id}: missing market_vintages row"))
            else:
                v = self.vintages[day_id]
                comp = canonical_curve_hash(self.curve_payloads.get(day_id, {}))
                if comp != v["payload_hash"]:
                    issues.append(
                        ("HASH-MISMATCH", f"{day_id}: computed {comp[:12]} != recorded {v['payload_hash'][:12]}")
                    )
                if v["prior_day_id"] and v["prior_day_id"] not in self.vintages:
                    issues.append(("BAD-PRIOR", f"{day_id}: unknown prior_day_id {v['prior_day_id']}"))
            if day_id not in self.independent_obs:
                issues.append(("MISSING-OBS", f"{day_id}: missing independent_obs row"))
        return issues

    # ------------------------------------------------------------------ stage evidence
    def headline(self, day_id: str) -> dict:
        day_id = self.resolve_day_id(day_id)
        rows = sorted(self.snapshots[day_id], key=lambda r: self.segments.index(r["segment"]))
        total_open = sum((r["opening"] for r in rows), F(0))
        total_close = sum((r["closing"] for r in rows), F(0))
        total_move = sum((r["movement"] for r in rows), F(0))
        all_zero = all(r["movement"] == 0 for r in rows)
        return {
            "day_id": day_id,
            "business_date": self.day_dates[day_id].isoformat(),
            "segments": rows,
            "total_opening": total_open,
            "total_closing": total_close,
            "total_movement": total_move,
            "all_zero_movements": all_zero,
            "displayed_signature": _displayed_signature(rows, self.display_places),
        }

    def market_vintage(self, day_id: str) -> dict:
        day_id = self.resolve_day_id(day_id)
        v = self.vintages[day_id]
        quotes = self.curve_payloads[day_id]
        computed_hash = canonical_curve_hash(quotes)
        prior_id = v["prior_day_id"]
        prior_hash = self.vintages[prior_id]["payload_hash"] if prior_id else None
        prior_quotes = self.curve_payloads[prior_id] if prior_id else None
        if prior_quotes:
            max_curve_move_bp = max(abs(quotes[t] - prior_quotes[t]) * F(100) for t in quotes)
        else:
            max_curve_move_bp = F(0)
        vintage_date = v["vintage_ts"].date()
        return {
            "day_id": day_id,
            "business_date": v["business_date"].isoformat(),
            "curve_id": v["curve_id"],
            "vintage_ts": v["vintage_ts"].isoformat(),
            "vintage_date": vintage_date.isoformat(),
            "vintage_matches_date": vintage_date == v["business_date"],
            "feed_status": v["feed_status"],
            "cache_hit": v["cache_hit"],
            "recorded_hash": v["payload_hash"],
            "computed_hash": computed_hash,
            "hash_integrity_ok": computed_hash == v["payload_hash"],
            "prior_day_id": prior_id,
            "prior_hash": prior_hash,
            "hash_changed": (prior_hash is None) or (computed_hash != prior_hash),
            "trades_booked": v["trades_booked"],
            "net_position_change": v["net_position_change"],
            "max_curve_move_bp": max_curve_move_bp,
        }

    def calendar_check(self, day_id: str) -> dict:
        day_id = self.resolve_day_id(day_id)
        bdate = self.day_dates[day_id]
        vdate = self.vintages[day_id]["vintage_ts"].date()
        prev_bday = self.previous_business_date(bdate)
        hname = self.holiday_name(bdate)
        return {
            "day_id": day_id,
            "calendar_id": self.calendar_cfg["calendar_id"],
            "business_date": bdate.isoformat(),
            "is_business_day": hname is None,
            "holiday_name": hname,
            "previous_business_date": prev_bday.isoformat(),
            "vintage_matches_prior_bday": vdate == prev_bday,
        }

    def independent_observation(self, day_id: str) -> dict:
        day_id = self.resolve_day_id(day_id)
        obs = self.independent_obs[day_id]
        abs_move = abs(obs["obs_move_bp"])
        return {
            "day_id": day_id,
            "business_date": obs["business_date"].isoformat(),
            "benchmark_id": obs["benchmark_id"],
            "benchmark_rate_pct": obs["benchmark_rate_pct"],
            "obs_move_bp": obs["obs_move_bp"],
            "abs_obs_move_bp": abs_move,
            "market_open": obs["market_open"],
            "within_flat_tolerance": abs_move < self.flat_tolerance_bp,
            "exceeds_stale_threshold": abs_move >= self.stale_external_move_bp,
            "source": obs["source"],
        }

    def evaluate_stage(self, day_id: str, stage: int) -> dict:
        if stage not in (1, 2, 3, 4):
            raise QuietDayError(f"stage must be 1, 2, 3 or 4 (got {stage})")
        day_id = self.resolve_day_id(day_id)
        hl = self.headline(day_id)
        base = {
            "day_id": day_id,
            "business_date": hl["business_date"],
            "stage": stage,
            "stage_name": self.policy["stages"][str(stage)],
            "all_zero_movements": hl["all_zero_movements"],
        }

        if not hl["all_zero_movements"]:
            return {
                **base,
                "action": "NORMAL_MOVEMENT_WALK",
                "classification": "NON_FLAT_DAY",
                "decisive": True,
                "evidence_used": ["headline"],
                "reason": "Non-zero movements present; route through standard daily walk.",
            }

        # Stage 1: Headline only — impossible to separate holiday, genuine flat, or frozen replay
        if stage == 1:
            return {
                **base,
                "action": ACTION_INDETERMINATE,
                "classification": "INDETERMINATE",
                "decisive": False,
                "evidence_used": ["headline"],
                "remaining_hypotheses": ["LEGITIMATE_HOLIDAY", "GENUINE_FLAT", "FROZEN_REPLAY"],
                "reason": (
                    "Headline shows 0.00 movement across all 5 segments; identical displayed "
                    "numbers cannot distinguish a holiday, a genuine flat day, or a frozen replay."
                ),
            }

        mv = self.market_vintage(day_id)
        fresh_feed = (
            mv["vintage_matches_date"]
            and mv["hash_changed"]
            and mv["hash_integrity_ok"]
            and not mv["cache_hit"]
        )

        # Stage 2: + Market vintage & curve payload hash
        if stage == 2:
            if fresh_feed and mv["net_position_change"] == 0:
                return {
                    **base,
                    "action": ACTION_PROVISIONAL_FLAT,
                    "classification": "PROVISIONAL_GENUINE_FLAT",
                    "decisive": False,
                    "evidence_used": ["headline", "market_vintage"],
                    "remaining_hypotheses": ["GENUINE_FLAT", "SUBTLE_STALE_FEED"],
                    "reason": (
                        f"Fresh vintage {mv['vintage_ts']} with updated curve hash "
                        f"{mv['computed_hash'][:12]} and zero net position change; verify against "
                        "calendar and independent external market observation."
                    ),
                }
            return {
                **base,
                "action": ACTION_HOLD_CHECK_CALENDAR,
                "classification": "REPEATED_FEED_PENDING_CALENDAR",
                "decisive": False,
                "evidence_used": ["headline", "market_vintage"],
                "remaining_hypotheses": ["LEGITIMATE_HOLIDAY", "FROZEN_REPLAY"],
                "reason": (
                    f"Prior curve hash repeated (vintage {mv['vintage_date']}, cache_hit={mv['cache_hit']}); "
                    "cannot distinguish a legitimate holiday carry from a frozen replay without the calendar."
                ),
            }

        cal = self.calendar_check(day_id)

        # Stage 3: + Business calendar (CAL-XTS)
        if stage == 3:
            if not cal["is_business_day"]:
                if cal["vintage_matches_prior_bday"] and not mv["hash_changed"] and mv["trades_booked"] == 0:
                    return {
                        **base,
                        "action": ACTION_NO_ACTION_HOLIDAY,
                        "classification": "LEGITIMATE_HOLIDAY",
                        "decisive": True,
                        "evidence_used": ["headline", "market_vintage", "calendar"],
                        "remaining_hypotheses": ["LEGITIMATE_HOLIDAY"],
                        "reason": (
                            f"{cal['business_date']} is a listed holiday ({cal['holiday_name']}) on "
                            f"{cal['calendar_id']}; prior business day ({cal['previous_business_date']}) "
                            "curve hash carry and zero trades are expected."
                        ),
                    }
                return {
                    **base,
                    "action": ACTION_HOLD_HOLIDAY_ANOMALY,
                    "classification": "HOLIDAY_ANOMALY",
                    "decisive": False,
                    "evidence_used": ["headline", "market_vintage", "calendar"],
                    "remaining_hypotheses": ["HOLIDAY_ANOMALY"],
                    "reason": "Non-business day with unexpected vintage or trade activity.",
                }
            if not fresh_feed:
                return {
                    **base,
                    "action": ACTION_HOLD_STALE_VERIFY_MARKET,
                    "classification": "STALE_FEED_DETECTED",
                    "decisive": False,
                    "evidence_used": ["headline", "market_vintage", "calendar"],
                    "remaining_hypotheses": ["FROZEN_REPLAY"],
                    "reason": (
                        f"{cal['business_date']} is an open business day on {cal['calendar_id']} but "
                        f"market feed replayed stale vintage {mv['vintage_date']} (cache_hit={mv['cache_hit']}, "
                        "hash unchanged); hold pack and check independent market observation for severity."
                    ),
                }
            return {
                **base,
                "action": ACTION_PROVISIONAL_FLAT,
                "classification": "PROVISIONAL_GENUINE_FLAT",
                "decisive": False,
                "evidence_used": ["headline", "market_vintage", "calendar"],
                "remaining_hypotheses": ["GENUINE_FLAT", "UNEXPLAINED_FLAT"],
                "reason": (
                    f"{cal['business_date']} is an open business day with fresh vintage and updated hash; "
                    "await independent market observation to confirm market was genuinely quiet."
                ),
            }

        # Stage 4: + Independent external market observation
        obs = self.independent_observation(day_id)
        if not cal["is_business_day"]:
            if cal["vintage_matches_prior_bday"] and not mv["hash_changed"] and mv["trades_booked"] == 0:
                return {
                    **base,
                    "action": ACTION_NO_ACTION_HOLIDAY,
                    "classification": "LEGITIMATE_HOLIDAY",
                    "decisive": True,
                    "evidence_used": ["headline", "market_vintage", "calendar", "independent_obs"],
                    "remaining_hypotheses": ["LEGITIMATE_HOLIDAY"],
                    "reason": (
                        f"Confirmed holiday ({cal['holiday_name']}) on {cal['calendar_id']}; external "
                        f"benchmark closed (move {fmt(obs['obs_move_bp'], 2, True)} bp). No action required."
                    ),
                }
            return {
                **base,
                "action": ACTION_HOLD_HOLIDAY_ANOMALY,
                "classification": "HOLIDAY_ANOMALY",
                "decisive": True,
                "evidence_used": ["headline", "market_vintage", "calendar", "independent_obs"],
                "remaining_hypotheses": ["HOLIDAY_ANOMALY"],
                "reason": "Holiday anomaly persists after full evidence check.",
            }

        if not fresh_feed:
            return {
                **base,
                "action": ACTION_BLOCK_STALE_REPLAY,
                "classification": "FROZEN_REPLAY",
                "decisive": True,
                "evidence_used": ["headline", "market_vintage", "calendar", "independent_obs"],
                "remaining_hypotheses": ["FROZEN_REPLAY"],
                "reason": (
                    f"Open business day {cal['business_date']} replayed cached prior-day curve "
                    f"({mv['curve_id']}, vintage {mv['vintage_ts']}, hash {mv['computed_hash'][:12]}) "
                    f"while independent benchmark {obs['benchmark_id']} moved "
                    f"{fmt(obs['obs_move_bp'], 2, True)} bp (>= {fmt(self.stale_external_move_bp, 1)} bp threshold). "
                    "Block pack publication and escalate stale-feed incident."
                ),
            }

        if obs["within_flat_tolerance"] and mv["net_position_change"] == 0:
            return {
                **base,
                "action": ACTION_CONFIRM_GENUINE_FLAT,
                "classification": "GENUINE_FLAT",
                "decisive": True,
                "evidence_used": ["headline", "market_vintage", "calendar", "independent_obs"],
                "remaining_hypotheses": ["GENUINE_FLAT"],
                "reason": (
                    f"Open business day {cal['business_date']} has fresh vintage {mv['vintage_ts']}, "
                    f"distinct curve hash {mv['computed_hash'][:12]}, zero net position change, and "
                    f"independent benchmark move {fmt(obs['obs_move_bp'], 2, True)} bp "
                    f"(< {fmt(self.flat_tolerance_bp, 1)} bp tolerance). Genuine quiet day confirmed."
                ),
            }

        return {
            **base,
            "action": ACTION_INVESTIGATE_FLAT,
            "classification": "UNEXPLAINED_FLAT",
            "decisive": True,
            "evidence_used": ["headline", "market_vintage", "calendar", "independent_obs"],
            "remaining_hypotheses": ["UNEXPLAINED_FLAT"],
            "reason": (
                f"Feed appeared fresh on {cal['business_date']}, yet external benchmark moved "
                f"{fmt(obs['obs_move_bp'], 2, True)} bp while displayed movements stayed 0.00; investigate."
            ),
        }

    def staged_reveal(self, day_id: str) -> dict:
        day_id = self.resolve_day_id(day_id)
        stages = [self.evaluate_stage(day_id, s) for s in (1, 2, 3, 4)]
        final_action = stages[-1]["action"]
        earliest_final_stage = next(s["stage"] for s in stages if s["action"] == final_action)
        return {
            "day_id": day_id,
            "business_date": self.day_dates[day_id].isoformat(),
            "stages": stages,
            "final_action": final_action,
            "final_classification": stages[-1]["classification"],
            "earliest_final_stage": earliest_final_stage,
        }

    def classify(self, day_id: str) -> dict:
        return self.evaluate_stage(day_id, 4)

    def compare_flat_days(self, day_ids: tuple[str, ...] = FLAT_DAYS) -> dict:
        headlines = [self.headline(d) for d in day_ids]
        signatures = {h["displayed_signature"] for h in headlines}
        reveals = [self.staged_reveal(d) for d in day_ids]
        return {
            "days": list(day_ids),
            "displayed_identical": len(signatures) == 1,
            "displayed_signature": next(iter(signatures)) if len(signatures) == 1 else "DIFFERENT",
            "all_zero_movements": all(h["all_zero_movements"] for h in headlines),
            "stage_1_actions": {r["day_id"]: r["stages"][0]["action"] for r in reveals},
            "stage_2_actions": {r["day_id"]: r["stages"][1]["action"] for r in reveals},
            "stage_3_actions": {r["day_id"]: r["stages"][2]["action"] for r in reveals},
            "stage_4_actions": {r["day_id"]: r["stages"][3]["action"] for r in reveals},
            "earliest_final_stages": {r["day_id"]: r["earliest_final_stage"] for r in reveals},
            "distinct_final_actions": len({r["final_action"] for r in reveals}),
        }

    def all_days(self, include_prior: bool = False) -> list[dict]:
        ids = self.day_order if include_prior else [d for d in self.day_order if d in FLAT_DAYS]
        return [self.staged_reveal(d) for d in ids]


def _json_default(obj):
    if isinstance(obj, F):
        return str(obj.numerator) if obj.denominator == 1 else f"{obj.numerator}/{obj.denominator}"
    if isinstance(obj, (dt.date, dt.datetime)):
        return obj.isoformat()
    raise TypeError(f"Not JSON serialisable: {type(obj)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="irr_walk quiet-day",
        description="Chapter 26: stale-feed detector and staged evidence reveal for flat days",
    )
    ap.add_argument("folder", nargs="?", default=str(DEFAULT_DATA_DIR), help="path to Chapter 26 data folder")
    ap.add_argument("--day", help="inspect a single day by day_id or YYYY-MM-DD")
    ap.add_argument("--all-days", action="store_true", help="evaluate all three flat days")
    ap.add_argument("--staged", action="store_true", help="show all four stages of evidence reveal")
    ap.add_argument("--compare-flat", action="store_true", help="compare the three identical-display flat days")
    ap.add_argument("--verify", action="store_true", help="validate fixture integrity and hashes")
    ap.add_argument("--strict", action="store_true", help="exit 2 if any evaluated day is a stale replay or invalid")
    ap.add_argument("--json", action="store_true", help="emit JSON output")
    args = ap.parse_args(argv)

    det = QuietDayDetector(args.folder)
    exit_code = 0

    if args.verify:
        issues = det.validate()
        if args.json:
            print(json.dumps({"valid": not issues, "issues": issues}, indent=2))
        else:
            print("VALIDATION: CLEAN" if not issues else f"VALIDATION: {len(issues)} ISSUE(S)")
            for code, msg in issues:
                print(f"  {code}: {msg}")
        if issues and args.strict:
            return 2
        if not (args.day or args.all_days or args.compare_flat or args.staged):
            return 2 if issues else 0

    if args.compare_flat:
        cmp = det.compare_flat_days()
        if args.json:
            print(json.dumps(cmp, indent=2, default=_json_default))
        else:
            print(f"Displayed numbers identical across {len(cmp['days'])} flat days: {cmp['displayed_identical']}")
            print(f"All 5 segments show 0.00 movement: {cmp['all_zero_movements']}")
            for d in cmp["days"]:
                print(
                    f"  {d:<18} S1={cmp['stage_1_actions'][d]:<15} S2={cmp['stage_2_actions'][d]:<27} "
                    f"S3={cmp['stage_3_actions'][d]:<30} S4={cmp['stage_4_actions'][d]} "
                    f"(earliest_final=S{cmp['earliest_final_stages'][d]})"
                )
        if args.strict and ACTION_BLOCK_STALE_REPLAY in cmp["stage_4_actions"].values():
            exit_code = 2
        return exit_code

    targets: list[str]
    if args.day:
        try:
            targets = [det.resolve_day_id(args.day)]
        except QuietDayError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    else:
        targets = list(FLAT_DAYS)

    results = [det.staged_reveal(d) for d in targets]
    if args.json:
        out = results if len(results) > 1 or args.all_days else results[0]
        print(json.dumps(out, indent=2, default=_json_default))
    else:
        for r in results:
            print(
                f"{r['day_id']} ({r['business_date']}): {r['final_action']} "
                f"[earliest_final=Stage {r['earliest_final_stage']}]"
            )
            if args.staged:
                for st in r["stages"]:
                    print(f"  Stage {st['stage']} ({st['stage_name']}): {st['action']} | {st['reason']}")

    if args.strict and any(r["final_action"] == ACTION_BLOCK_STALE_REPLAY for r in results):
        return 2
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
