"""Timeline math: from a take's events, edits and freezes plus the narration lengths to a
frame-exact plan of every scene, and the timeline.json that maps output time to source.

Pure Python, no ffmpeg: `demo_videos.assemble` turns a `ScenePlan` into ffmpeg commands.

The rules ("Assembly" in the plan, formats in pipeline/FORMATS.md):

- **Beat windows** run from one `beat` event to the next (the last ends at the take's
  duration). Footage before the first `beat()` is dropped.
- **Removed spans:** `hidden()` spans and edits.json cuts (joined with a 0.5 s xfade), and
  frozen footage from freezedetect (joined with a hard cut: the frames on both sides are the
  same picture). `keep()` spans and `SETTLE_S` around each interactive action are exempt from
  the freeze cut. Kept pieces shorter than `MIN_PIECE_S` are dropped.
- **Fit:** a beat's target is the larger of its narration and `hold_min_s` (silent beats
  keep their natural length, at least `hold_min_s`). The first beat of a scene also holds
  the 0.8 s fade in and the 0.6 s lead before narration; the last beat holds the 0.8 s fade
  out. Footage that is longer is sped up, to at most 2x (8x for `timelapse`), with a warning
  past that; shorter footage is padded by holding the last frame. edits.json holds insert a
  still and are not sped up.
- **Joins:** 0.25 s crossfades between beats, 0.5 s xfades where a hidden span or a cut was
  removed. A crossfade shortens the output, so the fit accounts for it.

Everything is planned in whole frames at 30 fps, so timings are exact.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Literal

FPS = 30
SETTLE_S = 1.2  # around each interactive action: exempt from the freeze cut
XFADE_CUT_S = 0.5  # join where a hidden span / edits cut was removed
BEAT_FADE_S = 0.25  # crossfade between beats
SLIDE_XFADE_S = 0.5  # crossfade between slides of one slide scene
FADE_IN_S = 0.8
LEAD_S = 0.6  # after the fade in, before the first narration starts
FADE_OUT_S = 0.8
MAX_SPEED = 2.0
MAX_SPEED_TIMELAPSE = 8.0
MIN_PIECE_S = 0.2  # shorter kept pieces of footage are dropped
SLIDE_MIN_S = 3.0  # a silent slide with no hold_min_s
CLOSING_S = 6.0  # the closing card, fades included
#: freezedetect settings (on a 480 px proxy)
FREEZE_NOISE = 0.003
FREEZE_MIN_S = 1.0

#: actions whose surroundings are exempt from the freeze cut (the UI settles after them)
SETTLE_ACTIONS = frozenset({"click", "hover", "move", "type", "key", "scroll", "drag", "new_page", "expect"})

Span = tuple[float, float]
PieceKind = Literal["footage", "hold", "slide"]
JoinKind = Literal["first", "hard", "xfade"]


def frames(seconds: float) -> int:
    return int(round(seconds * FPS))


# --- span arithmetic -------------------------------------------------------------------

def merge_spans(spans: Iterable[Span]) -> list[Span]:
    """Sorted, merged, non-empty spans."""
    out: list[list[float]] = []
    for s, e in sorted((float(a), float(b)) for a, b in spans if b > a):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]


def subtract_spans(spans: Iterable[Span], minus: Iterable[Span]) -> list[Span]:
    """`spans` with every part covered by `minus` removed."""
    minus = merge_spans(minus)
    out: list[Span] = []
    for s, e in merge_spans(spans):
        cur = s
        for ms, me in minus:
            if me <= cur or ms >= e:
                continue
            if ms > cur:
                out.append((cur, ms))
            cur = max(cur, me)
            if cur >= e:
                break
        if cur < e:
            out.append((cur, e))
    return out


def clip_spans(spans: Iterable[Span], lo: float, hi: float) -> list[Span]:
    return [(max(s, lo), min(e, hi)) for s, e in merge_spans(spans) if min(e, hi) > max(s, lo)]


# --- inputs ----------------------------------------------------------------------------

@dataclass(frozen=True)
class BeatWindow:
    beat: str
    start: float
    end: float


@dataclass(frozen=True)
class BeatSpec:
    """What the fit needs to know about a beat (from the manifest and its narration)."""

    id: str
    narration_s: float = 0.0  # 0 for silent beats
    hold_min_s: float = 0.0
    timelapse: bool = False

    @property
    def silent(self) -> bool:
        return self.narration_s <= 0


def beat_windows(events: list[dict[str, Any]], duration_s: float) -> list[BeatWindow]:
    """One window per `beat` event, in order; each ends where the next starts."""
    beats = sorted((e for e in events if e.get("action") == "beat"), key=lambda e: (e["t_start"], e["seq"]))
    out = []
    for i, e in enumerate(beats):
        start = float(e["t_start"])
        end = float(beats[i + 1]["t_start"]) if i + 1 < len(beats) else float(duration_s)
        out.append(BeatWindow(e["beat"], start, max(start, min(end, duration_s))))
    return out


@dataclass
class Removals:
    soft: list[Span]  # hidden spans + edits cuts: joined with an xfade
    hard: list[Span]  # frozen footage: joined with a hard cut
    warnings: list[str] = field(default_factory=list)


def removals(
    events: list[dict[str, Any]],
    windows: list[BeatWindow],
    duration_s: float,
    *,
    edits: dict[str, Any] | None = None,
    freezes: Iterable[Span] = (),
    scene: str = "",
) -> Removals:
    """Work out which source spans to drop, and how each removal is joined."""
    warnings: list[str] = []
    hidden = [(float(e["t_start"]), float(e["t_end"])) for e in events if e.get("action") == "hidden"]
    starts = {w.beat: w.start for w in windows}
    cuts: list[Span] = []
    for c in (edits or {}).get("cuts", []) or []:
        b = c.get("beat")
        if b not in starts:
            warnings.append(f"{scene}: edits.json cut for unknown beat {b!r} ignored")
            continue
        s, e = starts[b] + float(c["start"]), starts[b] + float(c["end"])
        if e <= s:
            warnings.append(f"{scene}/{b}: edits.json cut with end <= start ignored")
            continue
        cuts.append((s, e))
    soft = clip_spans(hidden + cuts, 0.0, duration_s)

    keep = [(float(e["t_start"]), float(e["t_end"])) for e in events if e.get("action") == "keep"]
    settle = [
        (float(e["t_start"]) - SETTLE_S, float(e["t_end"]) + SETTLE_S)
        for e in events
        if e.get("action") in SETTLE_ACTIONS
    ]
    hard = subtract_spans(clip_spans(freezes, 0.0, duration_s), keep + settle + soft)
    return Removals(soft=soft, hard=hard, warnings=warnings)


# --- the plan --------------------------------------------------------------------------

@dataclass
class Piece:
    """One input of a scene's ffmpeg graph: footage at a speed, a still, or a slide clip."""

    kind: PieceKind
    beat: str | None
    src_start: float  # footage: source span; hold: the still's time (src_end == src_start)
    src_end: float
    speed: float  # footage: playback speed; hold: 0; slide: 1
    frames: int  # output frames of this piece, overlaps included
    join: JoinKind = "first"  # how it joins the previous piece
    overlap: int = 0  # frames shared with the previous piece (xfade)
    out_frame: int = 0  # where it starts in the scene, in frames
    beat_src_start: float | None = None
    slide: dict[str, Any] | None = None  # slide pieces: {"template", "vars"}
    pad: bool = False  # a hold that pads the beat with its last frame


@dataclass
class ScenePlan:
    scene: str
    kind: Literal["app", "slide", "closing"]
    title: str
    take: str | None
    pieces: list[Piece]
    narration: list[dict[str, Any]]  # {"beat", "out_start" (scene-relative s), "cache_key", "duration_s"}
    warnings: list[str] = field(default_factory=list)

    @property
    def frames(self) -> int:
        if not self.pieces:
            return 0
        last = self.pieces[-1]
        return last.out_frame + last.frames

    @property
    def duration_s(self) -> float:
        return self.frames / FPS

    def to_json(self) -> dict[str, Any]:
        d = asdict(self)
        d["frames"] = self.frames
        return d


@dataclass
class _Raw:
    """A piece before fitting: source span and join."""

    kind: PieceKind
    src_start: float
    src_end: float
    join: JoinKind
    hold_s: float = 0.0


def _beat_pieces(w: BeatWindow, rem: Removals, holds: list[tuple[float, float]]) -> list[_Raw]:
    """The kept footage of one beat window, with edits.json holds inserted. Each piece's
    `join` says how it meets the previous piece of the same beat: "xfade" across a hidden
    span or cut, "hard" across a freeze cut (the first piece's join is decided by `_fit`)."""
    soft = clip_spans(rem.soft, w.start, w.end)
    gone = merge_spans(soft + clip_spans(rem.hard, w.start, w.end))
    kept = subtract_spans([(w.start, w.end)], gone)
    raws: list[_Raw] = []
    prev_end = w.start
    for s, e in kept:
        if e - s < MIN_PIECE_S:
            continue
        # a soft removal anywhere in the gap since the previous piece means an xfade
        join: JoinKind = "xfade" if raws and any(cs < s and ce > prev_end for cs, ce in soft) else "hard"
        raws.append(_Raw("footage", s, e, join))
        prev_end = e
    # holds: split the piece containing `at`
    for at, dur in sorted(holds):
        if dur <= 0:
            continue
        for i, r in enumerate(raws):
            if r.kind == "footage" and r.src_start <= at <= r.src_end:
                break
        else:
            i = None
        if i is None:
            # not in kept footage: hold the nearest kept point
            if not raws:
                at = min(max(at, w.start), max(w.start, w.end - 1 / FPS))
                raws.append(_Raw("hold", at, at, "hard", dur))
                continue
            near = min(raws, key=lambda r: min(abs(r.src_start - at), abs(r.src_end - at)))
            i = raws.index(near)
            at = near.src_start if abs(near.src_start - at) < abs(near.src_end - at) else near.src_end
        r = raws[i]
        hold = _Raw("hold", min(at, r.src_end - 1 / FPS) if r.kind == "footage" else at, 0, "hard", dur)
        hold.src_end = hold.src_start
        if r.kind != "footage" or at - r.src_start < 1 / FPS:
            hold.join, r.join = r.join, "hard"
            raws.insert(i, hold)
        elif r.src_end - at < 1 / FPS:
            raws.insert(i + 1, hold)
        else:
            tail = _Raw("footage", at, r.src_end, "hard")
            r.src_end = at
            raws[i + 1:i + 1] = [hold, tail]
    return raws


def plan_app_scene(
    scene: str,
    title: str,
    take: str | None,
    events: list[dict[str, Any]],
    duration_s: float,
    beats: list[BeatSpec],
    *,
    edits: dict[str, Any] | None = None,
    freezes: Iterable[Span] = (),
    narration_keys: dict[str, str | None] | None = None,
) -> ScenePlan:
    """Plan an app scene from its take. `beats` are in manifest order."""
    windows = beat_windows(events, duration_s)
    by_id = {w.beat: w for w in windows}
    rem = removals(events, windows, duration_s, edits=edits, freezes=freezes, scene=scene)
    warnings = list(rem.warnings)
    holds_by_beat: dict[str, list[tuple[float, float]]] = {}
    for h in (edits or {}).get("holds", []) or []:
        b = h.get("beat")
        if b not in by_id:
            warnings.append(f"{scene}: edits.json hold for unknown beat {b!r} ignored")
            continue
        holds_by_beat.setdefault(b, []).append((by_id[b].start + float(h["at"]), float(h["duration_s"])))

    groups: list[tuple[BeatSpec, BeatWindow, list[_Raw]]] = []
    for spec in beats:
        w = by_id.get(spec.id)
        if w is None:
            warnings.append(f"{scene}/{spec.id}: beat not in the take; held on the previous frame")
            at = groups[-1][1].end if groups else 0.0
            w = BeatWindow(spec.id, at, at)
        raws = _beat_pieces(w, rem, holds_by_beat.get(spec.id, []))
        groups.append((spec, w, raws))
    return _fit(scene, "app", title, take, groups, warnings, narration_keys or {})


def plan_slide_scene(
    scene: str,
    title: str,
    slides: list[tuple[BeatSpec, dict[str, Any]]],
    *,
    kind: Literal["slide", "closing"] = "slide",
    narration_keys: dict[str, str | None] | None = None,
) -> ScenePlan:
    """Plan a slide scene: one slide clip per beat, crossfaded. `slides` pairs each beat with
    `{"template": ..., "vars": ...}`."""
    groups = []
    for spec, slide in slides:
        if spec.silent and spec.hold_min_s <= 0:
            spec = BeatSpec(spec.id, 0.0, SLIDE_MIN_S, spec.timelapse)
        groups.append((spec, BeatWindow(spec.id, 0.0, 0.0), [_Raw("slide", 0.0, 0.0, "xfade")]))
    plan = _fit(scene, kind, title, None, groups, [], narration_keys or {})
    for p, (_, slide) in zip([p for p in plan.pieces if p.kind == "slide"], slides):
        p.slide = slide
    return plan


def plan_closing(closing_slide: dict[str, Any]) -> ScenePlan:
    return plan_slide_scene(
        "closing", "Closing",
        [(BeatSpec("closing", 0.0, CLOSING_S - FADE_IN_S - LEAD_S - FADE_OUT_S), closing_slide)],
        kind="closing",
    )


def _fit(scene, kind, title, take, groups, warnings, narration_keys) -> ScenePlan:
    """Speed, pad and place the pieces of every beat; joins between beats are crossfades."""
    # Drop beats with nothing to show and nothing to say.
    groups = [g for g in groups if g[2] or not g[0].silent or g[0].hold_min_s > 0]
    pieces: list[Piece] = []
    narration: list[dict[str, Any]] = []
    pos = 0  # frame where the next piece starts (before its overlap)
    n = len(groups)
    for gi, (spec, w, raws) in enumerate(groups):
        xfade_beat = SLIDE_XFADE_S if kind != "app" else BEAT_FADE_S
        if not raws:
            # nothing kept: a still of the window's start
            at = max(0.0, w.start)
            raws = [_Raw("hold", at, at, "hard", 0.0)]
        # joins and overlaps (frames)
        joins: list[tuple[JoinKind, int]] = []
        for i, r in enumerate(raws):
            if gi == 0 and i == 0:
                joins.append(("first", 0))
            elif i == 0:
                joins.append(("xfade", frames(xfade_beat)))
            elif r.join == "xfade":
                joins.append(("xfade", frames(XFADE_CUT_S)))
            else:
                joins.append(("hard", 0))
        next_overlap = frames(xfade_beat) if gi + 1 < n else 0

        lead = (FADE_IN_S + LEAD_S) if gi == 0 else 0.0
        tail = FADE_OUT_S if gi == n - 1 else 0.0
        hold_f = sum(frames(r.hold_s) for r in raws if r.kind == "hold")
        # this beat pays for its internal xfades and for the crossfade into the next beat
        overlap_f = sum(o for i, (_, o) in enumerate(joins) if i > 0) + next_overlap
        foot_s = sum(r.src_end - r.src_start for r in raws if r.kind == "footage")
        natural_f = frames(foot_s) + hold_f - overlap_f
        if kind != "app":
            need_s = max(spec.narration_s, spec.hold_min_s)
        elif spec.silent:
            need_s = max(spec.hold_min_s, natural_f / FPS - lead - tail)
        else:
            need_s = max(spec.narration_s, spec.hold_min_s)
        target_f = frames(need_s + lead + tail)

        speed = 1.0
        if foot_s > 0 and natural_f > target_f:
            avail_f = target_f - hold_f + overlap_f
            limit = MAX_SPEED_TIMELAPSE if spec.timelapse else MAX_SPEED
            needed = foot_s * FPS / avail_f if avail_f > 0 else math.inf
            if needed > limit + 1e-9:
                warnings.append(
                    f"{scene}/{spec.id}: footage needs {needed:.1f}x, clamped to {limit:g}x"
                    + ("" if spec.timelapse else " (set timelapse: true or cut footage)")
                )
                speed = limit
            else:
                speed = needed

        # frames per piece
        sizes: list[int] = []
        for r in raws:
            if r.kind == "footage":
                sizes.append(max(1, frames((r.src_end - r.src_start) / speed)))
            elif r.kind == "hold":
                sizes.append(max(1, frames(r.hold_s)))
            else:  # slide: sized below
                sizes.append(0)
        if kind != "app":
            sizes = [max(1, target_f + overlap_f)]
        # a crossfade can't be longer than the pieces it joins
        for i, (j, o) in enumerate(joins):
            if j == "xfade":
                prev_len = sizes[i - 1] if i > 0 else (pieces[-1].frames if pieces else 0)
                cap = min(prev_len, sizes[i]) - 1
                if o > cap:
                    joins[i] = ("xfade", cap) if cap >= 2 else ("hard", 0)
        produced = sum(sizes) - sum(o for i, (_, o) in enumerate(joins) if i > 0) - next_overlap
        beat_pieces: list[Piece] = []
        for i, r in enumerate(raws):
            j, o = joins[i]
            beat_pieces.append(Piece(
                kind=r.kind, beat=spec.id,
                src_start=round(r.src_start, 4), src_end=round(r.src_end, 4),
                speed=round(speed, 4) if r.kind == "footage" else (0.0 if r.kind == "hold" else 1.0),
                frames=sizes[i], join=j, overlap=o, beat_src_start=round(w.start, 4) if kind == "app" else None,
            ))
        if produced < target_f:
            pad = target_f - produced
            last = beat_pieces[-1]
            if last.kind == "slide":
                last.frames += pad
            else:
                at = last.src_end - 1 / FPS if last.kind == "footage" else last.src_start
                at = max(at, last.src_start)
                beat_pieces.append(Piece(
                    kind="hold", beat=spec.id, src_start=round(at, 4), src_end=round(at, 4), speed=0.0,
                    frames=pad, join="hard", beat_src_start=last.beat_src_start, pad=True,
                ))
        beat_start = None
        for p in beat_pieces:
            pos -= p.overlap
            p.out_frame = pos
            if beat_start is None:
                beat_start = pos
            pos += p.frames
            pieces.append(p)
        if not spec.silent:
            narration.append({
                "beat": spec.id,
                "out_start": round((beat_start + frames(lead)) / FPS, 4),
                "cache_key": narration_keys.get(spec.id),
                "duration_s": spec.narration_s,
            })
    return ScenePlan(scene=scene, kind=kind, title=title, take=take, pieces=pieces, narration=narration, warnings=warnings)


# --- timeline.json ---------------------------------------------------------------------

def scene_segments(plan: ScenePlan, offset_s: float) -> list[dict[str, Any]]:
    """Segments covering the scene without gaps: each piece's own part, then the crossfade
    into the next piece as a `fade` segment."""
    segs: list[dict[str, Any]] = []
    ps = plan.pieces
    for i, p in enumerate(ps):
        own_start = p.out_frame + p.overlap
        nxt = ps[i + 1] if i + 1 < len(ps) else None
        own_end = (nxt.out_frame if nxt else p.out_frame + p.frames)
        skip_in = p.overlap / FPS  # seconds of this piece's output inside the previous fade
        if own_end > own_start:
            seg = {
                "out_start": round(offset_s + own_start / FPS, 4),
                "out_end": round(offset_s + own_end / FPS, 4),
                "scene": plan.scene, "beat": p.beat, "kind": p.kind,
                "take": plan.take if p.kind != "slide" else None,
                "src_start": None, "src_end": None, "speed": p.speed,
            }
            if p.kind == "footage":
                s0 = p.src_start + skip_in * p.speed
                seg["src_start"] = round(s0, 4)
                seg["src_end"] = round(min(p.src_end, s0 + (own_end - own_start) / FPS * p.speed), 4)
            elif p.kind == "hold":
                seg["src_start"] = seg["src_end"] = p.src_start
            else:
                seg["src_start"] = round(skip_in, 4)
                seg["src_end"] = round(skip_in + (own_end - own_start) / FPS, 4)
            if p.beat_src_start is not None:
                seg["beat_src_start"] = p.beat_src_start
            segs.append(seg)
        if nxt and nxt.overlap > 0:
            segs.append({
                "out_start": round(offset_s + nxt.out_frame / FPS, 4),
                "out_end": round(offset_s + (nxt.out_frame + nxt.overlap) / FPS, 4),
                "scene": plan.scene, "beat": nxt.beat, "kind": "fade", "take": None,
                "src_start": None, "src_end": None, "speed": None,
            })
    return segs


def scene_timeline(plan: ScenePlan, offset_s: float) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """The scene's `scenes` entry, its `segments` and its `narration` entries, for the scene
    played from `offset_s` (a whole frame) of the output."""
    t_f = frames(offset_s)
    off = t_f / FPS
    scene = {
        "scene": plan.scene, "kind": plan.kind, "title": plan.title, "take": plan.take,
        "out_start": round(off, 4), "out_end": round((t_f + plan.frames) / FPS, 4),
    }
    narration = [{**n, "scene": plan.scene, "out_start": round(off + n["out_start"], 4)} for n in plan.narration]
    return scene, scene_segments(plan, off), narration


def build_timeline(video_id: str, output: str, plans: list[ScenePlan]) -> dict[str, Any]:
    """timeline.json (FORMATS.md section 7) for scenes played back to back."""
    scenes, segments, narration, warnings = [], [], [], []
    t_f = 0
    for plan in plans:
        sc, segs, narr = scene_timeline(plan, t_f / FPS)
        scenes.append(sc)
        segments += segs
        narration += narr
        warnings += plan.warnings
        t_f += plan.frames
    return {
        "format": 1, "video": video_id, "output": output, "duration_s": round(t_f / FPS, 4), "fps": FPS,
        "scenes": scenes, "segments": segments, "narration": narration, "warnings": warnings,
    }


def write_timeline(path: Path, timeline: dict[str, Any]) -> None:
    path.write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
