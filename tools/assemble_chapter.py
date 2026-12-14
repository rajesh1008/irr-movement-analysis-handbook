#!/usr/bin/env python3
"""Assemble a chapter from drafts/<chapter>/*.md, replacing @@RUN: <command>@@ lines with real output.

Every quoted output in the manuscript is produced here, at build time, from the repository itself.
Usage: python3 tools/assemble_chapter.py ch01 manuscript/part1/ch01_opening_bridge.md
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd: str) -> str:
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    p = subprocess.run(cmd, shell=True, cwd=ROOT, env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).rstrip()
    shown = cmd if "irr_walk" not in cmd else "PYTHONPATH=src " + cmd
    return "~~~text\n$ " + shown + "\n" + out + ("\n[exit code " + str(p.returncode) + "]" if p.returncode else "") + "\n~~~"


def main():
    chapter, out = sys.argv[1], Path(sys.argv[2])
    parts = sorted((ROOT / "drafts" / chapter).glob("*.md"))
    text = []
    for p in parts:
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.startswith("@@RUN:") and line.endswith("@@"):
                text.append(run(line[6:-2].strip()))
            else:
                text.append(line)
        text.append("")
    out.write_text("\n".join(text).rstrip() + "\n", encoding="utf-8")
    print(f"assembled {out} from {len(parts)} drafts")


if __name__ == "__main__":
    main()
