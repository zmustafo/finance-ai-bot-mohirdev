#!/usr/bin/env python3
"""Prompt score trend from ai-log/sessions/*.md.

Reads lines like "**Score:** 3/5 — Clarity 3 · Context 2 · Goal 4 · Constraints 3"
and prints, per day: number of prompts, average score and average per dimension.

Usage:  python3 scripts/prompt_stats.py
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORE = re.compile(r"\*\*Score:\*\*\s*(\d)(?:\s*/\s*5)?(.*)")
DIM = re.compile(r"(Clarity|Context|Goal|Constraints)\s*(\d)")
DIMS = ["Clarity", "Context", "Goal", "Constraints"]


def avg(xs):
    return f"{sum(xs) / len(xs):.1f}" if xs else "-"


def main() -> None:
    files = sorted(glob.glob(os.path.join(ROOT, "ai-log", "sessions", "????-??-??.md")))
    rows, all_scores = [], []
    for path in files:
        scores, dims = [], {d: [] for d in DIMS}
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = SCORE.search(line)
                if not m:
                    continue
                scores.append(int(m.group(1)))
                for name, val in DIM.findall(m.group(2)):
                    dims[name].append(int(val))
        if scores:
            all_scores.extend(scores)
            day = os.path.basename(path)[:-3]
            rows.append([day, str(len(scores)), avg(scores)] + [avg(dims[d]) for d in DIMS])

    if not rows:
        print("No scored prompts yet in ai-log/sessions/.")
        return
    header = ["Date", "Prompts", "Avg"] + DIMS
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print(f"\nTotal prompts: {len(all_scores)} · overall average: {avg(all_scores)}/5")
    if len(rows) >= 2:
        print(f"First day: {rows[0][2]} → last day: {rows[-1][2]}")


if __name__ == "__main__":
    main()
