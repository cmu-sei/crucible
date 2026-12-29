#!/usr/bin/env python3
"""Check the release markers of committed video timelines (pipeline/FORMATS.md section 7).

    scripts/check_markers.py [--allow-unmarked] [timeline.json ...]

Default: every docs/assets/videos/*/timeline.json of the docs repo. Each app scene must have a
`cut_from` that is one of:

- releases with commits (`{"<Repo>": {"tag", "commit"}}`): every tag set, and a tag that is a
  repository's current pin (demo-videos/releases.yaml) has the pin's commit;
- tags from a stack known by its config (`{"<Repo>": {"tag"}, "source": "..."}`).

A `cut_from` that names no release, or a repository without a tag, fails
(`demo_videos.markers.cut_from_problems`, which `demo-videos stage` runs too).

A draft (`"draft": true`, recorded with `record --unreleased`) always fails, and so does a
timeline whose `released` is false. So does `{"legacy": true}` (versions unknown): it's fine in a
local preview, but footage of unknown origin is never published, and `stage` refuses it.
`--allow-unmarked` reports scenes with no `cut_from` but doesn't fail on them (for timelines
cut before markers existed; `stage` refuses those too). Exit 1 on any problem. Needs PyYAML.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent
sys.path.insert(0, str(DEMO / "pipeline"))

from demo_videos.markers import cut_from_problems  # noqa: E402

DOCS_VIDEOS = DEMO.parent / "docs" / "assets" / "videos"


def pins() -> dict[str, dict]:
    p = DEMO / "releases.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8")) if p.is_file() else {}
    return {str(k): v for k, v in ((data or {}).get("repos") or {}).items()}


def check(path: Path, current: dict[str, dict], allow_unmarked: bool) -> tuple[list[str], list[str]]:
    errors, notes = [], []
    tl = json.loads(path.read_text(encoding="utf-8"))
    name = path.parent.name
    if tl.get("released") is False:
        errors.append(f"{name}: released is false (a draft scene)")
    for s in tl.get("scenes") or []:
        if s.get("kind") != "app":
            continue
        where = f"{name}/{s.get('scene')}"
        cf = s.get("cut_from")
        if not isinstance(cf, dict) or not cf:
            (notes if allow_unmarked else errors).append(f"{where}: no cut_from")
            continue
        problems = cut_from_problems(cf)
        errors += [f"{where}: {p}" + ("; re-record it at the pins in releases.yaml" if cf.get("legacy") else "")
                   for p in problems]
        if problems:
            continue
        for repo, v in cf.items():
            pin = current.get(repo)
            commit = v.get("commit") if isinstance(v, dict) else None
            if (isinstance(commit, str) and commit.strip() and pin and str(pin.get("tag")) == str(v["tag"])
                    and pin.get("commit") != v["commit"]):
                errors.append(f"{where}: {repo} {v['tag']} is commit {v['commit'][:12]}, but the pin says "
                              f"{str(pin.get('commit'))[:12]}")
    return errors, notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("timelines", nargs="*", type=Path)
    ap.add_argument("--allow-unmarked", action="store_true")
    args = ap.parse_args(argv)
    files = args.timelines or sorted(DOCS_VIDEOS.glob("*/timeline.json"))
    current = pins()
    errors, notes = [], []
    for f in files:
        e, n = check(f, current, args.allow_unmarked)
        errors += e
        notes += n
    for n in notes:
        print(f"check_markers: not marked yet: {n}")
    for e in errors:
        print(f"check_markers: {e}", file=sys.stderr)
    print(f"check_markers: {len(files)} timeline(s), {len(errors)} problem(s)"
          + (f", {len(notes)} unmarked scene(s) allowed" if notes else ""))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
