#!/usr/bin/env python3
"""Check that every committed poster is its video's title slide (docs/video-authoring.md,
Revision 3 rule 5).

    scripts/check_posters.py [--docs DIR] [--videos DIR]

Default: every docs/assets/videos/<id>/ of the docs repo, against demo-videos/videos/<id>/video.yaml.
The poster is the docs page's video thumbnail. `demo-videos stage` takes it from the MP4 at the
middle of the title slide, the one slide beat on slides/title.html (an app's logo beside the
Crucible logo) or, for the platform video, slides/platform-entry.html (the Crucible logo), and
records where in timeline.json (pipeline/FORMATS.md, section 7):

    "poster": {"scene": "title", "beat": "card", "t": 5.4, "sha256": "<of poster.jpg>"}

Each video fails when that record is missing, names another beat than the video's title slide,
has a `t` other than the middle of that beat in the timeline, or doesn't match poster.jpg (the
image was replaced by hand). Needs PyYAML (CI has it from requirements.txt). Exit 1 on any problem.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent
sys.path.insert(0, str(DEMO / "pipeline"))

from demo_videos.manifest import load_video  # noqa: E402
from demo_videos.poster import POSTER, poster_time  # noqa: E402

DOCS_VIDEOS = DEMO.parent / "docs" / "assets" / "videos"
FIX = "run `uv run demo-videos stage --video {id}` from demo-videos/pipeline (demo-videos/README.md)"


def check(docs_dir: Path, video_yaml: Path) -> list[str]:
    """Problems with the poster of one docs/assets/videos/<id>/ (empty: it's the title slide)."""
    vid = docs_dir.name
    fix = FIX.format(id=vid)
    video, issues = load_video(video_yaml)
    if video is None:
        return [f"{vid}: can't read {video_yaml}: {'; '.join(i.message for i in issues)}"]
    beat = video.title_beat
    if beat is None:
        return [f"{vid}: video.yaml has no single title slide (demo-videos validate says which)"]
    want = "/".join(beat)
    try:
        timeline = json.loads((docs_dir / "timeline.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"{vid}: can't read timeline.json: {e}"]
    rec = timeline.get("poster")
    if not isinstance(rec, dict):
        return [f"{vid}: timeline.json has no poster record, so nothing shows the poster is the "
                f"title slide {want}: {fix}"]
    got = f"{rec.get('scene')}/{rec.get('beat')}"
    if got != want:
        return [f"{vid}: the poster is from {got}, not the title slide {want}: {fix}"]
    t = poster_time(timeline, beat, fallback=False)
    if t is None:
        return [f"{vid}: timeline.json has no {want} slide to take the poster from"]
    try:
        off = abs(float(rec.get("t")) - t) > 0.001
    except (TypeError, ValueError):
        off = True
    if off:
        return [f"{vid}: the poster is at {rec.get('t')} s, not {t} s, the middle of the title slide "
                f"{want}: {fix}"]
    img = docs_dir / POSTER
    if not img.is_file():
        return [f"{vid}: {POSTER} is missing: {fix}"]
    if hashlib.sha256(img.read_bytes()).hexdigest() != rec.get("sha256"):
        return [f"{vid}: {POSTER} isn't the frame the poster record names (its sha256 differs; was it "
                f"replaced by hand?): {fix}"]
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--docs", type=Path, default=DOCS_VIDEOS, help="the docs/assets/videos directory")
    ap.add_argument("--videos", type=Path, default=DEMO / "videos", help="the demo-videos/videos directory")
    args = ap.parse_args(argv)
    dirs = sorted(p.parent for p in args.docs.glob("*/timeline.json"))
    errors = []
    for d in dirs:
        y = args.videos / d.name / "video.yaml"
        if not y.is_file():
            errors.append(f"{d.name}: no {y} for docs/assets/videos/{d.name}/")
            continue
        errors += check(d, y)
    for e in errors:
        print(f"check_posters: {e}", file=sys.stderr)
    if errors:
        return 1
    print(f"check_posters: {len(dirs)} poster(s), each the video's title slide")
    return 0


if __name__ == "__main__":
    sys.exit(main())
