#!/usr/bin/env python3
"""Copy the demo video MP4s from the library release onto a draft docs release.

    attach_videos.py --tag TAG [--repo OWNER/NAME]   (deploy.yml: before publishing TAG)
    attach_videos.py --check [--require-library] [--repo OWNER/NAME]
                                                     (demo-videos.yml: on pull requests)

The videos are every committed docs/assets/videos/<id>/timeline.json, and every video a docs page
(docs/**/*.md) embeds from `releases/latest/download/crucible-<id>.mp4`: an embedded video with
no timeline is missing. Each timeline names its MP4 by checksum (`mp4.sha256`, written by
`uv run demo-videos stage`). The library, the draft release tagged `demo-videos-library`, holds
it as `crucible-<id>-<sha12>.mp4` with the GitHub asset digest `sha256:<sha256>`.

--tag finds every video's library asset by name and digest, downloads each one while checking
its SHA-256, then uploads them to the draft release TAG as `crucible-<id>.mp4`. On any missing
or mismatched video it lists them all, deletes the draft release TAG, and exits 1. It never
touches a published release.

--check only checks that every timeline's MP4 is in the library, and exits 1 listing those that
aren't. A token that can't see the library (drafts need write access: a pull request from a
fork) gets a ::warning:: and exit 0; the deploy still guards the merge.

Each `gh` call gives up after GH_TIMEOUT_S, so a hung transfer fails (deleting the draft) well
before the job's timeout-minutes. The repository defaults to $GITHUB_REPOSITORY, else cmu-sei/crucible. Needs Python 3.10+ (stdlib
only) and an authenticated `gh` CLI (GH_TOKEN in CI).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
LIBRARY_TAG = "demo-videos-library"
DEFAULT_REPO = "cmu-sei/crucible"
README = ('demo-videos/README.md, section "Publish a Video to the Docs Site" (for coding agents: '
          '.agents/skills/publish-demo-video/SKILL.md)')
# GitHub lists a just-created draft release only after a moment (about 2 s when measured).
DRAFT_WAITS_S = (2, 3, 5, 10, 15)
SHA256 = re.compile(r"[0-9a-f]{64}")
# The longest one `gh` call may take: a listing, or the transfer of one MP4 (about 12 MB; each takes
# seconds). A hung call fails, and the draft is deleted, long before the job's timeout-minutes.
GH_TIMEOUT_S = 300
# how the docs pages embed a demo video (hooks/demo_video_versions.py rewrites `latest` on deploy)
EMBED = re.compile(r"https://github\.com/cmu-sei/crucible/releases/latest/download/crucible-([\w-]+)\.mp4")


class Failure(Exception):
    pass


def run_gh(argv: list[str], sink=None) -> tuple[int, str, str]:
    """Run `gh argv...` and return (returncode, stdout, stderr). With `sink`, stdout is passed to
    it in chunks as bytes (for downloads) and the returned stdout is ""."""
    if shutil.which("gh") is None:
        return 127, "", "the gh CLI isn't installed (https://cli.github.com/)"
    timed_out = f"gh {' '.join(argv)}: timed out after {GH_TIMEOUT_S} s"
    if sink is None:
        try:
            p = subprocess.run(["gh", *argv], capture_output=True, text=True, timeout=GH_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return 124, "", timed_out
        return p.returncode, p.stdout, p.stderr
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(["gh", *argv], stdout=subprocess.PIPE, stderr=err)
        fired = threading.Event()

        def kill() -> None:  # a hung read ends when gh is killed
            fired.set()
            p.kill()

        watchdog = threading.Timer(GH_TIMEOUT_S, kill)
        watchdog.start()
        try:  # the deadline covers the exit too: gh may close stdout and then stall
            for chunk in iter(lambda: p.stdout.read(1 << 20), b""):
                sink(chunk)
        except BaseException:
            p.kill()
            raise
        finally:
            p.stdout.close()
            rc = p.wait()
            watchdog.cancel()
        err.seek(0)
        if fired.is_set():
            return 124, "", timed_out
        return rc, "", err.read().decode("utf-8", "replace")


def api(gh, *args: str, sink=None) -> str:
    rc, out, err = gh(["api", *args], sink=sink) if sink else gh(["api", *args])
    if rc != 0:
        raise Failure(f"gh api {' '.join(args)}: {err.strip() or f'exit {rc}'}")
    return out


def json_pages(text: str) -> list:
    """The items of `gh api --paginate` output, which prints one JSON array per page, one after
    another (a single page is a single array)."""
    dec, items, i = json.JSONDecoder(), [], 0
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            return items
        page, i = dec.raw_decode(text, i)
        items.extend(page if isinstance(page, list) else [page])


def library_asset(video_id: str, sha: str) -> str:
    return f"crucible-{video_id}-{sha[:12]}.mp4"


def embedded_videos(root: Path) -> dict[str, str]:
    """{id: the first docs page that embeds crucible-<id>.mp4}, from every docs/**/*.md."""
    out: dict[str, str] = {}
    for page in sorted((root / "docs").rglob("*.md")):
        try:
            text = page.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for vid in EMBED.findall(text):
            out.setdefault(vid, page.relative_to(root).as_posix())
    return out


def read_timelines(root: Path) -> list[tuple[str, dict | None, str]]:
    """(id, mp4, problem) for each committed timeline, and for each video a docs page embeds
    without one; mp4 is None when it's missing or invalid."""
    out = []
    for p in sorted((root / "docs" / "assets" / "videos").glob("*/timeline.json")):
        vid = p.parent.name
        try:
            m = json.loads(p.read_text(encoding="utf-8")).get("mp4")
        except (OSError, ValueError) as e:
            out.append((vid, None, f"can't read {p.relative_to(root)}: {e}"))
            continue
        if not isinstance(m, dict) or not SHA256.fullmatch(str(m.get("sha256", ""))) \
                or not isinstance(m.get("size"), int) or isinstance(m.get("size"), bool):
            out.append((vid, None, "its timeline.json has no mp4 checksum (the video was never staged)"))
            continue
        out.append((vid, {"sha256": m["sha256"], "size": m["size"]}, ""))
    have = {vid for vid, _, _ in out}
    for vid, page in sorted(embedded_videos(root).items()):
        if vid not in have:
            out.append((vid, None, f"{page} embeds crucible-{vid}.mp4, but there is no "
                                   f"docs/assets/videos/{vid}/timeline.json (deleted?), so the deploy would leave "
                                   f"the page without its video; restore the timeline or remove the embed"))
    return out


def find_in_library(videos, assets: list[dict]) -> tuple[list[tuple[str, dict, dict]], list[tuple[str, str]]]:
    """Split videos into (id, mp4, library asset) found and (id, problem) missing."""
    by_name = {a.get("name"): a for a in assets}
    found, missing = [], []
    for vid, m, problem in videos:
        if m is None:
            missing.append((vid, problem))
            continue
        name = library_asset(vid, m["sha256"])
        a = by_name.get(name)
        if a is None:
            missing.append((vid, f"the library has no {name}"))
        elif a.get("digest") != f"sha256:{m['sha256']}":
            missing.append((vid, f"the library's {name} has digest {a.get('digest')}, not sha256:{m['sha256']} "
                                 f"(another cut staged under the same name?)"))
        else:
            found.append((vid, m, a))
    return found, missing


def report_missing(missing: list[tuple[str, str]], repo: str) -> None:
    for vid, problem in missing:
        print(f"::error::{vid}: {problem}. Stage it: uv run demo-videos stage --video {vid} --repo {repo}",
              file=sys.stderr)
    print(f"attach_videos: {len(missing)} video(s) missing from the library {LIBRARY_TAG}: "
          f"{', '.join(v for v, _ in missing)}. A maintainer stages each with "
          f"`uv run demo-videos stage --video <id>`, and a timeline it rewrites goes through a draft pull request; see {README}.", file=sys.stderr)


def library_assets(gh, repo: str, lib: dict) -> list[dict]:
    return json_pages(api(gh, f"repos/{repo}/releases/{lib['id']}/assets?per_page=100", "--paginate"))


def download(gh, repo: str, vid: str, m: dict, asset: dict, dest: Path) -> None:
    h, n = hashlib.sha256(), 0
    with dest.open("wb") as f:
        def sink(chunk: bytes) -> None:
            nonlocal n
            h.update(chunk)
            n += len(chunk)
            f.write(chunk)

        api(gh, "-H", "Accept: application/octet-stream", f"repos/{repo}/releases/assets/{asset['id']}", sink=sink)
    if h.hexdigest() != m["sha256"] or n != m["size"]:
        raise Failure(f"{vid}: the download of {asset['name']} has SHA-256 {h.hexdigest()} and {n} bytes, "
                      f"not the timeline's {m['sha256']} and {m['size']} bytes (truncated?); nothing was uploaded")


def upload(gh, draft: dict, vid: str, m: dict, path: Path) -> None:
    name = f"crucible-{vid}.mp4"
    url = draft["upload_url"].split("{", 1)[0] + "?name=" + quote(name)
    out = api(gh, "-X", "POST", "-H", "Content-Type: application/octet-stream", "--input", str(path), url)
    try:
        got = json.loads(out)
    except ValueError:
        got = {}
    if got.get("size") not in (None, m["size"]) or got.get("digest") not in (None, f"sha256:{m['sha256']}"):
        raise Failure(f"{vid}: the uploaded {name} has size {got.get('size')} and digest {got.get('digest')}, "
                      f"not {m['size']} and sha256:{m['sha256']}")


def delete_draft(gh, repo: str, draft: dict) -> None:
    try:
        api(gh, "-X", "DELETE", f"repos/{repo}/releases/{draft['id']}")
        print(f"attach_videos: deleted the draft release {draft['tag_name']}; nothing was published",
              file=sys.stderr)
    except Failure as e:
        print(f"::error::couldn't delete the draft release {draft['tag_name']} ({e}); delete it by hand",
              file=sys.stderr)


def check(gh, repo: str, libs: list[dict], videos, require_library: bool = False) -> int:
    unstaged = [(v, problem) for v, m, problem in videos if m is None]
    if not libs and require_library:
        print(f"::error::no library release {LIBRARY_TAG} (a draft) in {repo}: stage the videos first; see "
              f"{README}", file=sys.stderr)
        report_missing(unstaged, repo) if unstaged else None
        return 1
    if not libs and unstaged:
        # known without the library: these timelines were never staged
        report_missing(unstaged, repo)
        return 1
    if not libs:
        print(f"::warning::The demo video library (draft release {LIBRARY_TAG}) isn't visible to this token "
              f"(a pull request from a fork, or a token without write access), so the videos' MP4s weren't "
              f"checked. A maintainer must stage each changed video before merge; see {README}.")
        return 0
    found, missing = find_in_library(videos, library_assets(gh, repo, libs[0]))
    if missing:
        report_missing(missing, repo)
        return 1
    print(f"attach_videos: all {len(found)} video(s) are in the library {LIBRARY_TAG}")
    return 0


def attach(gh, repo: str, tag: str, libs: list[dict], releases: list[dict], videos) -> int:
    matches = [r for r in releases if r.get("tag_name") == tag]
    if not matches:
        print(f"::error::no draft release {tag} in {repo} (seeing drafts needs a token with write access)",
              file=sys.stderr)
        return 1
    if any(not r.get("draft") for r in matches):
        print(f"::error::release {tag} in {repo} is not a draft; attach_videos only adds videos to a draft "
              f"before it's published", file=sys.stderr)
        return 1
    if len(matches) > 1:
        print(f"::error::{len(matches)} draft releases have tag {tag} in {repo}; expected one", file=sys.stderr)
        return 1
    draft = matches[0]
    try:
        if not libs:
            print(f"::error::no library release {LIBRARY_TAG} (a draft) in {repo}", file=sys.stderr)
            missing = [(v, f"there is no library release {LIBRARY_TAG}") for v, _, _ in videos]
            found = []
        else:
            found, missing = find_in_library(videos, library_assets(gh, repo, libs[0]))
        if missing:
            report_missing(missing, repo)
            delete_draft(gh, repo, draft)
            return 1
        with tempfile.TemporaryDirectory(prefix="attach-videos-") as tmp:
            files = []
            for vid, m, asset in found:
                path = Path(tmp) / f"crucible-{vid}.mp4"
                download(gh, repo, vid, m, asset, path)
                files.append((vid, m, path))
            for vid, m, path in files:
                upload(gh, draft, vid, m, path)
                print(f"attach_videos: {vid}: attached crucible-{vid}.mp4 ({m['size']} bytes) to {tag}")
    except Exception as e:  # noqa: BLE001 - any failure leaves no draft behind
        print(f"::error::{e}", file=sys.stderr)
        delete_draft(gh, repo, draft)
        return 1
    print(f"attach_videos: attached {len(found)} video(s) to the draft release {tag}")
    return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tag", help="the draft docs release to attach the videos to")
    mode.add_argument("--check", action="store_true", help="only check that the library has every video")
    ap.add_argument("--require-library", action="store_true",
                    help="with --check: fail, rather than warn, when the library isn't visible (a token "
                         "that can see drafts, such as a pull request from a branch of this repository)")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO,
                    help="OWNER/NAME (default: $GITHUB_REPOSITORY, else %(default)s)")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None, *, gh=run_gh, root: Path = ROOT, sleep=time.sleep) -> int:
    args = parse_args(argv)
    videos = read_timelines(root)
    try:
        releases = json_pages(api(gh, f"repos/{args.repo}/releases?per_page=100", "--paginate"))
        waits = list(DRAFT_WAITS_S) if args.tag else []
        while waits and not any(r.get("tag_name") == args.tag for r in releases):
            sleep(waits.pop(0))
            releases = json_pages(api(gh, f"repos/{args.repo}/releases?per_page=100", "--paginate"))
        libs = [r for r in releases if r.get("draft") and r.get("tag_name") == LIBRARY_TAG]
        if len(libs) > 1:
            raise Failure(f"{len(libs)} draft releases have tag {LIBRARY_TAG} in {args.repo}; expected one")
        if args.check:
            return check(gh, args.repo, libs, videos, args.require_library)
    except Failure as e:
        print(f"::error::{e}", file=sys.stderr)
        return 1
    return attach(gh, args.repo, args.tag, libs, releases, videos)


if __name__ == "__main__":
    sys.exit(main())
