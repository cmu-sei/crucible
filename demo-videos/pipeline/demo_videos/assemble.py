"""Assembly: takes, slides and narration to the final MP4, captions and timeline.

`assemble_video`:

- per beat window (between `beat` events), removes hidden spans, edits.json cuts and frozen
  footage (freezedetect n=0.003 d=1 on a 480 px proxy; `keep` spans and 1.2 s around each
  action are exempt), then fits the footage to max(narration, hold_min_s): speed up to 2x
  (8x for timelapse beats, warn past that), or pad by cloning the last frame
  (`demo_videos.timeline` does this math);
- joins with a 0.5 s xfade where a hidden span was removed and 0.25 s crossfades at beat
  edges; per scene a 0.8 s fade in, a 0.6 s lead before narration, a 0.8 s fade out;
- renders slide scenes (HTML templates in videos/_shared/) to short clips
  (`demo_videos.slides`); a video that still has the deprecated `closing` gets the old
  closing card appended (Revision 3 videos end with their own slides/outro.html scene);
- encodes each scene once, libx264 medium CRF 20 yuv420p 30 fps (2 threads, so builds are
  reproducible), with its audio as 48 kHz stereo PCM;
- concatenates the scenes (video stream copy; audio joined sample-exactly, then AAC 160k),
  with chapters (one per scene) and an SRT `mov_text` track whose `tkhd` enabled flag is
  cleared, `-movflags +faststart`;
- writes timeline.json (format in pipeline/FORMATS.md). Scenes are cached individually
  (`<work_dir>/scenes/<scene>/<key>/`) and rendered at most 2 at a time.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__, captions, paths
from . import timeline as tl
from .manifest import Scene, Video
from .narrate import Narration
from .recorder import Take

log = logging.getLogger("demo_videos.assemble")

#: bump when the scene render changes in a way the cache key doesn't capture
ASSEMBLY_VERSION = "1"
MAX_PARALLEL = 2
X264_THREADS = 2
VIDEO_ENCODE = [
    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(tl.FPS),
    "-profile:v", "high", "-threads", str(X264_THREADS),
]
AUDIO_RATE = 48000
AUDIO_ENCODE = ["-c:a", "aac", "-b:a", "160k", "-ar", str(AUDIO_RATE), "-ac", "2"]
SAMPLES_PER_FRAME = AUDIO_RATE // tl.FPS  # 1600: scene audio is exactly as long as its video


@dataclass(frozen=True)
class AssembledVideo:
    mp4: Path  # <out_dir>/<output_name>.mp4
    vtt: Path
    srt: Path
    transcript: Path  # Markdown
    chapters: Path  # FFMETADATA
    timeline: Path  # timeline.json
    duration_s: float
    warnings: tuple[str, ...] = ()


class AssemblyError(RuntimeError):
    pass


# --- ffmpeg helpers --------------------------------------------------------------------

def ffmpeg_bin() -> str:
    return os.environ.get("FFMPEG", "ffmpeg")


def ffprobe_bin() -> str:
    return os.environ.get("FFPROBE", "ffprobe")


def run_ffmpeg(args: list[str], what: str) -> str:
    cmd = [ffmpeg_bin(), "-hide_banner", "-nostdin", "-y", *args]
    log.debug("ffmpeg: %s", " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise AssemblyError(f"ffmpeg failed ({what}):\n{p.stderr.strip()[-3000:]}")
    return p.stderr


def probe_duration(path: Path) -> float:
    p = subprocess.run(
        [ffprobe_bin(), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(p.stdout)["format"]["duration"])


_FREEZE_RE = re.compile(r"lavfi\.freezedetect\.freeze_(start|end):\s*([0-9.]+)")


def parse_freezedetect(stderr: str, duration_s: float) -> list[tl.Span]:
    spans: list[tl.Span] = []
    start = None
    for kind, val in _FREEZE_RE.findall(stderr):
        if kind == "start":
            start = float(val)
        elif start is not None:
            spans.append((start, float(val)))
            start = None
    if start is not None:  # frozen until the end of the clip
        spans.append((start, duration_s))
    return spans


def detect_freezes(clip: Path, duration_s: float, cache: Path | None = None) -> list[tl.Span]:
    """Frozen spans of `clip` (freezedetect on a 480 px proxy), cached in `cache` (a JSON
    file) when given."""
    if cache and cache.is_file():
        return [tuple(s) for s in json.loads(cache.read_text())["freezes"]]
    err = run_ffmpeg([
        "-nostats", "-threads", "2", "-i", str(clip), "-an",
        "-vf", f"scale=480:-2,freezedetect=n={tl.FREEZE_NOISE}:d={tl.FREEZE_MIN_S}",
        "-f", "null", "-",
    ], f"freezedetect {clip}")
    spans = parse_freezedetect(err, duration_s)
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"clip": str(clip), "freezes": spans}))
    return spans


# --- mp4: clear the enabled flag of subtitle tracks ------------------------------------

def _boxes(buf: bytes, start: int, end: int):
    """(type, box_start, header_len, box_end) for each box in buf[start:end]."""
    i = start
    while i + 8 <= end:
        size, kind = struct.unpack(">I4s", buf[i:i + 8])
        hdr = 8
        if size == 1:
            size = struct.unpack(">Q", buf[i + 8:i + 16])[0]
            hdr = 16
        elif size == 0:
            size = end - i
        if size < hdr or i + size > end:
            break
        yield kind.decode("latin-1"), i, hdr, i + size
        i += size


def disable_subtitle_tracks(mp4: Path) -> int:
    """Clear the `tkhd` enabled flag (0x1) of every text/subtitle track, in place. ffmpeg's
    muxer enables the first track of each type, whatever its disposition, so players would
    show the captions by default. Returns the number of tracks changed."""
    with open(mp4, "r+b") as f:
        data = f.read()
        moov = next(((s, h, e) for k, s, h, e in _boxes(data, 0, len(data)) if k == "moov"), None)
        if moov is None:
            raise AssemblyError(f"{mp4}: no moov box")
        changed = 0
        for k, s, h, e in _boxes(data, moov[0] + moov[1], moov[2]):
            if k != "trak":
                continue
            tkhd = handler = None
            for k2, s2, h2, e2 in _boxes(data, s + h, e):
                if k2 == "tkhd":
                    tkhd = s2 + h2
                elif k2 == "mdia":
                    for k3, s3, h3, _ in _boxes(data, s2 + h2, e2):
                        if k3 == "hdlr":
                            handler = data[s3 + h3 + 8:s3 + h3 + 12].decode("latin-1")
            if tkhd is not None and handler in ("sbtl", "text", "subt"):
                flags = int.from_bytes(data[tkhd + 1:tkhd + 4], "big")
                if flags & 1:
                    f.seek(tkhd + 1)
                    f.write((flags & ~1).to_bytes(3, "big"))
                    changed += 1
        return changed


def track_flags(mp4: Path) -> list[tuple[str, int]]:
    """(handler type, tkhd flags) per track, for checks."""
    data = mp4.read_bytes()
    out = []
    for k, s, h, e in _boxes(data, 0, len(data)):
        if k != "moov":
            continue
        for k1, s1, h1, e1 in _boxes(data, s + h, e):
            if k1 != "trak":
                continue
            flags, handler = None, None
            for k2, s2, h2, e2 in _boxes(data, s1 + h1, e1):
                if k2 == "tkhd":
                    flags = int.from_bytes(data[s2 + h2 + 1:s2 + h2 + 4], "big")
                elif k2 == "mdia":
                    for k3, s3, h3, _ in _boxes(data, s2 + h2, e2):
                        if k3 == "hdlr":
                            handler = data[s3 + h3 + 8:s3 + h3 + 12].decode("latin-1")
            out.append((handler or "?", flags if flags is not None else -1))
    return out


def moov_before_mdat(mp4: Path) -> bool:
    with open(mp4, "rb") as f:
        head = f.read(1 << 20)
    order = [k for k, *_ in _boxes(head, 0, len(head))]
    # the top-level walk stops at the first box that doesn't fit in `head` (normally mdat)
    if "moov" in order:
        return "mdat" not in order[:order.index("moov")]
    return False


# --- per-scene rendering ---------------------------------------------------------------

def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def _file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _theme_hash(shared: Path) -> str:
    """Everything a slide can load: the slides and fonts directories."""
    h = hashlib.sha256()
    for d in ("slides", "fonts"):
        for f in sorted((shared / d).rglob("*")) if (shared / d).is_dir() else []:
            if f.is_file():
                h.update(str(f.relative_to(shared)).encode() + b"\0" + _file_sha(f).encode())
    return h.hexdigest()


@dataclass
class _Job:
    scene_id: str
    plan: tl.ScenePlan
    clip: Path | None
    clip_id: str | None
    audio: list[tuple[Path, float]]  # narration audio, scene-relative start (s)
    audio_ids: list[str]
    clip_duration: float = 0.0


def _render_slides(plan: tl.ScenePlan, shared: Path, slides_dir: Path, theme: str) -> dict[int, Path]:
    """Slide clips for every slide piece (cached in slides_dir). Returns piece index -> clip."""
    from .slides import RENDERER_VERSION, SlideRenderer, slide_html

    out: dict[int, Path] = {}
    todo = []
    for i, p in enumerate(plan.pieces):
        if p.kind != "slide":
            continue
        html = slide_html(shared, p.slide["template"], p.slide["vars"])
        key = _sha({"r": RENDERER_VERSION, "html": html, "theme": theme, "frames": p.frames, "tpl": p.slide["template"]})
        clip = slides_dir / f"{key[:24]}.mp4"
        out[i] = clip
        if not clip.is_file():
            todo.append((p, clip))
    if todo:
        with SlideRenderer(shared, ffmpeg=ffmpeg_bin()) as r:
            for p, clip in todo:
                n = r.render(p.slide["template"], p.slide["vars"], p.frames, clip)
                log.info("slide %s/%s: %s rendered (%d animated frames)", plan.scene, p.beat, p.slide["template"], n)
    return out


def _video_graph(plan: tl.ScenePlan, clip: Path | None, slide_clips: dict[int, Path],
                 clip_duration: float = 0.0) -> tuple[list[str], str]:
    inputs: list[str] = []
    graph: list[str] = []
    fps = tl.FPS
    for i, p in enumerate(plan.pieces):
        if p.kind == "footage":
            span = p.src_end - p.src_start + 3 / fps
            inputs += ["-ss", f"{p.src_start:.4f}", "-t", f"{span:.4f}", "-i", str(clip)]
            head = f"setpts=(PTS-STARTPTS)/{p.speed:.6f},fps={fps}"
        elif p.kind == "hold":
            # seek a little before the end at most, so the still is never past the last frame
            at = min(p.src_start, max(0.0, clip_duration - 3 / fps)) if clip_duration else p.src_start
            inputs += ["-ss", f"{at:.4f}", "-t", f"{3 / fps:.4f}", "-i", str(clip)]
            head = "trim=end_frame=1,setpts=PTS-STARTPTS,fps=30"
        else:
            inputs += ["-i", str(slide_clips[i])]
            head = f"setpts=PTS-STARTPTS,fps={fps}"
        graph.append(
            f"[{i}:v]{head},tpad=stop_mode=clone:stop={p.frames},trim=end_frame={p.frames},"
            f"settb=1/{fps},setpts=N,format=yuv420p,setsar=1[p{i}]"
        )
    cur, length = "p0", plan.pieces[0].frames
    for i, p in enumerate(plan.pieces[1:], 1):
        nxt = f"j{i}"
        if p.overlap > 0:
            graph.append(
                f"[{cur}][p{i}]xfade=transition=fade:duration={p.overlap / fps:.6f}:"
                f"offset={(length - p.overlap) / fps:.6f}[{nxt}]"
            )
            length += p.frames - p.overlap
        else:
            graph.append(f"[{cur}][p{i}]concat=n=2:v=1:a=0,settb=1/{fps},setpts=N[{nxt}]")
            length += p.frames
        cur = nxt
    assert length == plan.frames, (length, plan.frames)
    fin = min(tl.frames(tl.FADE_IN_S), length // 2)
    fout = min(tl.frames(tl.FADE_OUT_S), length // 2)
    graph.append(
        f"[{cur}]fade=t=in:start_frame=0:nb_frames={fin},"
        f"fade=t=out:start_frame={length - fout}:nb_frames={fout},format=yuv420p[vout]"
    )
    return inputs, ";".join(graph)



def mix_narration(audio: list[tuple[Path, float]], frames: int, dest: Path, what: str) -> None:
    """A scene's `audio.wav` (48 kHz stereo PCM, exactly `frames` long): each narration WAV at
    its scene-relative start, on silence."""
    total = frames * SAMPLES_PER_FRAME
    if audio:
        a_in, a_graph = [], []
        for k, (wav, start) in enumerate(audio):
            a_in += ["-i", str(wav)]
            delay = int(round(start * AUDIO_RATE))
            a_graph.append(
                f"[{k}:a]aresample={AUDIO_RATE},aformat=sample_fmts=s16:channel_layouts=stereo,"
                f"adelay=delays={delay}S:all=1[a{k}]"
            )
        mix = "".join(f"[a{k}]" for k in range(len(audio)))
        a_graph.append(
            f"{mix}amix=inputs={len(audio)}:normalize=0:duration=longest:dropout_transition=0,"
            f"apad=whole_len={total},atrim=end_sample={total}[aout]"
        )
    else:
        a_in = ["-f", "lavfi", "-i", f"anullsrc=r={AUDIO_RATE}:cl=stereo"]
        a_graph = [f"[0:a]atrim=end_sample={total}[aout]"]
    run_ffmpeg([
        *a_in, "-filter_complex", ";".join(a_graph), "-map", "[aout]",
        "-c:a", "pcm_s16le", "-ar", str(AUDIO_RATE), "-ac", "2", str(dest),
    ], what)


def _render_scene(job: _Job, dest: Path, shared: Path, slides_dir: Path, theme: str) -> None:
    plan = job.plan
    slide_clips = _render_slides(plan, shared, slides_dir, theme) if any(p.kind == "slide" for p in plan.pieces) else {}
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=dest.parent))
    try:
        inputs, graph = _video_graph(plan, job.clip, slide_clips, job.clip_duration)
        script = tmp / "graph.txt"
        script.write_text(graph)
        run_ffmpeg([
            *inputs, "-filter_complex_script", str(script), "-map", "[vout]",
            "-frames:v", str(plan.frames), *VIDEO_ENCODE, "-an",
            "-map_metadata", "-1", "-fflags", "+bitexact", str(tmp / "video.mp4"),
        ], f"scene {plan.scene} video")

        mix_narration(job.audio, plan.frames, tmp / "audio.wav", f"scene {plan.scene} audio")
        (tmp / "plan.json").write_text(json.dumps(plan.to_json(), indent=1))
        if dest.exists():
            shutil.rmtree(dest)
        tmp.rename(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


def _scene_key(job: _Job, theme: str) -> str:
    return _sha({
        "v": ASSEMBLY_VERSION, "pipeline": __version__, "plan": job.plan.to_json(),
        "clip": job.clip_id, "audio": job.audio_ids, "theme": theme if any(p.kind == "slide" for p in job.plan.pieces) else None,
        "video": VIDEO_ENCODE, "audio_rate": AUDIO_RATE,
    })


# --- planning --------------------------------------------------------------------------

def _beat_spec(scene: Scene, beat, narr: Narration | None) -> tl.BeatSpec:
    return tl.BeatSpec(beat.id, narr.duration_s if narr and not narr.silent else 0.0, beat.hold_min_s, beat.timelapse)


def _slide_vars(video: Video, vars: dict[str, Any]) -> dict[str, Any]:
    base = {"footer": video.footer, "video_title": video.title}
    return {**base, **(vars or {})}


def _plan_scene(video: Video, scene: Scene, take: Take | None, narrations, work: Path) -> tuple[_Job, list[str]]:
    warnings: list[str] = []
    narrs: dict[str, Narration | None] = {}
    beats = scene.kept_beats  # `cut: true` beats are neither filmed nor narrated
    for b in beats:
        n = narrations.get((scene.id, b.id))
        if n is None and not b.silent:
            warnings.append(f"{scene.id}/{b.id}: no narration given; treated as silent")
        narrs[b.id] = n
    specs = [_beat_spec(scene, b, narrs[b.id]) for b in beats]
    keys = {b.id: (narrs[b.id].cache_key if narrs[b.id] else None) for b in beats}
    clip = clip_id = None
    duration = 0.0
    if scene.kind == "app":
        if take is None:
            raise AssemblyError(f"scene {scene.id}: no take (record it first)")
        meta = take.meta()
        duration = float(meta.get("duration_s") or probe_duration(take.clip))
        if not take.clip.is_file():
            raise AssemblyError(f"scene {scene.id}: take {take.id} has no clip.mkv (a dry run?)")
        clip = take.clip
        clip_id = f"{take.id}:{take.clip.stat().st_size}"
        freezes = detect_freezes(clip, duration, work / "freeze" / f"{scene.id}-{take.id}.json")
        plan = tl.plan_app_scene(
            scene.id, scene.title, take.id, take.events(), duration, specs,
            edits=take.edits(), freezes=freezes, narration_keys=keys,
        )
    else:
        slides = [(s, {"template": b.template, "vars": _slide_vars(video, b.vars)}) for s, b in zip(specs, beats)]
        plan = tl.plan_slide_scene(scene.id, scene.title, slides, narration_keys=keys)
    plan.warnings = warnings + plan.warnings
    audio, ids = [], []
    for n in plan.narration:
        nr = narrs[n["beat"]]
        audio.append((nr.audio, n["out_start"]))
        ids.append(nr.cache_key or _file_sha(nr.audio))
    return _Job(scene.id, plan, clip, clip_id, audio, ids, duration), warnings


def _closing_job(video: Video) -> _Job:
    """The deprecated closing card (only for videos that still have `closing`)."""
    assert video.closing is not None
    links = [{"label": link.label, "url": link.url} for link in video.closing.links]
    plan = tl.plan_closing({"template": "slides/closing.html", "vars": _slide_vars(video, {"text": video.closing.text, "links": links})})
    return _Job("closing", plan, None, None, [], [])


# --- the whole video -------------------------------------------------------------------

def _concat_list(path: Path, files: list[Path]) -> Path:
    path.write_text("".join("file '" + str(f.resolve()).replace("'", "'\\''") + "'\n" for f in files))
    return path


@dataclass(frozen=True)
class Workspace:
    """Where a video's scenes are rendered: the shared slides and fonts, the per-scene render
    cache, and the theme hash slides are keyed on."""

    shared: Path
    work: Path
    theme: str


def workspace(video: Video, out_dir: Path, work_dir: Path | None = None) -> Workspace:
    root = video.path.parent.parent.parent if video.path else paths.find_root()
    shared = paths.shared_dir(root)
    if not (shared / "slides").is_dir():
        shared = paths.shared_dir(paths.find_root())
    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path(work_dir) if work_dir else out_dir / ".work"
    (work / "slides").mkdir(parents=True, exist_ok=True)
    return Workspace(shared, work, _theme_hash(shared))


def plan_scene(video: Video, scene: Scene, take: Take | None, narrations, ws: Workspace) -> _Job:
    """The render job of one manifest scene (its plan, clip and narration audio)."""
    job, _ = _plan_scene(video, scene, take, narrations, ws.work)
    return job


def closing_job(video: Video) -> _Job:
    return _closing_job(video)


def render_scenes(jobs: list[_Job], ws: Workspace, parallel: int = 2) -> list[Path]:
    """Render every job (or take it from the per-scene cache): one directory per job, with
    `video.mp4` (the scene's video, x264) and `audio.wav` (48 kHz stereo PCM, exactly as long)."""

    def run(job: _Job) -> Path:
        key = _scene_key(job, ws.theme)
        dest = ws.work / "scenes" / job.scene_id / key[:24]
        if (dest / "video.mp4").is_file() and (dest / "audio.wav").is_file():
            log.info("scene %s: cached (%s)", job.scene_id, key[:12])
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        log.info("scene %s: rendering %d pieces, %.2f s", job.scene_id, len(job.plan.pieces), job.plan.duration_s)
        _render_scene(job, dest, ws.shared, ws.work / "slides", ws.theme)
        # keep only the newest render of each scene
        for old in dest.parent.iterdir():
            if old != dest and not old.name.startswith(".tmp-"):
                shutil.rmtree(old, ignore_errors=True)
        return dest

    workers = max(1, min(MAX_PARALLEL, parallel))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run, jobs))


def mux_scenes(scene_dirs: list[Path], mp4: Path, chapters: Path, srt: Path | None, work: Path) -> Path:
    """The final MP4 from scene directories (`video.mp4` + `audio.wav` each), played back to
    back: video stream copy, audio joined sample-exactly then AAC, the chapters, and the SRT
    (when given) as a `mov_text` track whose `tkhd` enabled flag is cleared; `+faststart`."""
    with tempfile.TemporaryDirectory(dir=work) as t:
        t = Path(t)
        vlist = _concat_list(t / "video.txt", [d / "video.mp4" for d in scene_dirs])
        alist = _concat_list(t / "audio.txt", [d / "audio.wav" for d in scene_dirs])
        part = t / mp4.name
        args = [
            "-f", "concat", "-safe", "0", "-i", str(vlist),
            "-f", "concat", "-safe", "0", "-i", str(alist),
            "-f", "ffmetadata", "-i", str(chapters),
        ]
        maps = ["-map", "0:v:0", "-map", "1:a:0", "-map_chapters", "2", "-map_metadata", "2"]
        subs: list[str] = []
        if srt is not None:
            args += ["-i", str(srt)]
            maps += ["-map", "3:s:0"]
            subs = ["-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-disposition:s:0", "0"]
        run_ffmpeg([
            *args, *maps, "-c:v", "copy", *AUDIO_ENCODE, "-metadata:s:a:0", "language=eng", *subs,
            "-movflags", "+faststart", "-fflags", "+bitexact", "-threads", str(X264_THREADS), str(part),
        ], "final mux")
        if srt is not None:
            n = disable_subtitle_tracks(part)
            log.info("caption track: tkhd enabled flag cleared on %d track(s)", n)
        mp4.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(part), mp4)
    return mp4


def assemble_video(
    video: Video,
    takes: dict[str, Take],
    narrations: dict[tuple[str, str], Narration],
    out_dir: Path,
    *,
    work_dir: Path | None = None,
    parallel: int = 2,
) -> AssembledVideo:
    """Assemble `video`.

    `takes`: scene id -> the take to use, for every app scene.
    `narrations`: (scene id, beat id) -> Narration, for every beat (silent ones included).
    `out_dir`: where the outputs go (named after `video.output_name`).
    `work_dir`: the per-scene render cache (default `out_dir/.work`).
    `parallel`: scenes rendered at once (at most 2).
    """
    ws = workspace(video, out_dir, work_dir)

    warnings: list[str] = []
    jobs: list[_Job] = [plan_scene(video, scene, takes.get(scene.id), narrations, ws) for scene in video.scenes]
    if video.closing is not None:
        jobs.append(_closing_job(video))
    for j in jobs:
        warnings += j.plan.warnings
        for w in j.plan.warnings:
            log.warning("%s", w)

    rendered = render_scenes(jobs, ws, parallel)

    stem = video.output_name
    timeline = tl.build_timeline(video.id, f"{stem}.mp4", [j.plan for j in jobs])
    timeline["warnings"] = warnings
    from . import markers

    markers.annotate(timeline, {sid: markers.take_cut_from(t.path) for sid, t in takes.items() if t is not None})
    files = captions.write_outputs(video, timeline, narrations, out_dir)
    srt, vtt, md, chapters = files.srt, files.vtt, files.transcript, files.chapters
    cues = captions.build_cues(captions.placements_from_timeline(timeline, narrations))
    if not cues:
        warnings.append("no narration: the MP4 has no caption track")
    mp4 = mux_scenes(rendered, out_dir / f"{stem}.mp4", chapters, srt if cues else None, ws.work)

    tl_path = out_dir / "timeline.json"
    tl.write_timeline(tl_path, timeline)
    log.info("assembled %s: %.2f s, %d warning(s)", mp4, timeline["duration_s"], len(warnings))
    return AssembledVideo(
        mp4=mp4, vtt=vtt, srt=srt, transcript=md, chapters=chapters, timeline=tl_path,
        duration_s=timeline["duration_s"], warnings=tuple(warnings),
    )
