"""MkDocs hook: under each demo video, the app releases it was recorded with.

A page marks the spot with `<!-- demo-video-versions: <id> -->`; the hook replaces it with a
collapsed note listing each repository and its releases, built from `docs/assets/videos/<id>/timeline.json` (its `cut_from`, written by the
demo-video pipeline: demo-videos/pipeline/FORMATS.md section 7). A timeline without markers
renders nothing, so the page still builds.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

MARKER = re.compile(r"<!--\s*demo-video-versions:\s*([\w-]+)\s*-->")


def _join(items: list[str]) -> str:
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def render(timeline: dict) -> str:
    """A collapsed note listing each repository and the releases the video shows, or "" when
    the timeline has no release markers."""
    cut = {repo: tags for repo, tags in sorted((timeline.get("cut_from") or {}).items()) if tags}
    if not cut:
        return ""
    lines = ['??? note "App releases in this video"', ""]
    lines += [f"    - {repo} {_join(tags)}" for repo, tags in cut.items()]
    unknown = any(s.get("kind") == "app" and isinstance(s.get("cut_from"), dict) and s["cut_from"].get("legacy")
                  for s in timeline.get("scenes") or [])
    if unknown:
        lines += ["", "    The app versions of some scenes weren't recorded."]
    return "\n".join(lines) + "\n"


def on_page_markdown(markdown, page, config, files):
    docs = Path(config["docs_dir"])

    def sub(m: re.Match) -> str:
        p = docs / "assets" / "videos" / m.group(1) / "timeline.json"
        try:
            return render(json.loads(p.read_text(encoding="utf-8"))).rstrip("\n")
        except (OSError, ValueError):
            return ""

    return MARKER.sub(sub, markdown)
