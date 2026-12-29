"""Banned-word check for narration (docs/video-authoring.md, the narration style guide).

Usage: python scripts/check_narration.py [video.yaml ...]   (default: every videos/*/video.yaml)

Reads each beat's `text` (narration) and the old closing card's `text`, and fails (exit 1) on any banned word, opener, closer, phrasing, rhetorical
question, filler or exclamation mark. "Now, let's…" and "Here we can see…" are allowed once
per video. Rhetorical triplets can't be caught by a pattern; reviewers catch those.

The Revision 3 rules ("made-up", "learner", "a fictional steel mill", stack caveats, the
Revision 3 slides) are checked by `demo-videos validate` (pipeline/demo_videos/rules.py), with
rule ids and per-beat opt-outs; see docs/video-authoring.md, "Revision 3".
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

# (label, pattern). Patterns are case-insensitive and matched on whitespace-normalized text.
BANNED: list[tuple[str, str]] = [
    ("seamless", r"\bseamless(ly)?\b"),
    ("powerful", r"\bpowerful\b"),
    ("robust", r"\brobust\b"),
    ("leverage", r"\bleverag(e|es|ed|ing)\b"),
    ("unlock", r"\bunlock(s|ed|ing)?\b"),
    ("empower", r"\bempower(s|ed|ing)?\b"),
    ("streamline", r"\bstreamlin(e|es|ed|ing)\b"),
    ("elevate", r"\belevat(e|es|ed|ing)\b"),
    ("cutting-edge", r"\bcutting[- ]edge\b"),
    ("game-changer", r"\bgame[- ]?changer(s)?\b"),
    ("delve", r"\bdelv(e|es|ed|ing)\b"),
    ("dive in / dive into", r"\bdiv(e|es|ing)\s+in(to)?\b"),
    ("journey", r"\bjourney(s)?\b"),
    ("landscape", r"\blandscape(s)?\b"),
    ("effortless", r"\beffortless(ly)?\b"),
    ("In today's…", r"\bin today['’]s\b"),
    ("Whether you're…", r"\bwhether you['’]re\b"),
    ("That's it!", r"\bthat['’]s it\s*!"),
    ("And that's not all", r"\band that['’]s not all\b"),
    ("not only X but also Y", r"\bnot only\b.*\bbut also\b"),
    ("It's not just X, it's Y", r"\bit['’]s not just\b"),
    ("Ever wondered…?", r"\bever wondered\b"),
    ("But what if…?", r"\bbut what if\b"),
    ("simply", r"\bsimply\b"),
    ("just", r"\bjust\b"),
    ("easily", r"\beasily\b"),
    ("basically", r"\bbasically\b"),
    ("exclamation mark", r"!"),
]
# Allowed at most once per video.
ONCE: list[tuple[str, str]] = [
    ("Now, let's…", r"\bnow,?\s+let['’]s\b"),
    ("Here we can see…", r"\bhere we can see\b"),
]


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def narration(path: Path) -> list[tuple[str, str]]:
    """(where, text) for every narrated text in a video.yaml."""
    data = _load(path)
    out: list[tuple[str, str]] = []
    for scene in data.get("scenes") or []:
        for beat in scene.get("beats") or []:
            if isinstance(beat.get("text"), str):
                out.append((f"{scene.get('id')}/{beat.get('id')}", beat["text"]))
    closing = data.get("closing") or {}
    if isinstance(closing.get("text"), str):
        out.append(("closing", closing["text"]))
    return out


def check(path: Path) -> list[str]:
    hits: list[str] = []
    once: dict[str, list[str]] = {label: [] for label, _ in ONCE}
    for where, text in narration(path):
        flat = " ".join(text.split())
        for label, pat in BANNED:
            if re.search(pat, flat, re.IGNORECASE):
                hits.append(f"{path}: {where}: banned {label!r}: {flat}")
        for label, pat in ONCE:
            once[label] += [where] * len(re.findall(pat, flat, re.IGNORECASE))
    for label, wheres in once.items():
        if len(wheres) > 1:
            hits.append(f"{path}: {label!r} used {len(wheres)} times (at most once): {', '.join(wheres)}")
    return hits


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or sorted((Path(__file__).resolve().parents[1] / "videos").glob("*/video.yaml"))
    if not paths:
        print("check_narration: no video.yaml found", file=sys.stderr)
        return 1
    hits = [h for p in paths for h in check(p)]
    for h in hits:
        print(h, file=sys.stderr)
    if hits:
        print(f"check_narration: {len(hits)} style-guide hit(s)", file=sys.stderr)
        return 1
    print(f"check_narration: {len(paths)} video(s), no banned words")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
