"""The `video.yaml` manifest: dataclasses, loader and validator.

A manifest describes one video: video-level settings, its scenes (chapters) and each scene's
beats (narration units). See README.md ("Adding or changing a video") for an annotated
example, and `demo-videos validate` for the checks.

Loading never raises on bad content: `load_video()` returns the parsed `Video` (as far as it
could be parsed) plus a list of `Issue`s. `validate_video()` adds the cross-file checks
(scripts, templates, voice presets, budgets).
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from . import paths
from .shared import load_voices

SceneKind = Literal["slide", "app"]

#: Crucible apps a scene can target. `fixture` is the static test page bundled in
#: `demo_videos/fixtures/` (used by the self-test fixture, `pipeline/tests/fixtures/_selftest`).
APPS = (
    "alloy",
    "blueprint",
    "caster",
    "cite",
    "gallery",
    "gameboard",
    "ghosts",
    "grayspace",
    "player",
    "ranger",
    "steamfitter",
    "topomojo",
    "fixture",
)

#: Narration speed assumed by the budget check (words per second, after Kokoro speed 1.25).
#: Deliberately a little slow, so the estimate errs long.
WORDS_PER_SECOND = 2.9
#: Fixed time per scene: 0.8 s fade in, 0.6 s narration lead, 0.8 s fade out.
SCENE_OVERHEAD_S = 2.2
#: Pause assumed after each sentence when estimating narration length.
SENTENCE_PAUSE_S = 0.25

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
VIDEO_ID_RE = re.compile(r"^_?[a-z0-9][a-z0-9-]*$")
FIXTURE_PREFIX = "fixture:"


@dataclass
class Issue:
    """One validation problem. `level` is "error" (fails validation) or "warning"."""

    level: Literal["error", "warning"]
    where: str  # file path, optionally with a manifest location: "videos/x/video.yaml: scenes[1]"
    message: str
    rule: str | None = None  # a Revision 3 rule id (demo_videos.rules); --strict makes its warnings errors

    def __str__(self) -> str:
        return f"{self.where}: {self.level}: {self.message}"


@dataclass
class Link:
    label: str
    url: str


@dataclass
class Closing:
    """The old closing card the assembler appends after the last scene (deprecated in Revision
    3: end the video with a slide scene using slides/outro.html instead)."""

    text: str
    links: list[Link] = field(default_factory=list)


@dataclass
class Allow:
    """A per-beat opt-out of one Revision 3 text rule (demo_videos.rules), with its reason."""

    rule: str
    reason: str


@dataclass
class Beat:
    """One narration unit. In app scenes it is the span between `demo.beat(id)` calls; in
    slide scenes it is one slide (`template` rendered with `vars`)."""

    id: str
    text: str = ""  # narration as written (captions use this); empty = silent
    hold_min_s: float = 0.0  # the beat lasts at least this long
    timelapse: bool = False  # allow up to 8x speed-up instead of 2x
    template: str | None = None  # slide beats: HTML template, relative to videos/_shared/
    vars: dict[str, Any] = field(default_factory=dict)  # slide beats: template variables
    allow: list[Allow] = field(default_factory=list)  # opt-outs of Revision 3 text rules
    cut: bool = False  # a reused script's beat left out of this video (off camera, not narrated)

    @property
    def silent(self) -> bool:
        return not self.text.strip()

    def estimated_s(self) -> float:
        """Rough narrated length (seconds), for the budget check."""
        return max(self.hold_min_s, estimate_narration_s(self.text))


@dataclass
class SeedCall:
    """A seed helper run around a take (`before:` / `after:`): `seed/<app>.py`'s public
    function `call`, called as `call(<AppSeed signed in as admin>, *args)`."""

    app: str
    call: str
    args: list[Any] = field(default_factory=list)


@dataclass
class Scene:
    id: str
    title: str  # chapter title
    kind: SceneKind
    budget_s: float
    beats: list[Beat]
    app: str | None = None
    start_url: str | None = None  # absolute URL, path on the app's base URL, or fixture:<path>
    script: str | None = None  # relative to the video directory
    login: str | None = None  # seed user signed in off camera before `run`
    expect: str | None = None  # the end state, in prose
    before: list[SeedCall] = field(default_factory=list)  # after sign-in, before the page loads
    after: list[SeedCall] = field(default_factory=list)  # off camera when the take ends
    lane: str | None = None  # `record --parallel`: scenes of one lane never record at once

    @property
    def kept_beats(self) -> list[Beat]:
        """The beats this video films and narrates (every beat but the `cut: true` ones)."""
        return [b for b in self.beats if not b.cut]

    @property
    def trailing_cut(self) -> list[str]:
        """Ids of the cut beats after the last kept one: the take ends at the first of them."""
        out: list[str] = []
        for b in reversed(self.beats):
            if not b.cut:
                break
            out.insert(0, b.id)
        return out

    def estimated_s(self) -> float:
        return SCENE_OVERHEAD_S + sum(b.estimated_s() for b in self.kept_beats)

    def beat(self, beat_id: str) -> Beat:
        for b in self.beats:
            if b.id == beat_id:
                return b
        raise KeyError(beat_id)


@dataclass
class Video:
    id: str
    title: str
    voice: str  # preset name in videos/_shared/voices.yaml
    output_name: str  # file stem of the published MP4, captions and transcript
    budget_total_s: float
    closing: Closing | None  # deprecated: None for videos that end with slides/outro.html
    scenes: list[Scene]
    footer: str | None = None
    seed: list[str] = field(default_factory=list)  # apps seeded before recording (seed/<app>.py)
    max_runtime_s: float | None = None  # the estimated runtime's limit (rule `runtime`)
    path: Path | None = None  # the video.yaml this was loaded from

    @property
    def directory(self) -> Path:
        assert self.path is not None
        return self.path.parent

    @property
    def title_beat(self) -> tuple[str, str] | None:
        """(scene id, beat id) of the video's title slide, which is also its poster: the one
        title card (slides/title.html), or for the platform video, which has none, its one
        Crucible entry slate (slides/platform-entry.html). None when there isn't exactly one."""
        from .rules import PLATFORM_ENTRY_TEMPLATE, TITLE_TEMPLATE

        for template in (TITLE_TEMPLATE, PLATFORM_ENTRY_TEMPLATE):
            found = [(sc.id, b.id) for sc in self.scenes if sc.kind == "slide" for b in sc.kept_beats
                     if b.template == template]
            if found:
                return found[0] if len(found) == 1 else None
        return None

    def scene(self, scene_id: str) -> Scene:
        for s in self.scenes:
            if s.id == scene_id:
                return s
        raise KeyError(scene_id)

    def script_path(self, scene: Scene) -> Path | None:
        return self.directory / scene.script if scene.script else None


def estimate_narration_s(text: str) -> float:
    words = len(text.split())
    if not words:
        return 0.0
    sentences = max(1, len(re.findall(r"[.!?](\s|$)", text)))
    return words / WORDS_PER_SECOND + sentences * SENTENCE_PAUSE_S


# --------------------------------------------------------------------------------------
# Parsing


class _Ctx:
    def __init__(self, file: str):
        self.file = file
        self.issues: list[Issue] = []

    def error(self, loc: str, msg: str) -> None:
        self.issues.append(Issue("error", f"{self.file}: {loc}" if loc else self.file, msg))

    def warning(self, loc: str, msg: str) -> None:
        self.issues.append(Issue("warning", f"{self.file}: {loc}" if loc else self.file, msg))

    def rule(self, error: bool, loc: str, msg: str, rule: str) -> None:
        self.issues.append(Issue("error" if error else "warning", f"{self.file}: {loc}" if loc else self.file, msg, rule))


_VIDEO_KEYS = {"id", "title", "voice", "output_name", "budget_total_s", "closing", "footer", "seed", "scenes",
               "max_runtime_s"}
_SCENE_KEYS = {"id", "title", "kind", "budget_s", "app", "start_url", "script", "login", "expect", "beats",
               "before", "after", "lane"}
_BEAT_KEYS = {"id", "text", "hold_min_s", "timelapse", "template", "vars", "allow", "cut"}


def _check_keys(ctx: _Ctx, loc: str, data: dict, allowed: set[str], required: set[str]) -> None:
    for k in sorted(set(data) - allowed):
        ctx.error(loc, f"unknown key {k!r} (allowed: {', '.join(sorted(allowed))})")
    for k in sorted(required - set(data)):
        ctx.error(loc, f"missing required key {k!r}")


def _str(ctx: _Ctx, loc: str, data: dict, key: str, default: str | None = None) -> str | None:
    v = data.get(key, default)
    if v is None:
        return None
    if not isinstance(v, str):
        ctx.error(loc, f"{key!r} must be a string, got {type(v).__name__}")
        return str(v)
    return v


def _num(ctx: _Ctx, loc: str, data: dict, key: str, default: float = 0.0) -> float:
    v = data.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        ctx.error(loc, f"{key!r} must be a number, got {v!r}")
        return default
    if v < 0:
        ctx.error(loc, f"{key!r} must not be negative, got {v}")
    return float(v)


def _parse_beat(ctx: _Ctx, loc: str, data: Any) -> Beat | None:
    if not isinstance(data, dict):
        ctx.error(loc, "a beat must be a mapping")
        return None
    _check_keys(ctx, loc, data, _BEAT_KEYS, {"id"})
    timelapse = data.get("timelapse", False)
    if not isinstance(timelapse, bool):
        ctx.error(loc, f"'timelapse' must be true or false, got {timelapse!r}")
        timelapse = False
    cut = data.get("cut", False)
    if not isinstance(cut, bool):
        ctx.error(loc, f"'cut' must be true or false, got {cut!r}")
        cut = False
    vars_ = data.get("vars") or {}
    if not isinstance(vars_, dict):
        ctx.error(loc, "'vars' must be a mapping")
        vars_ = {}
    return Beat(
        id=_str(ctx, loc, data, "id") or "",
        text=_str(ctx, loc, data, "text", "") or "",
        hold_min_s=_num(ctx, loc, data, "hold_min_s"),
        timelapse=timelapse,
        template=_str(ctx, loc, data, "template"),
        vars=vars_,
        allow=_parse_allow(ctx, loc, data.get("allow")),
        cut=cut,
    )


def _parse_seed_calls(ctx: _Ctx, loc: str, key: str, data: Any) -> list[SeedCall]:
    """`before:` / `after:`: a list of `{app: <seed app>, call: <helper>, args: [...]}`."""
    if data is None:
        return []
    if not isinstance(data, list):
        ctx.error(loc, f"{key!r} must be a list of {{app, call, args}} mappings")
        return []
    out = []
    for i, d in enumerate(data):
        cloc = f"{loc}.{key}[{i}]"
        if not isinstance(d, dict):
            ctx.error(cloc, f"a {key} entry is a mapping {{app: <seed app>, call: <function>, args: [...]}}, got {d!r}")
            continue
        _check_keys(ctx, cloc, d, {"app", "call", "args"}, {"app", "call"})
        args = d.get("args") or []
        if not isinstance(args, list):
            ctx.error(cloc, f"'args' must be a list, got {args!r}")
            args = []
        out.append(SeedCall(app=_str(ctx, cloc, d, "app") or "", call=_str(ctx, cloc, d, "call") or "", args=args))
    return out


def _parse_allow(ctx: _Ctx, loc: str, data: Any) -> list[Allow]:
    """`allow: [{rule: <text rule id>, reason: <why it is a false positive>}]`."""
    from .rules import TEXT_RULES

    if data is None:
        return []
    if not isinstance(data, list):
        ctx.error(loc, "'allow' must be a list of {rule, reason} mappings")
        return []
    out = []
    for i, a in enumerate(data):
        aloc = f"{loc}.allow[{i}]"
        if not isinstance(a, dict):
            ctx.error(aloc, f"an allow entry is a mapping {{rule: <rule id>, reason: <why>}}, got {a!r} (the reason is required)")
            continue
        _check_keys(ctx, aloc, a, {"rule", "reason"}, {"rule", "reason"})
        rule, reason = a.get("rule"), a.get("reason")
        if rule not in TEXT_RULES:
            ctx.error(aloc, f"unknown rule {rule!r}: a beat can allow only {', '.join(TEXT_RULES)}")
            continue
        if not isinstance(reason, str) or not reason.strip():
            if "reason" in a:
                ctx.error(aloc, f"allow {rule!r} needs a reason: why this is a false positive")
            continue
        out.append(Allow(rule=rule, reason=reason))
    return out


def _parse_scene(ctx: _Ctx, loc: str, data: Any) -> Scene | None:
    if not isinstance(data, dict):
        ctx.error(loc, "a scene must be a mapping")
        return None
    _check_keys(ctx, loc, data, _SCENE_KEYS, {"id", "title", "kind", "budget_s", "beats"})
    beats_data = data.get("beats") or []
    if not isinstance(beats_data, list):
        ctx.error(loc, "'beats' must be a list")
        beats_data = []
    beats = [b for i, bd in enumerate(beats_data) if (b := _parse_beat(ctx, f"{loc}.beats[{i}]", bd))]
    return Scene(
        id=_str(ctx, loc, data, "id") or "",
        title=_str(ctx, loc, data, "title") or "",
        kind=_str(ctx, loc, data, "kind") or "",  # type: ignore[arg-type]
        budget_s=_num(ctx, loc, data, "budget_s"),
        beats=beats,
        app=_str(ctx, loc, data, "app"),
        start_url=_str(ctx, loc, data, "start_url"),
        script=_str(ctx, loc, data, "script"),
        login=_str(ctx, loc, data, "login"),
        expect=_str(ctx, loc, data, "expect"),
        before=_parse_seed_calls(ctx, loc, "before", data.get("before")),
        after=_parse_seed_calls(ctx, loc, "after", data.get("after")),
        lane=_str(ctx, loc, data, "lane"),
    )


def _parse_closing(ctx: _Ctx, data: Any) -> Closing:
    if not isinstance(data, dict):
        ctx.error("closing", "'closing' must be a mapping with 'text' and 'links'")
        return Closing(text="")
    _check_keys(ctx, "closing", data, {"text", "links"}, {"text"})
    links = []
    for i, ld in enumerate(data.get("links") or []):
        loc = f"closing.links[{i}]"
        if not isinstance(ld, dict):
            ctx.error(loc, "a link must be a mapping with 'label' and 'url'")
            continue
        _check_keys(ctx, loc, ld, {"label", "url"}, {"label", "url"})
        links.append(Link(label=_str(ctx, loc, ld, "label") or "", url=_str(ctx, loc, ld, "url") or ""))
    return Closing(text=_str(ctx, "closing", data, "text") or "", links=links)


def _parse_seed(ctx: _Ctx, data: Any) -> list[str]:
    if data is None:
        return []
    if not isinstance(data, list) or not all(isinstance(a, str) for a in data):
        ctx.error("seed", f"'seed' must be a list of app names (seed/<app>.py), got {data!r}")
        return [a for a in data if isinstance(a, str)] if isinstance(data, list) else []
    return list(data)


def parse_video(data: Any, file: str = "video.yaml", path: Path | None = None) -> tuple[Video | None, list[Issue]]:
    """Parse already-loaded YAML data. Checks types and keys only (see `validate_video`)."""
    ctx = _Ctx(file)
    if not isinstance(data, dict):
        ctx.error("", "the manifest must be a YAML mapping")
        return None, ctx.issues
    _check_keys(ctx, "", data, _VIDEO_KEYS, _VIDEO_KEYS - {"footer", "seed", "closing", "max_runtime_s"})
    scenes_data = data.get("scenes") or []
    if not isinstance(scenes_data, list):
        ctx.error("", "'scenes' must be a list")
        scenes_data = []
    scenes = [s for i, sd in enumerate(scenes_data) if (s := _parse_scene(ctx, f"scenes[{i}]", sd))]
    video = Video(
        id=_str(ctx, "", data, "id") or "",
        title=_str(ctx, "", data, "title") or "",
        voice=_str(ctx, "", data, "voice") or "",
        output_name=_str(ctx, "", data, "output_name") or "",
        budget_total_s=_num(ctx, "", data, "budget_total_s"),
        closing=_parse_closing(ctx, data["closing"]) if "closing" in data else None,
        scenes=scenes,
        footer=_str(ctx, "", data, "footer"),
        seed=_parse_seed(ctx, data.get("seed")),
        max_runtime_s=_num(ctx, "", data, "max_runtime_s") if data.get("max_runtime_s") is not None else None,
        path=path,
    )
    return video, ctx.issues


def load_video(path: Path, root: Path | None = None) -> tuple[Video | None, list[Issue]]:
    """Read and parse a `video.yaml`."""
    file = paths.display(path, root)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, [Issue("error", file, "file not found")]
    except yaml.YAMLError as e:
        return None, [Issue("error", file, f"invalid YAML: {e}")]
    return parse_video(data, file, path.resolve())


# --------------------------------------------------------------------------------------
# Scene scripts (static checks)


@dataclass
class ScriptInfo:
    beat_ids: list[str]  # literal ids passed to demo.beat(...), in source order
    dynamic_beats: int  # demo.beat(...) calls with a non-literal argument
    functions: dict[str, int]  # top-level function name -> positional parameter count
    #: a module-level `REUSES = ["<video>/scenes/<file>.py", ...]`: the scene files, of this
    #: video or another, that the script loads (helpers), paths relative to videos/. None: no
    #: REUSES; a non-literal REUSES gives `reuses_error`.
    reuses: list[str] | None = None
    reuses_error: str | None = None


def scan_script(source: str, filename: str = "<script>") -> ScriptInfo:
    """Find `<anything>.beat("id")` calls, top-level functions and a module-level `REUSES`
    list. Raises SyntaxError."""
    tree = ast.parse(source, filename=filename)
    found: list[tuple[int, int, str]] = []
    dynamic = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "beat":
            arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "id"), None)
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                found.append((node.lineno, node.col_offset, arg.value))
            else:
                dynamic += 1
    beat_ids = [b for _, _, b in sorted(found)]  # ast.walk is breadth first: sort to source order
    functions = {
        n.name: len(n.args.posonlyargs) + len(n.args.args)
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    reuses: list[str] | None = None
    reuses_error: str | None = None
    for n in tree.body:
        targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) else []
        if not any(isinstance(t, ast.Name) and t.id == "REUSES" for t in targets):
            continue
        val = getattr(n, "value", None)
        if (isinstance(val, (ast.List, ast.Tuple))
                and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in val.elts)):
            reuses = [e.value for e in val.elts]  # type: ignore[union-attr]
        else:
            reuses_error = "REUSES must be a literal list of strings (\"<video>/scenes/<file>.py\")"
    return ScriptInfo(beat_ids=beat_ids, dynamic_beats=dynamic, functions=functions, reuses=reuses,
                      reuses_error=reuses_error)


# --------------------------------------------------------------------------------------
# Reusing another video's scene scripts (a cross-app video such as videos/platform)


def reused_scenes_dir(root: Path, target: Path, own: Path | None = None) -> Path | None:
    """The `videos/<video>/scenes/` directory `target` is in, if that is another video's
    (not `_shared`, `_selftest` or any `_` directory, and not `own`, the reusing video's
    directory). None otherwise."""
    videos = paths.videos_dir(root).resolve()
    try:
        rel = target.resolve().relative_to(videos)
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) < 3 or parts[1] != "scenes" or parts[0].startswith(("_", ".")):
        return None
    d = videos / parts[0]
    if own is not None and d == own.resolve():
        return None
    if not (d / "video.yaml").is_file():
        return None
    return d / "scenes"


def reused_videos(video: Video, root: Path) -> list[str]:
    """Ids of the other videos whose `scenes/` this video's scenes run: a `script:` in another
    video's scenes/ directory, or a `REUSES` entry in one of its scripts. Empty for a video
    that reuses nothing (every app video)."""
    if video.path is None:
        return []
    found: set[str] = set()
    for scene in video.scenes:
        script = video.script_path(scene) if scene.kind == "app" else None
        if script is None or not script.is_file():
            continue
        d = reused_scenes_dir(root, script, video.directory)
        if d is not None:
            found.add(d.parent.name)
        try:
            info = scan_script(script.read_text(encoding="utf-8"), str(script))
        except (SyntaxError, ValueError):
            continue
        for ref in info.reuses or []:
            d = reused_scenes_dir(root, paths.videos_dir(root) / ref, video.directory)
            if d is not None:
                found.add(d.parent.name)
    return sorted(found)


# --------------------------------------------------------------------------------------
# Validation


def validate_video(video: Video, root: Path, file: str) -> list[Issue]:
    """Cross-checks on a parsed video. `root` is the repo root."""
    ctx = _Ctx(file)
    shared = paths.shared_dir(root)

    if not VIDEO_ID_RE.match(video.id):
        ctx.error("id", f"video id {video.id!r} must be lowercase letters, digits and '-' (an optional leading '_')")
    if video.path is not None and video.path.parent.name != video.id:
        ctx.error("id", f"video id {video.id!r} must match its directory name {video.path.parent.name!r}")
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", video.output_name):
        ctx.error("output_name", f"{video.output_name!r} must be a plain file name stem (letters, digits, '.', '_', '-')")
    if not video.title.strip():
        ctx.error("title", "must not be empty")

    voices, voice_issues = load_voices(shared / "voices.yaml", root)
    ctx.issues.extend(voice_issues)
    if voices is not None and video.voice not in voices:
        ctx.error("voice", f"unknown voice preset {video.voice!r}; videos/_shared/voices.yaml has: {', '.join(sorted(voices)) or 'none'}")

    for i, link in enumerate(video.closing.links if video.closing else []):
        if not re.match(r"^https?://", link.url):
            ctx.error(f"closing.links[{i}]", f"url {link.url!r} must start with http:// or https://")
    _check_revision_3(ctx, video, shared)

    _check_seed(ctx, video, root)
    if video.max_runtime_s is not None and video.max_runtime_s <= 0:
        ctx.error("max_runtime_s", "must be greater than 0")

    if not video.scenes:
        ctx.error("scenes", "a video needs at least one scene")

    seen_scenes: set[str] = set()
    for si, scene in enumerate(video.scenes):
        loc = f"scenes[{si}] ({scene.id})"
        if not ID_RE.match(scene.id):
            ctx.error(loc, f"scene id {scene.id!r} must be lowercase letters, digits and '-'")
        if scene.id in seen_scenes:
            ctx.error(loc, f"duplicate scene id {scene.id!r}")
        seen_scenes.add(scene.id)
        if scene.kind not in ("slide", "app"):
            ctx.error(loc, f"kind must be 'slide' or 'app', got {scene.kind!r}")
        if scene.app is not None and scene.app not in APPS:
            ctx.error(loc, f"unknown app {scene.app!r} (known: {', '.join(APPS)})")
        if scene.budget_s <= 0:
            ctx.error(loc, "budget_s must be greater than 0")
        if not scene.beats:
            ctx.error(loc, "a scene needs at least one beat")
        elif not scene.kept_beats:
            ctx.error(loc, "every beat is cut: a scene must keep at least one beat")
        if scene.lane is not None and not ID_RE.match(scene.lane):
            ctx.error(loc, f"lane {scene.lane!r} must be lowercase letters, digits and '-'")
        if scene.kind == "slide":
            for key in ("before", "after", "lane"):
                if getattr(scene, key):
                    ctx.error(loc, f"slide scenes take no {key!r}")
        else:
            _check_seed_calls(ctx, loc, video, scene, root)

        seen_beats: set[str] = set()
        for bi, beat in enumerate(scene.beats):
            bloc = f"{loc}.beats[{bi}] ({beat.id})"
            if not ID_RE.match(beat.id):
                ctx.error(bloc, f"beat id {beat.id!r} must be lowercase letters, digits and '-'")
            if beat.id in seen_beats:
                ctx.error(bloc, f"duplicate beat id {beat.id!r} in scene {scene.id!r}")
            seen_beats.add(beat.id)
            if beat.cut:
                if scene.kind == "slide":
                    ctx.error(bloc, "'cut' only applies to app scenes (leave a slide out instead)")
                for key in ("text", "hold_min_s", "template", "vars", "timelapse", "allow"):
                    if getattr(beat, key):
                        ctx.error(bloc, f"a cut beat is neither filmed nor narrated: it takes no {key!r}")
            if scene.kind == "slide":
                if not beat.template:
                    ctx.error(bloc, "slide beats need a 'template' (an HTML file under videos/_shared/)")
                elif not _inside(shared / beat.template, shared):
                    ctx.error(bloc, f"template {beat.template!r} must stay inside videos/_shared/")
                elif not (shared / beat.template).is_file():
                    ctx.error(bloc, f"template {beat.template!r} not found in videos/_shared/")
                if beat.timelapse:
                    ctx.error(bloc, "'timelapse' only applies to app scenes")
            elif scene.kind == "app" and (beat.template or beat.vars):
                ctx.error(bloc, "'template' and 'vars' only apply to slide scenes")

        if scene.kind == "slide":
            for key in ("script", "start_url", "login"):
                if getattr(scene, key):
                    ctx.error(loc, f"slide scenes take no {key!r}")
        elif scene.kind == "app":
            for key in ("app", "start_url", "script"):
                if not getattr(scene, key):
                    ctx.error(loc, f"app scenes need {key!r}")
            if not scene.expect:
                ctx.warning(loc, "app scene has no 'expect' (the end state, in prose)")
            _check_start_url(ctx, loc, scene, root)
            if scene.script and video.path is not None:
                _check_script(ctx, loc, video, scene, root)

        est = scene.estimated_s()
        if scene.budget_s > 0 and est > scene.budget_s:
            ctx.error(
                loc,
                f"over budget: narration and holds need about {est:.1f} s, budget_s is {scene.budget_s:g} s "
                f"(estimate: {WORDS_PER_SECOND} words/s, plus {SCENE_OVERHEAD_S} s of fades)",
            )

    total = sum(s.budget_s for s in video.scenes)
    if video.budget_total_s <= 0:
        ctx.error("budget_total_s", "must be greater than 0")
    elif total > video.budget_total_s:
        ctx.error("budget_total_s", f"the scenes' budget_s add up to {total:g} s, more than budget_total_s {video.budget_total_s:g} s")
    return ctx.issues


from .rules import ENTRY_TEMPLATES, OUTRO_TEMPLATE, PLATFORM_ENTRY_TEMPLATE, TITLE_TEMPLATE  # noqa: E402


def _check_revision_3(ctx: _Ctx, video: Video, shared: Path) -> None:
    """Revision 3 (docs/video-authoring.md, "Revision 3"): the reviewer's rules, each with a rule
    id (demo_videos.rules), plus the slide templates' own variables. Rule findings are errors in
    a video on the Revision 3 slides and warnings in one not yet converted (except "made-up",
    "learner" and "fictional-example", errors everywhere); a slide variable used wrongly is an
    error."""
    from . import rules

    if video.title_beat is None:
        cards = [f"{sc.id}/{b.id}" for sc in video.scenes if sc.kind == "slide" for b in sc.kept_beats
                 if b.template in (TITLE_TEMPLATE, PLATFORM_ENTRY_TEMPLATE)]
        ctx.error("scenes", f"needs exactly one title slide, its poster: one {TITLE_TEMPLATE} beat (or, in the "
                            f"platform video, one {PLATFORM_ENTRY_TEMPLATE} beat); found "
                            f"{', '.join(cards) if cards else 'none'} (docs/video-authoring.md, Revision 3 rule 5)")

    for si, scene in enumerate(video.scenes):
        if scene.kind != "slide":
            continue
        for bi, beat in enumerate(scene.beats):
            if not beat.template:
                continue
            bloc = f"scenes[{si}] ({scene.id}).beats[{bi}] ({beat.id})"
            logo = beat.vars.get("logo")
            if logo is not None:
                if not isinstance(logo, str) or "/" in logo or not (shared / "slides" / "logos" / logo).is_file():
                    have = sorted(p.name for p in (shared / "slides" / "logos").glob("*.*") if p.suffix in (".svg", ".png"))
                    ctx.error(bloc, f"vars.logo {logo!r} is not a file in videos/_shared/slides/logos/ (have: {', '.join(have)})")
            if beat.template in ENTRY_TEMPLATES and not isinstance(beat.vars.get("app"), str):
                ctx.error(bloc, f"{beat.template} needs vars.app (the app's name)")
            tagline = beat.vars.get("tagline")
            if beat.template == PLATFORM_ENTRY_TEMPLATE and (not isinstance(tagline, str) or not tagline.strip()):
                ctx.error(bloc, f"{PLATFORM_ENTRY_TEMPLATE} needs vars.tagline (one line under the Crucible wordmark)")
            name = beat.vars.get("app")
            if beat.template == TITLE_TEMPLATE and logo is not None and isinstance(name, str) and len(name) > 12:
                ctx.warning(bloc, f"vars.app {name!r} is long for the title card with a logo (it may wrap): keep it to the app's name")

    findings, notes = rules.check(video)
    for f in findings:
        ctx.rule(f.error, f.loc, f.message, f.rule)
    for loc, msg in notes:
        ctx.warning(loc, msg)


def _inside(p: Path, parent: Path) -> bool:
    try:
        p.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _check_seed(ctx: _Ctx, video: Video, root: Path) -> None:
    from .seeding import available

    have = available(root)
    for i, app in enumerate(video.seed):
        if app in video.seed[:i]:
            ctx.error(f"seed[{i}]", f"{app!r} is listed twice")
        elif not ID_RE.match(app) or app not in have:
            ctx.error(f"seed[{i}]", f"no seed module for {app!r}: seed/ has {', '.join(have) or 'none'}")
    from .seeding import order_problems

    for i, app, first in order_problems(video.seed):
        ctx.rule(False, f"seed[{i}]",
                 f"[seed-order] seed lists {app!r} before {first!r}, which it links to: list {first!r} first "
                 f"(demo_videos.seeding.SEED_AFTER; a warning, an error under --strict)", "seed-order")


def _check_seed_calls(ctx: _Ctx, loc: str, video: Video, scene: Scene, root: Path) -> None:
    """`before:` / `after:`: the app is in the video's `seed:` list, and `seed/<app>.py`
    defines a public top-level function `call` taking the AppSeed plus `args` (static)."""
    from .seeding import seed_dir

    for key in ("before", "after"):
        for i, c in enumerate(getattr(scene, key)):
            cloc = f"{loc}.{key}[{i}]"
            if c.app not in video.seed:
                ctx.error(cloc, f"app {c.app!r} is not in the video's seed: list ({', '.join(video.seed) or 'empty'})")
                continue
            if not c.call or c.call.startswith("_") or not c.call.isidentifier():
                ctx.error(cloc, f"call {c.call!r} must be the name of a public function in seed/{c.app}.py")
                continue
            f = seed_dir(root) / f"{c.app}.py"
            try:
                info = scan_script(f.read_text(encoding="utf-8"), str(f))
            except (OSError, SyntaxError) as e:
                ctx.error(cloc, f"cannot read seed/{c.app}.py: {e}")
                continue
            if c.call not in info.functions:
                ctx.error(cloc, f"seed/{c.app}.py defines no function {c.call!r}")
            elif info.functions[c.call] < 1 + len(c.args):
                ctx.error(cloc, f"seed/{c.app}.py: {c.call}() takes {info.functions[c.call]} positional "
                                f"argument(s), but it is called with the AppSeed plus {len(c.args)} arg(s)")


def _check_start_url(ctx: _Ctx, loc: str, scene: Scene, root: Path) -> None:
    url = scene.start_url
    if not url:
        return
    if url.startswith(FIXTURE_PREFIX):
        rel = url[len(FIXTURE_PREFIX):]
        fx = paths.fixtures_dir()
        if not _inside(fx / rel, fx) or not (fx / rel).is_file():
            ctx.error(loc, f"start_url {url!r}: no such file in pipeline/demo_videos/fixtures/")
        if scene.app != "fixture":
            ctx.error(loc, "fixture: start URLs need app: fixture")
    elif not (url.startswith("/") or re.match(r"^https?://", url)):
        ctx.error(loc, f"start_url {url!r} must be a path on the app ('/...'), an http(s) URL, or fixture:<file>")


def _check_script(ctx: _Ctx, loc: str, video: Video, scene: Scene, root: Path) -> None:
    script = video.script_path(scene)
    assert script is not None and scene.script is not None
    reused = None
    if not _inside(script, video.directory):
        reused = reused_scenes_dir(root, script, video.directory)
        if reused is None:
            ctx.error(loc, f"script {scene.script!r} must be inside the video directory, or in another "
                           "video's scenes/ directory (../<video>/scenes/<file>.py; not _shared or _selftest)")
            return
    if not script.is_file():
        ctx.error(loc, f"script {scene.script!r} not found (looked for {paths.display(script, root)})")
        return
    sfile = paths.display(script, root)
    try:
        info = scan_script(script.read_text(encoding="utf-8"), sfile)
    except SyntaxError as e:
        ctx.issues.append(Issue("error", f"{sfile}:{e.lineno}", f"syntax error: {e.msg}"))
        return
    if info.reuses_error:
        ctx.issues.append(Issue("error", sfile, info.reuses_error))
    for ref in info.reuses or []:
        target = paths.videos_dir(root) / ref
        if reused_scenes_dir(root, target, video.directory) is None and not _inside(target, video.directory):
            ctx.issues.append(Issue("error", sfile, f"REUSES {ref!r} must be <video>/scenes/<file> of this video "
                                                    "or another (relative to videos/; not _shared or _selftest)"))
        elif not target.is_file():
            ctx.issues.append(Issue("error", sfile, f"REUSES {ref!r}: no such file under videos/"))
    if info.functions.get("run") != 2:
        ctx.issues.append(Issue("error", sfile, "a scene script must define run(demo, vars)"))
    if "setup" in info.functions and info.functions["setup"] != 2:
        ctx.issues.append(Issue("error", sfile, "setup must take (demo, vars)"))
    manifest_ids = [b.id for b in scene.beats]
    for bid in manifest_ids:
        if bid not in info.beat_ids:
            ctx.error(loc, f'beat {bid!r} is never started in {sfile}: add demo.beat("{bid}")')
    for bid in sorted(set(info.beat_ids) - set(manifest_ids)):
        ctx.issues.append(Issue("error", sfile, f'demo.beat("{bid}") has no beat {bid!r} in scene {scene.id!r} of video.yaml'))
    for bid in sorted({b for b in info.beat_ids if info.beat_ids.count(b) > 1}):
        ctx.issues.append(Issue("error", sfile, f'demo.beat("{bid}") is called more than once'))
    if info.dynamic_beats:
        ctx.issues.append(Issue("warning", sfile, f"{info.dynamic_beats} demo.beat(...) call(s) with a non-literal id can't be checked"))
    ordered = [b for b in info.beat_ids if b in manifest_ids]
    if not info.dynamic_beats and ordered == list(dict.fromkeys(ordered)) and ordered != [b for b in manifest_ids if b in ordered]:
        ctx.warning(loc, f"the script starts beats in a different order ({', '.join(ordered)}) than video.yaml lists them")


def check_video_file(path: Path, root: Path) -> tuple[Video | None, list[Issue]]:
    """Load and fully validate one video.yaml."""
    video, issues = load_video(path, root)
    if video is None:
        return None, issues
    if any(i.level == "error" for i in issues):
        # Structural errors: cross-checks would mostly repeat them.
        return video, issues
    return video, issues + validate_video(video, root, paths.display(path, root))


def discover(root: Path, targets: list[Path] | None = None) -> list[Path]:
    """The video.yaml files to validate: every videos/*/video.yaml, or those under `targets`
    (each a video.yaml, a video directory, or a directory of videos)."""
    if not targets:
        return sorted(paths.videos_dir(root).glob("*/video.yaml"))
    found: list[Path] = []
    for t in targets:
        if t.is_file():
            found.append(t)
        elif (t / "video.yaml").is_file():
            found.append(t / "video.yaml")
        elif t.is_dir():
            found.extend(sorted(t.glob("*/video.yaml")))
        else:
            found.append(t)  # reported as not found
    return found
