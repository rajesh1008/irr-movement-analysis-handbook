#!/usr/bin/env python3
"""Reproducible narrative-only word count, by two independent methods.

Excluded from the count: YAML front matter; fenced and indented code; tables; HTML comments;
regions between <!-- wc:exclude-start --> and <!-- wc:exclude-end -->; headings (navigation);
captions (Figure/Table/Listing/Exhibit N...); prompts (blockquotes starting 'Prompt'); images;
link-only navigation lines; sections titled References, Bibliography, Further reading,
Questions, Answers, Exercises, Question bank, Answer key, Production notes, Navigation,
Front/Back matter, Log(s), Changelog, Evidence log; repeated paragraphs (8+ words, counted once).

Method A: line-oriented state machine; tokens = alphanumeric runs joined by ' . - inside a word.
Method B: whole-text regex stripping then blank-line blocks; tokens = whitespace split, keeping
tokens with at least one letter or digit. The two are written independently; agreement within
2 percent is the spot-check criterion.

Usage: python3 tools/wordcount.py [paths...] [--report evidence/wordcount_report.json]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

BT = "\x60"
EXCLUDED_TITLES = re.compile(
    r"^(references|bibliography|further reading|questions?|answers?|exercises?|question bank|"
    r"answer key|assessor key|production notes?|navigation|front matter|back matter|logs?|changelog|evidence log|"
    r"part\s+\d+\s+examination|examination|final defence)\b", re.I)
EXAM_H1 = re.compile(r"^#\s+(?:part\s+\d+\s+examination|examination|final\s+defence)\b", re.I)
EXAM_MARKER = re.compile(r"<!--\s*wc:exclude-start\s+(?:part\d+-examination|examination|final-defence)\b", re.I)
EXAM_FILENAME = re.compile(r"(?:^|[/_-])(?:part\d+[_-])?exam(?:ination)?(?:[_.-]|$)", re.I)


def is_examination_document(text: str, path: Path | None = None) -> bool:
    """Return True if the whole file is an examination or assessor-key document.

    Whole examination files must contribute zero to both word counters, regardless of
    whether introductory text sits outside exclusion markers, whether the file was
    renamed, or whether an answer was copied into it.
    """
    if path is not None and EXAM_FILENAME.search(path.name):
        return True
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for ln in lines[1:40]:
            s = ln.strip()
            if s in ("---", "..."):
                break
            if re.match(r"^(?:kind|type|document_type)\s*:\s*['\"]?(?:examination|exam|assessor[_ -]?key)['\"]?$", s, re.I):
                return True
    for ln in lines[:40]:
        s = ln.strip()
        if EXAM_H1.match(s) or EXAM_MARKER.search(s):
            return True
    return False
CAPTION = re.compile(r"^\s*(\*{1,2}|_)?(figure|fig\.|table|listing|exhibit)\s+[\w.\-]+[:.]", re.I)
PROMPT = re.compile(r"^\s*>\s*(\*\*)?(prompt|system prompt|user prompt)\b", re.I)
NAV = re.compile(r"^\s*(\[[^\]]*\]\([^)]*\)\s*[|\u00b7\-]?\s*)+$")
EXCL_START, EXCL_END = "<!-- wc:exclude-start", "<!-- wc:exclude-end"
TOKEN_A = re.compile(r"[A-Za-z0-9]+(?:['\u2019.\-][A-Za-z0-9]+)*")
INLINE_CODE = re.compile(BT + "[^" + BT + "]*" + BT)


def _title(t: str) -> str:
    return re.sub(r"^[\dA-Za-z]*[\d.]+\s+", "", t.strip()).strip("*_ ")


def _inline_a(text: str) -> str:
    text = INLINE_CODE.sub(" ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    return re.sub(r"<[^>]+>", " ", text)


def method_a(text: str, path: Path | None = None):
    if is_examination_document(text, path):
        return 0, {"examination_document": 1}
    lines = text.splitlines()
    start, stats = 0, Counter()
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                start = j + 1
                stats["front_matter"] += 1
                break
    paras, cur = [], []
    fence = None
    in_comment = excl = in_prompt = False
    skip_level = None

    def flush():
        if cur:
            paras.append(" ".join(cur))
            cur.clear()

    for line in lines[start:]:
        s = line.strip()
        if fence:
            if s.startswith(fence):
                fence = None
            continue
        if s.startswith(BT * 3) or s.startswith("~~~"):
            flush(); fence = s[:3]; stats["code_blocks"] += 1
            continue
        if excl:
            if s.startswith(EXCL_END):
                excl = False
            continue
        if s.startswith(EXCL_START):
            flush(); excl = True; stats["excluded_regions"] += 1
            continue
        if in_comment:
            if "-->" in s:
                in_comment = False
            continue
        if s.startswith("<!--"):
            flush()
            if "-->" not in s:
                in_comment = True
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            flush(); level = len(m.group(1)); stats["headings"] += 1
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None and EXCLUDED_TITLES.match(_title(m.group(2))):
                skip_level = level; stats["excluded_sections"] += 1
            continue
        if skip_level is not None:
            continue
        if not s:
            flush(); in_prompt = False
            continue
        if in_prompt:
            continue
        if s.startswith("|"):
            flush(); stats["table_lines"] += 1
            continue
        if (line.startswith("    ") or line.startswith("\t")) and not cur:
            stats["indented_code_lines"] += 1
            continue
        if PROMPT.match(s):
            flush(); in_prompt = True; stats["prompts"] += 1
            continue
        if CAPTION.match(s) or NAV.match(s) or s.startswith("!["):
            flush(); stats["captions_nav_images"] += 1
            continue
        cur.append(s)
    flush()
    seen, words = set(), 0
    for p in paras:
        toks = TOKEN_A.findall(_inline_a(p))
        key = " ".join(t.lower() for t in toks)
        if len(toks) >= 8 and key in seen:
            stats["repeated_paragraphs"] += 1
            continue
        seen.add(key)
        words += len(toks)
    return words, dict(stats)


def method_b(text: str, path: Path | None = None):
    if is_examination_document(text, path):
        return 0
    t = text.replace("\r\n", "\n")
    t = re.sub(r"\A---\n.*?\n(?:---|\.\.\.)\n", "\n", t, flags=re.S)
    t = re.sub(r"^[ \t]*(" + BT + r"{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[^\n]*$", "\n", t, flags=re.S | re.M)
    t = re.sub(r"<!-- wc:exclude-start.*?<!-- wc:exclude-end[^>]*-->", "\n", t, flags=re.S)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    kept, skip = [], None
    for block in re.split(r"\n[ \t]*\n", t):
        body = []
        for ln in block.split("\n"):
            h = re.match(r"^ {0,3}(#+)[ \t]+(.+)$", ln)
            if h:
                lvl = len(h.group(1))
                if skip is not None and lvl <= skip:
                    skip = None
                if skip is None and EXCLUDED_TITLES.match(_title(h.group(2))):
                    skip = lvl
                if body:
                    kept.append(body); body = []
                continue
            if skip is None:
                body.append(ln)
        if body and skip is None:
            kept.append(body)
    words, seen = 0, set()
    for body in kept:
        body = [b for b in body if b.strip()]
        if not body:
            continue
        first = body[0].strip()
        if first.startswith("|") or first.startswith("![") or PROMPT.match(first) or CAPTION.match(first) or NAV.match(first):
            continue
        if all(b.startswith("    ") or b.startswith("\t") for b in body):
            continue
        joined = " ".join(b.strip() for b in body)
        parts = joined.split(BT)
        joined = " ".join(parts[0::2])                       # drop inline code spans
        joined = re.sub(r"\]\([^)]*\)", " ", joined)          # drop link targets
        joined = re.sub(r"https?://\S+", " ", joined)
        toks = [w for w in joined.split() if re.search(r"[A-Za-z0-9]", w)]
        norm = " ".join(re.sub(r"[^a-z0-9]", "", w.lower()) for w in toks)
        if len(toks) >= 8 and norm in seen:
            continue
        seen.add(norm)
        words += len(toks)
    return words


def count_file(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    a, stats = method_a(text, path=path)
    b = method_b(text, path=path)
    return {"path": str(path), "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "method_a_words": a, "method_b_words": b,
            "difference_pct": round(abs(a - b) / max(a, b, 1) * 100, 3), "method_a_exclusions": stats}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", default=["manuscript"])
    ap.add_argument("--report", default="evidence/wordcount_report.json")
    ap.add_argument("--tolerance-pct", type=float, default=2.0)
    a = ap.parse_args(argv)
    files = []
    for p in map(Path, a.paths):
        files += sorted(p.rglob("*.md")) if p.is_dir() else [p]
    rows = [count_file(p) for p in files]
    ta = sum(r["method_a_words"] for r in rows)
    tb = sum(r["method_b_words"] for r in rows)
    diff = round(abs(ta - tb) / max(ta, tb, 1) * 100, 3)
    rep = {"generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
           "tool": "tools/wordcount.py", "target_total_words": 750000,
           "files": rows, "total_method_a": ta, "total_method_b": tb, "total_difference_pct": diff,
           "agreement_tolerance_pct": a.tolerance_pct, "agreement_pass": diff <= a.tolerance_pct,
           "progress_vs_target_pct": round(ta / 750000 * 100, 3)}
    out = Path(a.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    md = ["# Word count report", "", f"Generated {rep['generated_at']} by tools/wordcount.py", "",
          "| file | method A | method B | diff % |", "|---|---:|---:|---:|"]
    md += [f"| {r['path']} | {r['method_a_words']} | {r['method_b_words']} | {r['difference_pct']} |" for r in rows]
    md += [f"| **total** | **{ta}** | **{tb}** | **{diff}** |", "",
           f"Agreement within {a.tolerance_pct}%: {'PASS' if rep['agreement_pass'] else 'FAIL'}"]
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['path']}: method_a={r['method_a_words']} method_b={r['method_b_words']} diff={r['difference_pct']}%")
    print(f"TOTAL method_a={ta} method_b={tb} diff={diff}% agreement={'PASS' if rep['agreement_pass'] else 'FAIL'}")
    return 0 if rep["agreement_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
