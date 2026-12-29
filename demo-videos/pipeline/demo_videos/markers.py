"""Cut-from markers: which app releases each scene of a video shows (FORMATS.md section 7).

Each app scene of `timeline.json` gets `cut_from`, one of:

- `{<Repo>: {"tag", "commit"}}`: the release pins its take was recorded at (section 12),
  read from the take's `fingerprint.json` (`app/<Repo>` inputs);
- `{<Repo>: {"tag"}, "source": "..."}`: footage from a stack whose releases are known only
  from its config (the original Kubernetes stack's image tags);
- `{"draft": true, <Repo>: {"tag", "commit"}}`: a take recorded with `record --unreleased`;
- `{"legacy": true}`: a take or a base scene from before markers, versions unknown.

The top level gets `cut_from: {<Repo>: [<tag>, ...]}` (every release any scene shows, newest
first) and `released` (false if any scene is a draft).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

LEGACY = {"legacy": True}


def _json(p: Path) -> dict[str, Any]:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def take_cut_from(take_dir: Path) -> dict[str, Any]:
    """The `cut_from` of a scene assembled from the take in `take_dir`."""
    take_dir = Path(take_dir)
    meta = _json(take_dir / "meta.json")
    if meta.get("draft"):
        apps = meta.get("apps") or {}
        return {"draft": True, **{r: {"tag": v.get("tag"), "commit": v.get("commit")} for r, v in sorted(apps.items())}}
    inputs = _json(take_dir / "fingerprint.json").get("inputs") or {}
    out: dict[str, Any] = {}
    for label in sorted(inputs):
        if not label.startswith("app/"):
            continue
        tag, sep, commit = str(inputs[label]).partition("@")
        if not sep:  # "unpinned": no release to name
            return dict(LEGACY)
        out[label[4:]] = {"tag": tag, "commit": commit}
    return out or dict(LEGACY)


def _version_key(tag: str) -> tuple:
    nums = [int(n) for n in re.findall(r"\d+", tag)]
    return (nums, tag)


def summarize(scenes: list[dict[str, Any]]) -> tuple[dict[str, list[str]], bool]:
    """Every release (per repository, newest first) the app scenes show, and whether every
    scene is from a release (no drafts)."""
    tags: dict[str, set[str]] = {}
    released = True
    for s in scenes:
        cf = s.get("cut_from")
        if s.get("kind") != "app" or not isinstance(cf, dict):
            continue
        if cf.get("draft"):
            released = False
            continue
        for repo, v in cf.items():
            if isinstance(v, dict) and v.get("tag"):
                tags.setdefault(repo, set()).add(str(v["tag"]))
    return ({r: sorted(ts, key=_version_key, reverse=True) for r, ts in sorted(tags.items())}, released)


#: the keys of a `cut_from` that aren't repositories
_NOT_REPOS = ("source", "draft", "legacy")


def cut_from_problems(cut_from: Any) -> list[str]:
    """Why an app scene with this `cut_from` can't be published (empty when it can): it must be
    a dict that names at least one app release, each repository with its `tag`, and with its
    `commit` unless the dict has a `source` (all nonblank strings). A draft or legacy marker never passes. Shared by
    `demo-videos stage` and scripts/check_markers.py (which also checks the tags against the
    current pins)."""
    if not isinstance(cut_from, dict) or not cut_from:
        return ["no cut_from"]
    if cut_from.get("draft"):
        return ["a draft take (recorded with --unreleased)"]
    if cut_from.get("legacy"):
        return ["legacy footage (the app releases it shows are unknown)"]
    repos = {k: v for k, v in cut_from.items() if k not in _NOT_REPOS}
    if not repos:
        return ["names no app release"]
    def given(x: Any) -> bool:
        return isinstance(x, str) and bool(x.strip())

    out = []
    for repo, v in repos.items():
        if not isinstance(v, dict) or not given(v.get("tag")):
            out.append(f"{repo} has no release tag")
        elif not given(v.get("commit")) and not given(cut_from.get("source")):
            out.append(f"{repo} has a tag but no commit and no source")
    return out


def annotate(timeline: dict[str, Any], cut_from: dict[str, dict[str, Any]]) -> None:
    """Set each app scene's `cut_from` (from `cut_from`, by scene id) and the top-level
    `cut_from` and `released`."""
    for s in timeline.get("scenes") or []:
        if s.get("kind") == "app":
            s["cut_from"] = cut_from.get(s.get("scene"), dict(LEGACY))
    timeline["cut_from"], timeline["released"] = summarize(timeline.get("scenes") or [])


def splice_cut_from(scenes: list[dict[str, Any]], fresh_takes: dict[str, Path],
                    video_takes: Path | None = None) -> dict[str, dict[str, Any]]:
    """For a spliced timeline: a fresh scene's `cut_from` from its take, a reused scene's
    from its base entry. A base entry without one (a base cut before markers) reads the take
    it names under `video_takes` (<takes>/<video>), and is legacy when that take isn't here."""
    out: dict[str, dict[str, Any]] = {}
    for s in scenes:
        if s.get("kind") != "app":
            continue
        sid = s.get("scene")
        if sid in fresh_takes:
            out[sid] = take_cut_from(fresh_takes[sid])
        elif s.get("cut_from"):
            out[sid] = s["cut_from"]
        else:
            local = Path(video_takes) / sid / s["take"] if video_takes and s.get("take") else None
            out[sid] = take_cut_from(local) if local and local.is_dir() else dict(LEGACY)
    return out
