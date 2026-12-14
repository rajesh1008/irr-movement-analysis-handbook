#!/usr/bin/env python3
"""Per-section Method A word counts for a manuscript chapter (splits on '## ' headings).

Usage: python3 tools/section_counts.py manuscript/partN/chXX_*.md
Prints one row per section: number, title, Method A words (excluded sections print '-').
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wordcount import method_a, EXCLUDED_TITLES, _title  # noqa: E402


def sections(text):
    out, cur, head = [], [], None
    for line in text.splitlines():
        if line.startswith("## "):
            out.append((head, "\n".join(cur)))
            head, cur = line[3:].strip(), [line]
        else:
            cur.append(line)
    out.append((head, "\n".join(cur)))
    return out


def main(path):
    text = Path(path).read_text(encoding="utf-8")
    narrative = []
    for head, body in sections(text):
        if head is None:
            print(f"| front | (front matter) | {method_a(body)[0]} |")
            continue
        m = re.match(r"^([\d.]+)\s+(.*)$", head)
        num, title = (m.group(1), m.group(2)) if m else ("", head)
        if EXCLUDED_TITLES.match(_title(head)):
            print(f"| {num} | {title} | - |")
        else:
            w = method_a(body)[0]
            narrative.append(w)
            print(f"| {num} | {title} | {w} |")
    if narrative:
        print(f"min {min(narrative)} max {max(narrative)} sections {len(narrative)}")


if __name__ == "__main__":
    main(sys.argv[1])
