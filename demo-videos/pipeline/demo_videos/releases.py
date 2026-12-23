"""Release pins: the app release each repository is recorded at (FORMATS.md section 12).

`releases.yaml` (next to `videos/`) maps each stack app to the repositories behind it, and pins
each repository to a GitHub release that isn't a pre-release:

    apps:
      player: [Player.Api, Player.Ui]
    repos:
      Player.Ui: {github: cmu-sei/player.ui, path: player/player.ui, tag: 3.8.1, commit: <sha>}

`path` is relative to the source root, where the local clones are (the stack config's
`source_root`, or `$DEMO_VIDEOS_SOURCE_ROOT`). The footage fingerprint hashes the pins of a
scene's apps, and the recorder records a scene only when every clone is at its pin.
`demo-videos releases --check` compares the pins with the latest releases on GitHub
(read-only `gh`); `--update <Repo>=<tag>` re-pins a repository.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import yaml

PINS_FILE = "releases.yaml"
FORMAT = 1

#: Paths whose changes never reach what a viewer sees: CI, tests and docs. A change to
#: anything else (code, styles, assets, package.json, lockfiles, .csproj) ships.
NON_SHIPPING: tuple[str, ...] = (".github/**", "**/*.spec.ts", "**/*.test.*", "test/**", "tests/**",
                                 "**/*.Tests/**", "*.md", "**/*.md")

HEADER = """\
# The app release each repository is recorded at (pipeline/FORMATS.md section 12).
# Written by `demo-videos releases --update`; the footage fingerprint hashes these pins.
"""

_run = subprocess.run


class ReleaseError(RuntimeError):
    pass


@dataclass(frozen=True)
class Pin:
    repo: str
    github: str
    path: str
    tag: str
    commit: str
    #: the build the app serves, relative to the clone (or absolute; `~` and `$VARS` expand):
    #: the recorder refuses it when it is older than the checkout, so a stale build can't be
    #: labelled with the release
    built: str | None = None


@dataclass
class Pins:
    apps: dict[str, list[str]] = field(default_factory=dict)
    repos: dict[str, Pin] = field(default_factory=dict)

    def repos_for(self, apps: Iterable[str]) -> list[Pin]:
        """The pins of the repositories behind `apps`, sorted by repository (unknown apps
        and unpinned repositories are left out)."""
        names = {r for a in apps for r in self.apps.get(a, [])}
        return [self.repos[n] for n in sorted(names) if n in self.repos]


def load_pins(root: Path) -> Pins:
    p = Path(root) / PINS_FILE
    if not p.is_file():
        return Pins()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    apps = {str(a): [str(r) for r in (rs or [])] for a, rs in (data.get("apps") or {}).items()}
    repos = {str(n): Pin(str(n), str(v["github"]), str(v["path"]), str(v["tag"]), str(v["commit"]),
                         str(v["built"]) if v.get("built") else None)
             for n, v in (data.get("repos") or {}).items()}
    return Pins(apps, repos)


def write_pins(root: Path, pins: Pins) -> None:
    lines = [HEADER.rstrip("\n"), f"format: {FORMAT}", "apps:"]
    for app in sorted(pins.apps):
        lines.append(f"  {app}: [{', '.join(pins.apps[app])}]")
    lines.append("repos:")
    for n in sorted(pins.repos):
        p = pins.repos[n]
        built = f", built: '{p.built}'" if p.built else ""
        lines.append(f"  {n}: {{github: {p.github}, path: {p.path}, tag: '{p.tag}', commit: {p.commit}{built}}}")
    path = Path(root) / PINS_FILE
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise ReleaseError(f"git -C {repo} {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


#: Directories whose files an app serves, Markdown included (help pages, terms).
SHIPPING_DIRS = frozenset({"src", "assets", "wwwroot", "public", "static"})


def _non_shipping(path: str) -> bool:
    if path.endswith(".md") and SHIPPING_DIRS & set(path.split("/")[:-1]):
        return False
    return any(fnmatch.fnmatch(path, g) or (g.startswith("**/") and fnmatch.fnmatch(path, g[3:]))
               for g in NON_SHIPPING)


def shipping_changes(repo_dir: Path, a: str, b: str) -> list[str]:
    """The files that differ between commits `a` and `b` and ship (not in NON_SHIPPING), sorted."""
    names = _git(repo_dir, "diff", "--name-only", a, b).splitlines()
    return sorted(n for n in names if n and not _non_shipping(n))


def _gh_json(args: list[str], run=None):
    r = (run or _run)(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return json.loads(r.stdout or "null")


def latest_release(github: str, run=None) -> tuple[str, str] | None:
    """(tag, published_at) of the newest GitHub release of `github` that isn't a pre-release
    or a draft, by publish date; None if it has none."""
    rows = _gh_json(["release", "list", "-R", github, "--exclude-pre-releases", "--exclude-drafts",
                     "--limit", "1", "--json", "tagName,publishedAt"], run)
    if not rows:
        return None
    return rows[0]["tagName"], rows[0]["publishedAt"]


def is_release(github: str, tag: str, run=None) -> tuple[bool, str]:
    """Whether `tag` names a published GitHub release of `github` that isn't a pre-release,
    with the reason when it doesn't."""
    v = _gh_json(["release", "view", tag, "-R", github, "--json", "isPrerelease,isDraft"], run)
    if v is None:
        return False, f"{tag} is not a GitHub release of {github}"
    if v.get("isPrerelease"):
        return False, f"{tag} is a pre-release"
    if v.get("isDraft"):
        return False, f"{tag} is a draft release"
    return True, ""


def check_clones(source_root: Path, pins: list[Pin]) -> tuple[dict[str, dict], list[str]]:
    """Whether each pinned repository's clone (under `source_root`) is at its pin: HEAD is the
    pinned commit and nothing tracked is changed. Returns the versions found, for the take's
    meta.json (`{repo: {tag, commit, released}}`, `tag` None when HEAD isn't the pin), and
    one problem per repository that isn't at its pin."""
    meta: dict[str, dict] = {}
    problems: list[str] = []
    for pin in pins:
        clone = Path(source_root) / pin.path
        if not (clone / ".git").exists():
            problems.append(f"{pin.repo}: no clone at {clone}")
            meta[pin.repo] = {"tag": None, "commit": None, "released": False}
            continue
        head = _git(clone, "rev-parse", "HEAD").strip()
        dirty = bool(_git(clone, "status", "--porcelain", "--untracked-files=no").strip())
        tagged = subprocess.run(["git", "-C", str(clone), "rev-parse", "-q", "--verify",
                                 f"refs/tags/{pin.tag}^{{commit}}"], capture_output=True, text=True)
        at_pin = head == pin.commit
        meta[pin.repo] = {"tag": pin.tag if at_pin else None, "commit": head, "released": at_pin and not dirty}
        if tagged.returncode != 0:
            problems.append(f"{pin.repo}: no tag {pin.tag} in {clone} (run git fetch --tags there)")
        elif not at_pin:
            problems.append(f"{pin.repo}: {clone} is at {head[:12]}, not {pin.tag} "
                            f"(check out {pin.tag}: git -C {clone} switch --detach {pin.tag})")
        elif dirty:
            problems.append(f"{pin.repo}: {clone} has uncommitted changes")
        elif pin.built:
            problem = _stale_build(clone, pin)
            if problem:
                problems.append(problem)
                meta[pin.repo]["released"] = False
    return meta, problems


def _checkout_time(clone: Path) -> float:
    """When HEAD last moved (its newest reflog entry), else the HEAD commit's time."""
    m = re.search(r"@\{(\d+)\}", _git(clone, "reflog", "-1", "--date=unix", "--format=%gd", "HEAD"))
    return float(m.group(1)) if m else float(_git(clone, "log", "-1", "--format=%ct").strip())


def _stale_build(clone: Path, pin: Pin) -> str | None:
    """A problem when `pin.built` is missing or no file in it is newer than the checkout."""
    built = Path(os.path.expandvars(os.path.expanduser(pin.built)))
    built = built if built.is_absolute() else clone / built
    files = [f for f in built.rglob("*") if f.is_file()] if built.is_dir() else ([built] if built.is_file() else [])
    if not files:
        return f"{pin.repo}: no build at {built} (build {pin.tag} before recording)"
    if max(f.stat().st_mtime for f in files) < _checkout_time(clone):
        return (f"{pin.repo}: the build at {built} is older than the checkout of {pin.tag} "
                f"(rebuild it: for a UI, delete it and restart the app)")
    return None


def release_gate(root: Path, apps: Iterable[str], source_root: Path | None, *,
                 unreleased: bool) -> tuple[dict[str, dict], bool]:
    """Before a scene records: the versions of the repositories behind `apps`, and whether the
    take is a draft. Raises ReleaseError when a clone isn't at its pin (or there is no source
    root to check), unless `unreleased`, which records a draft instead."""
    known = load_pins(root)
    apps = set(apps)
    unknown = sorted(a for a in apps if a not in known.apps)
    if unknown and not unreleased:
        raise ReleaseError(f"no release pins for {', '.join(unknown)} in releases.yaml: add the app's "
                           "repositories there, or record a draft with --unreleased")
    pins = known.repos_for(apps)
    if not pins:
        return {}, bool(unknown)
    if source_root is None:
        if unreleased:
            return {p.repo: {"tag": None, "commit": None, "released": False} for p in pins}, True
        raise ReleaseError("can't check the app clones against releases.yaml: set source_root in the "
                           "stack config, or record a draft with --unreleased")
    meta, problems = check_clones(source_root, pins)
    if problems and not unreleased:
        raise ReleaseError("not at the pinned releases (releases.yaml); record a draft with --unreleased:\n  "
                           + "\n  ".join(problems))
    return meta, bool(problems or unknown)


def source_root(explicit: str | None = None) -> Path | None:
    """Where the local clones are: `explicit`, else $DEMO_VIDEOS_SOURCE_ROOT, else the stack
    config's `source_root`."""
    value = explicit or os.environ.get("DEMO_VIDEOS_SOURCE_ROOT")
    if not value:
        try:
            from .stack import load

            value = getattr(load(), "source_root", None)
        except Exception:  # noqa: BLE001 - no usable stack config means no source root
            value = None
    return Path(value) if value else None


def main(args) -> int:
    from . import paths

    root = paths.find_root()
    pins = load_pins(root)
    if not pins.repos:
        print(f"demo-videos releases: no pins in {root / PINS_FILE}", file=sys.stderr)
        return 2
    if args.update:
        src = source_root()
        if src is None:
            print("demo-videos releases: --update needs the clones: set source_root in the stack config "
                  "or $DEMO_VIDEOS_SOURCE_ROOT", file=sys.stderr)
            return 2
        for spec in args.update:
            name, _, tag = spec.partition("=")
            pin = pins.repos.get(name)
            if pin is None or not tag:
                print(f"demo-videos releases: {spec!r}: expected <Repo>=<tag> with a repo from "
                      f"{PINS_FILE} ({', '.join(sorted(pins.repos))})", file=sys.stderr)
                return 2
            ok, why = is_release(pin.github, tag)
            if not ok:
                print(f"demo-videos releases: {name}: {why}; pins must be GitHub releases", file=sys.stderr)
                return 2
            try:
                sha = _git(src / pin.path, "rev-parse", f"{tag}^{{commit}}").strip()
            except ReleaseError as e:
                print(f"demo-videos releases: {name}: {e} (run git fetch --tags in {src / pin.path})",
                      file=sys.stderr)
                return 2
            pins.repos[name] = Pin(name, pin.github, pin.path, tag, sha, pin.built)
            print(f"{name}: pinned {pin.tag} -> {tag} ({sha[:12]})")
        write_pins(root, pins)
        return 0
    for name in sorted(pins.repos):
        pin = pins.repos[name]
        latest = latest_release(pin.github)
        tag = latest[0] if latest else "(none)"
        print(f"{name} pinned {pin.tag} latest {tag}" + (" newer" if latest and tag != pin.tag else ""))
    return 0
