"""MkDocs hook: under each demo video, the app releases it was recorded with.

A page marks the spot with `<!-- demo-video-versions: <id> -->`; the hook replaces it with a
collapsed note listing each repository and its releases, built from `docs/assets/videos/<id>/timeline.json` (its `cut_from`, written by the
demo-video pipeline: demo-videos/pipeline/FORMATS.md section 7). A timeline without markers
renders nothing, so the page still builds.

Pages embed each video from `https://github.com/cmu-sei/crucible/releases/latest/download/`.
When `DOCS_RELEASE_TAG` is set (deploy.yml sets it to the docs release it just published), the
page HTML points at `releases/download/<tag>/` instead, so the site plays the MP4s of the
release it was built with. Unset or empty (`mkdocs serve`, the pull request build), pages keep
"latest". Only cmu-sei/crucible URLs change.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import quote

MARKER = re.compile(r"<!--\s*demo-video-versions:\s*([\w-]+)\s*-->")
LATEST = re.compile(r"(https://github\.com/cmu-sei/crucible/releases/)latest/download/")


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


def on_page_content(html, page, config, files):
    tag = os.environ.get("DOCS_RELEASE_TAG", "").strip()
    if not tag:
        return html
    return LATEST.sub(lambda m: f"{m.group(1)}download/{quote(tag, safe='')}/", html)
