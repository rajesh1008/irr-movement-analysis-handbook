#!/usr/bin/env python3
"""Duplicate-prose check across every assembled chapter in manuscript/.

Fails if any sentence of 12+ words, or any paragraph of 8+ words, appears more than once anywhere in
the manuscript (output fences and tables ignored). Repeated passages must be removed, not just
excluded from the count. Usage: python3 tools/duplicate_prose_check.py [manuscript]
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def blocks(text):
    text = re.sub(r"~~~.*?~~~", "", text, flags=re.S)
    text = re.sub(r"\x60\x60\x60.*?\x60\x60\x60", "", text, flags=re.S)
    for para in re.split(r"\n\s*\n", text):
        lines = [l for l in para.splitlines() if not l.lstrip().startswith(("|", "#", "---", "title:", "book:", "author:", "part:"))]
        p = " ".join(l.strip() for l in lines).strip()
        if p:
            yield p


def main():
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "manuscript"
    sents, paras = defaultdict(list), defaultdict(list)
    files = sorted(base.rglob("*.md"))
    for f in files:
        for p in blocks(f.read_text(encoding="utf-8")):
            if len(p.split()) >= 8:
                paras[p].append(f.name)
            for s in re.split(r"(?<=[.!?])\s+", p):
                if len(s.split()) >= 12:
                    sents[s.strip()].append(f.name)
    bad_s = {s: v for s, v in sents.items() if len(v) > 1}
    bad_p = {p: v for p, v in paras.items() if len(v) > 1}
    print(f"files {len(files)} | sentences(12+) {len(sents)} | paragraphs(8+) {len(paras)} | "
          f"repeated sentences {len(bad_s)} | repeated paragraphs {len(bad_p)}")
    for s, v in list(bad_s.items())[:5]:
        print("REPEATED:", v, s[:120])
    ok = not bad_s and not bad_p
    print("DUPLICATE PROSE CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
