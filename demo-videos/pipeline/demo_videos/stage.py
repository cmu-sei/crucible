"""`demo-videos stage`: put a build's MP4 into the library and its other files into the docs.

The docs site plays MP4s from the docs release it was built with, and `deploy.yml` copies each
one there from the *library*: a draft release of the docs repository (tag `LIBRARY_TAG`, only
maintainers can see it) that keeps every MP4 a committed timeline uses, named by checksum
(`library_asset`). `stage_video`:

1. checks the build (`check_build`): `<output_name>.mp4` (whose frame count must be the
   timeline's), its `.vtt` and `timeline.json` (a released cut whose every app scene names the
   releases it shows: `markers.cut_from_problems`, no legacy or missing `cut_from`), and that
   the timeline has the video's title slide (`Video.title_beat`);
2. extracts the poster from the MP4 at the middle of that title slide (`poster.poster_time`;
   docs/video-authoring.md, Revision 3 rule 5), never the build's own `poster.jpg`;
3. uploads the MP4 to the library with `gh` (creating the library as a draft when it's
   missing). An asset of that name with the same digest (GitHub's `sha256:<hex>`) is left alone;
   one with another digest is an error. `upload=False` (`--no-upload`) skips this step;
4. copies the captions, the poster and the timeline, with a top-level
   `"mp4": {"sha256", "size"}` and `"poster": {"scene", "beat", "t", "sha256"}` (FORMATS.md
   section 7), into `docs/assets/videos/<id>/`. `scripts/check_posters.py` checks the poster.

A build whose timeline.json already has `mp4` (a committed timeline, as in the fork handoff) is
refused unless the MP4's SHA-256 and size are the ones it records.

`--dry-run` does step 1 and nothing else: no `gh`, no copies. `gh` is injected (`run_gh` runs
the real one): a callable taking gh's arguments (`["api", ...]`, without `gh` itself) and
returning `(returncode, stdout, stderr)`, as in scripts/attach_videos.py.
"""

from __future__ import annotations

import hashlib
import json
import time
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import markers, paths, poster, splice
from . import timeline as tl
from .manifest import Video

LIBRARY_TAG = "demo-videos-library"
LIBRARY_TITLE = "Demo video library (draft; never publish)"
LIBRARY_NOTES = ("Every demo video MP4 that a committed docs/assets/videos/<id>/timeline.json uses, named "
                 "crucible-<id>-<sha12>.mp4 by its SHA-256. `demo-videos stage` uploads them; deploy.yml copies "
                 "them onto each docs release. Keep this release a draft: never publish it.")
DEFAULT_REPO = "cmu-sei/crucible"
README = "demo-videos/README.md, Publish a Video to the Docs Site"

Gh = Callable[[list[str]], tuple[int, str, str]]


class StageError(RuntimeError):
    pass


@dataclass(frozen=True)
class StageResult:
    asset: str  # the library asset's name
    sha256: str
    size: int
    uploaded: bool  # False: already in the library (or a dry run)
    copied: list[Path] = field(default_factory=list)  # files written under docs/assets/videos/<id>/


@dataclass(frozen=True)
class Build:
    mp4: Path
    vtt: Path
    timeline: dict[str, Any]


def library_asset(video_id: str, sha: str) -> str:
    return f"crucible-{video_id}-{sha[:12]}.mp4"


def default_build(root: Path, video_id: str) -> Path:
    """`.data/splice/<id>/` (what splice and revoice write) when it exists, else the latest
    published build from `render` (under `render.published_dir`: `$DEMO_VIDEOS_PUBLISHED`, else
    `.data/published`)."""
    from .render import published_dir

    spliced = paths.data_dir(root) / "splice" / video_id
    return spliced if spliced.is_dir() else published_dir(root) / video_id / "latest"


def default_repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO


def docs_dir(root: Path, video_id: str) -> Path:
    return splice.published_timeline(root, video_id).parent


def run_gh(argv: list[str]) -> tuple[int, str, str]:
    """`gh <argv>`; 127 when gh isn't installed."""
    try:
        p = subprocess.run(["gh", *argv], capture_output=True, text=True)
    except FileNotFoundError:
        return 127, "", "gh: not found"
    return p.returncode, p.stdout, p.stderr


def file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --- the build ---------------------------------------------------------------------------

def check_build(video: Video, build: Path, probe: Callable[[Path], int | None]) -> Build:
    name = f"crucible-{video.id}"
    if video.output_name != name:
        raise StageError(f"{video.id}: output_name is {video.output_name!r}; the docs pages and releases name "
                         f"the video {name}.mp4, so output_name must be {name!r}")
    build = Path(build)
    if not build.is_dir():
        raise StageError(f"no build at {build}: build the video first (splice, revoice or render), or give "
                         "--build DIR")
    # no poster.jpg: stage makes the poster itself, from the title slide
    files = [build / f"{name}.mp4", build / f"{name}.vtt", build / "timeline.json"]
    missing = [p.name for p in files if not p.is_file()]
    if missing:
        raise StageError(f"{build} is not a whole build: no {', '.join(missing)}")
    try:
        timeline = json.loads(files[2].read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StageError(f"can't read {files[2]}: {e}") from e
    if not isinstance(timeline, dict) or timeline.get("video") not in (None, video.id):
        raise StageError(f"{files[2]} is not a timeline of {video.id}")
    if timeline.get("output") not in (None, files[0].name):
        raise StageError(f"{files[2]} is the timeline of {timeline['output']}, not {files[0].name}")
    if timeline.get("released") is not True:
        raise StageError(f"{files[2]} isn't marked as a released cut (`released` is {timeline.get('released')!r}): "
                         "a published video is recorded from app releases only, and the library is permanent. "
                         "Re-record the draft scenes at the pins in releases.yaml (FORMATS.md section 12)")
    unmarked = [f"{s.get('scene')} ({'; '.join(p)})" for s in timeline.get("scenes") or []
                if isinstance(s, dict) and s.get("kind") == "app"
                for p in [markers.cut_from_problems(s.get("cut_from"))] if p]
    if unmarked:
        raise StageError(f"{files[2]}: scene(s) {', '.join(unmarked)} don't name the app releases they show "
                         "(`cut_from`): the library is permanent, and footage of unknown origin never goes in. "
                         "Re-record them at the pins in releases.yaml (FORMATS.md section 12)")
    want = tl.frames(float(timeline.get("duration_s") or 0))
    got = probe(files[0])
    if got != want:
        raise StageError(f"{files[0]} has {got} frames, but its timeline.json says {want} "
                         f"({timeline.get('duration_s')} s): the MP4 and the timeline are from different builds")
    return Build(files[0], files[1], timeline)


# --- GitHub ------------------------------------------------------------------------------

def _maintainer(repo: str, video_id: str, why: str) -> StageError:
    return StageError(f"{why}. Staging needs gh, logged in with write access to {repo}: a maintainer has to "
                      f"stage this build (uv run demo-videos stage --video {video_id}; {README})")


def _status(stderr: str) -> int | None:
    m = re.search(r"HTTP (\d{3})", stderr)
    return int(m.group(1)) if m else None


def _values(text: str) -> list[Any]:
    """The JSON values in `gh api --paginate` output (one array per page, back to back),
    flattened."""
    dec, i, out = json.JSONDecoder(), 0, []
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            return out
        try:
            v, i = dec.raw_decode(text, i)
        except ValueError as e:
            raise StageError(f"gh printed something that isn't JSON: {text[:200]!r}") from e
        out.extend(v if isinstance(v, list) else [v])


# GitHub lists a just-created draft release only after a moment (about 2 s when measured), so
# a library another stage run just created can be missing from the listing.
LIBRARY_WAITS_S = (2, 3, 5)


class _GitHub:
    def __init__(self, gh: Gh, repo: str, video_id: str, sleep: Callable[[float], None] = time.sleep):
        self.sleep = sleep
        self.gh, self.repo, self.video_id = gh, repo, video_id

    def api(self, *args: str) -> str:
        rc, out, err = self.gh(["api", *args])
        if rc == 127:
            raise _maintainer(self.repo, self.video_id, "gh isn't installed")
        if rc != 0:
            msg = (err or out).strip()[-500:]
            if _status(err) in (401, 403, 404) or "gh auth login" in err:
                raise _maintainer(self.repo, self.video_id, f"gh api: {msg}")
            raise StageError(f"gh api {' '.join(args)}: {msg}")
        return out

    def check_access(self) -> None:
        repo = _values(self.api(f"repos/{self.repo}"))
        perms = repo[0].get("permissions") if repo and isinstance(repo[0], dict) else None
        if isinstance(perms, dict) and not (perms.get("push") or perms.get("maintain") or perms.get("admin")):
            raise _maintainer(self.repo, self.video_id, f"your gh account can't write to {self.repo}")

    def library(self) -> dict[str, Any]:
        """The library draft release, created when it's missing."""
        waits = list(LIBRARY_WAITS_S)
        while True:
            releases = _values(self.api(f"repos/{self.repo}/releases?per_page=100", "--paginate"))
            libs = [r for r in releases if isinstance(r, dict) and r.get("tag_name") == LIBRARY_TAG]
            if libs or not waits:
                break
            self.sleep(waits.pop(0))
        drafts = [r for r in libs if r.get("draft")]
        if libs and not drafts:
            raise StageError(f"the {LIBRARY_TAG} release of {self.repo} was published; it must stay a draft. Make "
                             f"it one again (gh release edit {LIBRARY_TAG} --draft=true --repo {self.repo}) "
                             "and stage again")
        if len(drafts) > 1:
            raise StageError(f"{self.repo} has {len(drafts)} draft releases tagged {LIBRARY_TAG} (ids "
                             f"{', '.join(str(r.get('id')) for r in drafts)}); keep one")
        if drafts:
            return drafts[0]
        made = _values(self.api("-X", "POST", f"repos/{self.repo}/releases", "-f", f"tag_name={LIBRARY_TAG}",
                                "-f", f"name={LIBRARY_TITLE}", "-f", f"body={LIBRARY_NOTES}", "-F", "draft=true"))
        if not made or not isinstance(made[0], dict) or not made[0].get("draft"):
            raise StageError(f"creating the {LIBRARY_TAG} draft release of {self.repo} returned {made!r}")
        return made[0]

    def assets(self, release: dict[str, Any]) -> list[dict[str, Any]]:
        return [a for a in _values(self.api(f"repos/{self.repo}/releases/{release['id']}/assets?per_page=100",
                                            "--paginate")) if isinstance(a, dict)]

    def upload(self, release: dict[str, Any], mp4: Path, name: str) -> dict[str, Any]:
        url = str(release.get("upload_url") or "").split("{")[0]
        if not url:
            raise StageError(f"the {LIBRARY_TAG} release of {self.repo} has no upload_url")
        out = _values(self.api("-X", "POST", f"{url}?name={quote(name)}",
                               "-H", "Content-Type: application/octet-stream", "--input", str(mp4)))
        return out[0] if out and isinstance(out[0], dict) else {}


# --- staging -----------------------------------------------------------------------------

def stage_video(root: Path, video: Video, build: Path, repo: str, *, dry_run: bool = False, gh: Gh = run_gh,
                probe: Callable[[Path], int | None] | None = None,
                sleep: Callable[[float], None] = time.sleep, upload: bool = True,
                poster_frame: Callable[[Path, float, Path], None] = poster.extract_frame) -> StageResult:
    b = check_build(video, build, probe or splice.video_frames)
    beat = video.title_beat
    t = poster.poster_time(b.timeline, beat)
    if t is None:
        raise StageError(f"{build}/timeline.json has no title slide "
                         f"({'/'.join(beat) if beat else 'none in video.yaml'}): the poster is the frame in the "
                         "middle of the title slide (docs/video-authoring.md, Revision 3 rule 5)")
    sha, size = file_sha(b.mp4), b.mp4.stat().st_size
    had = b.timeline.get("mp4")
    if had is not None and (not isinstance(had, dict) or had.get("sha256") != sha or had.get("size") != size):
        # a committed timeline (the fork handoff): its MP4 is the one `stage --no-upload` recorded
        raise StageError(f"{build}/timeline.json already records its MP4 (mp4: {had!r}), but {b.mp4.name} has "
                         f"sha256 {sha} and {size} bytes: it is another build's MP4. Get the MP4 the timeline "
                         "names (the one the pull request links), or stage a build without an mp4 record")
    asset = library_asset(video.id, sha)
    if dry_run:
        return StageResult(asset, sha, size, False, [])

    with tempfile.TemporaryDirectory(prefix="stage-poster-") as tmp:
        made = Path(tmp) / poster.POSTER
        poster_frame(b.mp4, t, made)  # before any upload: a failure here stages nothing
        if not made.is_file() or made.stat().st_size == 0:
            raise StageError(f"no poster frame at {t} s of {b.mp4}")
        poster_bytes = made.read_bytes()

    uploaded = False
    if upload:
        uploaded = _upload(gh, repo, video.id, sleep, b.mp4, asset, sha)

    docs = docs_dir(root, video.id)
    docs.mkdir(parents=True, exist_ok=True)
    copied = [docs / b.vtt.name, docs / poster.POSTER, docs / "timeline.json"]
    shutil.copyfile(b.vtt, copied[0])
    copied[1].write_bytes(poster_bytes)
    committed = {**b.timeline, "mp4": {"sha256": sha, "size": size},
                 "poster": {"scene": beat[0], "beat": beat[1], "t": t,
                            "sha256": hashlib.sha256(poster_bytes).hexdigest()}}
    copied[2].write_text(json.dumps(committed, indent=2) + "\n", encoding="utf-8")
    return StageResult(asset, sha, size, uploaded, copied)


def _upload(gh: Gh, repo: str, video_id: str, sleep: Callable[[float], None], mp4: Path, asset: str,
            sha: str) -> bool:
    """Put the MP4 in the library; True when it was uploaded, False when it was already there."""
    hub = _GitHub(gh, repo, video_id, sleep)
    hub.check_access()
    lib = hub.library()
    want = f"sha256:{sha}"
    same = [a for a in hub.assets(lib) if a.get("name") == asset]
    if same and same[0].get("digest") != want:
        a = same[0]
        raise StageError(f"the library ({LIBRARY_TAG} of {repo}) has an {asset} with digest {a.get('digest')} "
                         f"(state {a.get('state')}), not {want}: a different file under this build's name. Find "
                         f"out where it came from; if it is broken, delete it (gh api -X DELETE "
                         f"repos/{repo}/releases/assets/{a.get('id')}) and stage again")
    uploaded = not same
    if uploaded:
        got = hub.upload(lib, mp4, asset)
        # a null digest in the reply isn't a mismatch: attach_videos.py matches the listed digest later
        if got.get("name") != asset or got.get("state", "uploaded") != "uploaded" or \
                got.get("digest") not in (None, want):
            raise StageError(f"uploading {asset} to {LIBRARY_TAG} of {repo} returned {got!r}, not an uploaded "
                             f"{asset} with digest {want}")
    return uploaded
