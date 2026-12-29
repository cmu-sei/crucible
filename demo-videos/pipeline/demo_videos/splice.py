"""`demo-videos splice`: swap scenes into a built video without its takes.

`recut` and `assemble` rebuild a video from a take of every app scene. A published video's
takes stay on the machine that rendered it, so nobody else can rebuild it that way. `splice`
re-assembles only the scenes it is given (`--scene`), through the assembler (app scenes from
their latest local take, slide scenes rendered locally, narration from the cache), and takes
every other scene straight out of a base build: its MP4 and its `timeline.json`.

- **The plan** (`plan_splice`): the manifest's scenes must be the base timeline's, in the same
  order, except that `--scene` scenes may be new, and a base scene that video.yaml no longer
  has is cut (`dropped_scenes`). A reused scene must keep its kind.
- **Narration** (`check_narration`): footage timing is fitted to the narration, so a reused
  scene's narration must be what the base build spoke. Timeline narration entries carry the
  narration cache key (FORMATS.md section 6), so each beat's current key (or, for keys from
  before 2026-12-03, a legacy key) must equal the base's. Entries that carry `text` are
  compared on that; entries with neither give a warning.
- **Reused scenes** (`reuse_scene`): every scene of the base starts on a keyframe, because
  the assembler encodes each scene on its own and joins them with stream copy. A scene whose
  first frame (and the frame after its last) is a keyframe is stream-copied, and the copy is
  checked packet by packet (MD5 of each packet) against the base; otherwise, or when the
  check fails, that one scene is re-encoded with the assembler's x264 settings. Its audio is
  the base's AAC decoded to 48 kHz stereo PCM and cut at the scene's exact samples
  (1600 per frame).
- **Output** (`splice_video`): the scenes are joined like `assemble_video` joins them
  (`assemble.mux_scenes`), with the same files next to the MP4: captions (reused scenes keep
  the base's cues, shifted; fresh scenes get cues from their narration), transcript,
  chapters, `timeline.json` (reused scenes' entries from the base, shifted; fresh scenes'
  from their plans) and `poster.jpg`. Afterwards every stream-copied scene is checked again,
  packet by packet, in the output.

The base is a directory (`--base`) with the MP4 (`timeline.json` `output`) and its
`timeline.json`, or by default the published video: the MP4 from the latest docs release of
`cmu-sei/crucible` (`$DEMO_VIDEOS_RELEASE_URL` or `--release-url` for a fork), downloaded once into
`<cache>/published/<video>/`, and the timeline from `docs/assets/videos/<video>/timeline.json`
of the docs repo. When that timeline has `mp4` (written by `demo-videos stage`), the download
must have its SHA-256; otherwise its frame count must match the timeline's duration.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import shutil
import subprocess
import tempfile
import urllib.request
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __version__, assemble, captions, paths, poster
from . import timeline as tl
from .assemble import AUDIO_RATE, SAMPLES_PER_FRAME, VIDEO_ENCODE, run_ffmpeg
from .manifest import Video
from .narrate import Narration
from .recorder import Take
from .text import normalize

log = logging.getLogger("demo_videos.splice")

#: bump when a reused scene's extraction changes in a way its cache key doesn't capture
SPLICE_VERSION = "1"
DEFAULT_RELEASE_URL = "https://github.com/cmu-sei/crucible/releases/latest/download"


def public_base(source: str, name: str) -> str:
    """What the timeline says the base was: its cmu-sei/crucible release URL, else only its file
    name (never a local path, or a mirror's address from DEMO_VIDEOS_RELEASE_URL: `stage`
    commits the timeline to the public docs)."""
    return source if source.startswith("https://github.com/cmu-sei/crucible/releases/") else name
RELEASE_URL_ENV = "DEMO_VIDEOS_RELEASE_URL"
DOWNLOAD_TIMEOUT_S = 60
CLOSING = "closing"  # the deprecated closing card's scene id (FORMATS.md section 7)


class SpliceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Base:
    """The build that scenes are reused from."""

    mp4: Path
    timeline: dict[str, Any]
    source: str  # for messages and timeline.json `splice.base`
    captions: Path | None = None  # an SRT or VTT to read the cues from when the MP4 has none


@dataclass(frozen=True)
class Part:
    """One scene of the output: re-assembled (`fresh`) or cut from the base."""

    scene: str
    fresh: bool
    base: dict[str, Any] | None = None  # the base timeline's `scenes` entry (None: a new scene)

    @property
    def span(self) -> tuple[int, int]:
        """The scene's frames in the base, [start, end)."""
        assert self.base is not None
        return tl.frames(float(self.base["out_start"])), tl.frames(float(self.base["out_end"]))


@dataclass(frozen=True)
class SplicedVideo:
    mp4: Path
    vtt: Path
    srt: Path
    transcript: Path
    chapters: Path
    timeline: Path
    poster: Path | None
    duration_s: float
    reused: dict[str, str]  # scene -> "copy" (video stream-copied) or "encode" (re-encoded)
    fresh: tuple[str, ...]
    warnings: tuple[str, ...] = ()


# --- the plan --------------------------------------------------------------------------

def manifest_ids(video: Video) -> list[str]:
    """The scene ids the assembler would write, in order (the closing card last, if any)."""
    return [s.id for s in video.scenes] + ([CLOSING] if video.closing is not None else [])


def plan_splice(video: Video, timeline: dict[str, Any], fresh: list[str]) -> list[Part]:
    """The output's scenes, each fresh or reused from the base `timeline`. Raises SpliceError
    when the manifest and the base don't line up."""
    ids = manifest_ids(video)
    unknown = [s for s in fresh if s not in ids]
    if unknown:
        raise SpliceError(f"{video.id} has no scene {', '.join(map(repr, unknown))} (scenes: {', '.join(ids)})")
    if timeline.get("format") != 1 or int(timeline.get("fps") or 0) != tl.FPS:
        raise SpliceError(f"the base timeline is format {timeline.get('format')!r} at {timeline.get('fps')!r} fps; "
                          f"splice reads format 1 at {tl.FPS} fps")
    base_scenes = timeline.get("scenes") or []
    by_id = {s["scene"]: s for s in base_scenes}
    base_ids = [s["scene"] for s in base_scenes]
    if len(by_id) != len(base_ids):
        raise SpliceError("the base timeline lists a scene twice")
    new = [s for s in ids if s not in by_id]
    if missing := [s for s in new if s not in fresh]:
        raise SpliceError(
            f"scene(s) {', '.join(missing)} aren't in the base build, so there is nothing to reuse: "
            + " ".join(f"--scene {s}" for s in missing) + " renders them")
    kept = [s for s in ids if s in by_id]
    if kept != [s for s in base_ids if s in ids]:  # a scene video.yaml no longer has is cut
        raise SpliceError(f"video.yaml's scenes don't match the base build (the scenes are in another order): "
                          f"base {', '.join(base_ids)}; video.yaml {', '.join(ids)}. Splice only replaces, adds "
                          "or cuts scenes; use recut or render for a reordered video")
    t = 0
    for s in base_scenes:
        a, b = tl.frames(float(s["out_start"])), tl.frames(float(s["out_end"]))
        if a != t or b <= a:
            raise SpliceError(f"the base timeline's scenes don't cover the video back to back (at {s['scene']})")
        t = b
    if t != tl.frames(float(timeline.get("duration_s") or 0)):
        raise SpliceError("the base timeline's scenes don't add up to its duration_s")
    kinds = {s.id: s.kind for s in video.scenes}
    kinds[CLOSING] = CLOSING
    parts = []
    for sid in ids:
        entry = by_id.get(sid)
        if sid not in fresh and entry is not None and entry.get("kind") != kinds[sid]:
            raise SpliceError(f"scene {sid} is of kind {kinds[sid]} now and was {entry.get('kind')} in the base: "
                              f"add --scene {sid}")
        parts.append(Part(sid, sid in fresh, entry))
    return parts


def dropped_scenes(video: Video, timeline: dict[str, Any]) -> list[str]:
    """The base's scenes that video.yaml no longer has, which the splice cuts."""
    ids = set(manifest_ids(video))
    return [s["scene"] for s in timeline.get("scenes") or [] if s["scene"] not in ids]


def narration_keys(video: Video, root: Path, scenes: list[str] | None = None) -> dict[tuple[str, str], set[str]]:
    """(scene, beat) -> the narration cache keys the beat has now (FORMATS.md section 6: the
    current key and its legacy forms), without synthesizing anything."""
    from .narrate import beat_cache_key, legacy_cache_keys, load_preset, load_table

    voice = load_preset(root, video.voice)
    table = load_table(root)
    out: dict[tuple[str, str], set[str]] = {}
    for scene in video.scenes:
        if scenes is not None and scene.id not in scenes:
            continue
        for beat in scene.kept_beats:
            if beat.silent:
                continue
            key, sentences, version = beat_cache_key(beat, voice, table)
            out[(scene.id, beat.id)] = {key, *legacy_cache_keys(sentences, voice, version)}
    return out


def older_cut_keys(video: Video, root: Path, scenes: list[str] | None = None) -> dict[tuple[str, str], set[str]]:
    """(scene, beat) -> the keys the beat's words had under earlier cut revisions
    (`narrate.older_cut_keys`)."""
    from .narrate import load_preset, load_table
    from .narrate import older_cut_keys as beat_keys

    voice = load_preset(root, video.voice)
    table = load_table(root)
    return {(scene.id, beat.id): beat_keys(beat, voice, table)
            for scene in video.scenes if scenes is None or scene.id in scenes
            for beat in scene.kept_beats if not beat.silent}


def check_narration(video: Video, parts: list[Part], timeline: dict[str, Any],
                    keys: dict[tuple[str, str], set[str]],
                    old_keys: dict[tuple[str, str], set[str]] | None = None) -> tuple[list[str], list[str]]:
    """(errors, warnings): a reused scene whose narration isn't what the base build spoke is an
    error; one whose base entries can't be compared (no text, no cache key) is a warning, and
    so is one that speaks the same words cut by an older revision (`old_keys`): the base's
    audio and footage go together, but its audio is the old cut's."""
    errors: list[str] = []
    warnings: list[str] = []
    spoken: dict[str, dict[str, dict[str, Any]]] = {}
    for n in timeline.get("narration") or []:
        spoken.setdefault(n.get("scene"), {})[n.get("beat")] = n
    for part in parts:
        if part.fresh or part.scene == CLOSING:
            continue
        scene = video.scene(part.scene)
        beats = {b.id: b for b in scene.kept_beats if not b.silent}
        base = spoken.get(part.scene, {})
        changed = sorted(set(beats) ^ set(base))
        unknown = []
        old_cut = []
        for bid in sorted(set(beats) & set(base)):
            entry = base[bid]
            if entry.get("text") is not None:
                if normalize(str(entry["text"])) != normalize(beats[bid].text):
                    changed.append(bid)
            elif entry.get("cache_key"):
                now = keys.get((part.scene, bid))
                if now is None:
                    unknown.append(bid)
                elif entry["cache_key"] in (old_keys or {}).get((part.scene, bid), ()):
                    old_cut.append(bid)
                elif entry["cache_key"] not in now:
                    changed.append(bid)
            else:
                unknown.append(bid)
        if changed:
            errors.append(
                f"scene {part.scene}: the narration of {', '.join(changed)} isn't what the base build spoke, "
                f"and its footage timing is fitted to the narration, so it can't be reused: add --scene {part.scene} "
                f"(from a take), or keep its picture: demo-videos revoice --video {video.id} --scene {part.scene}")
        if old_cut:
            warnings.append(f"scene {part.scene}: reused with {', '.join(old_cut)} as an older narration cut "
                            f"spoke them (the same words); to re-synthesize them, add --scene {part.scene} (from a "
                            f"take) or run demo-videos revoice --video {video.id} --scene {part.scene}")
        if unknown:
            warnings.append(f"scene {part.scene}: the base timeline doesn't say what {', '.join(unknown)} spoke "
                            "(no text or cache key); reused without checking its narration")
    return errors, warnings


# --- the base --------------------------------------------------------------------------

def _read_timeline(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SpliceError(f"can't read the base timeline {path}: {e}") from e
    if not isinstance(doc, dict):
        raise SpliceError(f"{path} is not a timeline.json")
    return doc


def load_base(directory: Path, video: Video) -> Base:
    """A base build in a directory: `timeline.json` and its MP4 (`output`, else
    `<output_name>.mp4`), for example a published build or `/tmp/wt-media/<video>`."""
    directory = Path(directory)
    timeline = _read_timeline(directory / "timeline.json")
    names = [n for n in (timeline.get("output"), f"{video.output_name}.mp4") if n]
    mp4 = next((directory / n for n in names if (directory / n).is_file()), None)
    if mp4 is None:
        raise SpliceError(f"no {' or '.join(names)} in {directory}")
    subs = [directory / f"{Path(mp4).stem}{ext}" for ext in (".vtt", ".srt")]
    return Base(mp4, timeline, str(directory), next((s for s in subs if s.is_file()), None))


def release_url(override: str | None = None) -> str:
    return (override or os.environ.get(RELEASE_URL_ENV) or DEFAULT_RELEASE_URL).rstrip("/")


def published_timeline(root: Path, video_id: str) -> Path:
    """`docs/assets/videos/<video>/timeline.json` of the docs repo (`demo-videos/`'s parent)."""
    return root.parent / "docs" / "assets" / "videos" / video_id / "timeline.json"


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f".{dest.name}.{os.getpid()}.part")
    req = urllib.request.Request(url, headers={"User-Agent": f"demo-videos-splice/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT_S) as r, open(part, "wb") as f:  # noqa: S310
            shutil.copyfileobj(r, f, 1 << 20)
        os.replace(part, dest)
    except OSError as e:
        raise SpliceError(f"can't download {url}: {e}") from e
    finally:
        part.unlink(missing_ok=True)


def published_base(root: Path, video: Video, *, url: str | None = None, cache: Path | None = None,
                   refresh: bool = False, download: Callable[[str, Path], None] = _download) -> Base:
    """The published video: its timeline from the docs, its MP4 from the latest docs release
    (downloaded once to `<cache>/published/<video>/`, again when it doesn't match the timeline).
    A timeline with `mp4` (FORMATS.md section 7) is matched by SHA-256, one without it by frame
    count."""
    tl_path = published_timeline(root, video.id)
    if not tl_path.is_file():
        raise SpliceError(f"no published timeline at {paths.display(tl_path, root)}; give --base DIR, a directory "
                          "with the base MP4 and its timeline.json")
    timeline = _read_timeline(tl_path)
    name = timeline.get("output") or f"{video.output_name}.mp4"
    src = f"{release_url(url)}/{name}"
    dest = (cache or paths.cache_dir()) / "published" / video.id / name
    mp4 = timeline.get("mp4")
    sha = mp4.get("sha256") if isinstance(mp4, dict) else None
    if sha:
        def matches(p: Path) -> bool:
            return p.is_file() and _file_sha(p) == sha
    else:
        want = tl.frames(float(timeline.get("duration_s") or 0))

        def matches(p: Path) -> bool:
            return video_frames(p) == want
    if refresh or not dest.is_file() or not matches(dest):
        log.info("downloading %s to %s", src, dest)
        download(src, dest)
        if sha and not matches(dest):
            got = _file_sha(dest)
            dest.unlink(missing_ok=True)
            raise SpliceError(f"{src} has sha256 {got[:12]}, but {paths.display(tl_path, root)} names sha256 "
                              f"{sha[:12]}: the release has another cut than your checkout; update your checkout "
                              "(the latest docs release matches main), or give --base DIR with the build that "
                              "has this timeline")
        if not sha and not matches(dest):
            raise SpliceError(f"{src} has {video_frames(dest)} frames, but {paths.display(tl_path, root)} says "
                              f"{want}: the Release and the docs' timeline.json are out of step (the MP4 was "
                              "uploaded before its pull request merged?); give --base DIR with a matching pair")
    vtt = tl_path.parent / f"{Path(name).stem}.vtt"
    return Base(dest, timeline, src, vtt if vtt.is_file() else None)


# --- media -----------------------------------------------------------------------------

def _ffprobe(args: list[str]) -> dict[str, Any]:
    p = subprocess.run([assemble.ffprobe_bin(), "-v", "error", *args, "-of", "json"], capture_output=True, text=True)
    if p.returncode != 0:
        raise SpliceError(f"ffprobe failed: {p.stderr.strip()[-1000:]}")
    return json.loads(p.stdout or "{}")


def video_frames(mp4: Path) -> int | None:
    """The video stream's frame count from the container (no decoding)."""
    try:
        s = _ffprobe(["-select_streams", "v:0", "-show_entries", "stream=nb_frames", str(mp4)])["streams"][0]
        return int(s["nb_frames"])
    except (SpliceError, KeyError, IndexError, ValueError):
        return None


@dataclass(frozen=True)
class Packet:
    frame: int  # presentation index at 30 fps
    key: bool
    md5: str


def video_packets(mp4: Path) -> list[Packet]:
    """The video packets of `mp4` in decode order, with the MD5 of each packet's data."""
    doc = _ffprobe(["-select_streams", "v:0", "-show_packets", "-show_data_hash", "MD5",
                    "-show_entries", "packet=pts_time,flags,data_hash", str(mp4)])
    return [Packet(int(round(float(p["pts_time"]) * tl.FPS)), "K" in p.get("flags", ""), p.get("data_hash", ""))
            for p in doc.get("packets") or []]


def packets_in(packets: list[Packet], start: int, end: int) -> list[tuple[int, str]]:
    """(frame relative to `start`, MD5) of the packets presented in [start, end), in decode order."""
    return [(p.frame - start, p.md5) for p in packets if start <= p.frame < end]


def _file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _seek_arg(frame: int) -> list[str]:
    """`-ss` at a frame, rounded up to the microsecond, so a stream-copy seek lands on that
    frame's keyframe and not on the one before."""
    if frame <= 0:
        return []
    us = math.ceil(frame * 1_000_000 / tl.FPS)
    return ["-ss", f"{us // 1_000_000}.{us % 1_000_000:06d}"]


_NO_EXTRAS = ["-an", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact"]


def copy_video(mp4: Path, start: int, end: int, dest: Path) -> None:
    run_ffmpeg([*_seek_arg(start), "-i", str(mp4), "-map", "0:v:0", "-c:v", "copy",
                "-frames:v", str(end - start), *_NO_EXTRAS, str(dest)], f"copy frames {start}-{end}")


def encode_video(mp4: Path, start: int, end: int, dest: Path) -> None:
    # decode from half a frame before `start`: the first frame kept is `start` itself
    ss = ["-ss", f"{(start - 0.5) / tl.FPS:.6f}"] if start > 0 else []
    run_ffmpeg([*ss, "-i", str(mp4), "-map", "0:v:0", "-frames:v", str(end - start), *VIDEO_ENCODE,
                *_NO_EXTRAS, str(dest)], f"re-encode frames {start}-{end}")


def decode_audio(mp4: Path, dest: Path) -> None:
    run_ffmpeg(["-i", str(mp4), "-map", "0:a:0", "-c:a", "pcm_s16le", "-ar", str(AUDIO_RATE), "-ac", "2", str(dest)],
               "decode the base audio")


def cut_audio(src: Path, start: int, end: int, dest: Path) -> int:
    """Samples [start, end) of a 48 kHz stereo s16le WAV into `dest`, padded with silence
    past the end of `src`. Returns the samples padded."""
    with wave.open(str(src), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (AUDIO_RATE, 2, 2):
            raise SpliceError(f"{src}: not {AUDIO_RATE} Hz stereo 16-bit")
        have = w.getnframes()
        w.setpos(min(start, have))
        data = w.readframes(max(0, min(end, have) - start))
    pad = (end - start) - len(data) // 4
    with wave.open(str(dest), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(AUDIO_RATE)
        w.writeframes(data + bytes(4 * pad))
    return pad


@dataclass
class _Media:
    """The base MP4, probed once: its packets, and its audio decoded on first use."""

    base: Base
    work: Path
    packets: list[Packet] = field(default_factory=list)
    sha: str = ""
    _wav: Path | None = None

    @classmethod
    def probe(cls, base: Base, work: Path) -> "_Media":
        m = cls(base, work, video_packets(base.mp4), _file_sha(base.mp4))
        want = tl.frames(float(base.timeline.get("duration_s") or 0))
        if len(m.packets) != want:
            raise SpliceError(f"{base.mp4} has {len(m.packets)} video frames, its timeline {want}: "
                              "they aren't the same build")
        return m

    @property
    def keyframes(self) -> set[int]:
        return {p.frame for p in self.packets if p.key}

    def audio(self) -> Path:
        if self._wav is None:
            d = self.work / "base" / self.sha[:24]
            wav = d / "audio.wav"
            if not wav.is_file():
                d.mkdir(parents=True, exist_ok=True)
                part = d / ".audio.part.wav"
                decode_audio(self.base.mp4, part)
                os.replace(part, wav)
            self._wav = wav
        return self._wav


def reuse_scene(media: _Media, part: Part, audio: list[tuple[Path, float]] | None = None) -> tuple[Path, str]:
    """The reused scene's `video.mp4` and `audio.wav` (cached in `<work>/reused/`), and how
    its video was made: "copy" or "encode". With `audio` (its narration WAVs at their
    scene-relative starts) the audio is mixed from those, as the assembler mixed it, instead of
    decoded from the base's AAC, so splicing again loses nothing."""
    start, end = part.span
    key = hashlib.sha256(json.dumps({"v": SPLICE_VERSION, "base": media.sha, "span": [start, end],
                                     "video": VIDEO_ENCODE, "audio_rate": AUDIO_RATE,
                                     "audio": [[str(w), s] for w, s in audio] if audio is not None else "base"},
                                    ).encode()).hexdigest()
    dest = media.work / "reused" / part.scene / key[:24]
    done = dest / "reuse.json"
    if done.is_file() and (dest / "video.mp4").is_file() and (dest / "audio.wav").is_file():
        how = json.loads(done.read_text())["video"]
        log.info("scene %s: reused from the base (cached, video %s)", part.scene, how)
        return dest, how
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=dest.parent))
    try:
        total = len(media.packets)
        keys = media.keyframes
        how, why = "encode", ""
        if start not in keys:
            why = f"frame {start} (its first) isn't a keyframe"
        elif end < total and end not in keys:
            why = f"frame {end} (the next scene's first) isn't a keyframe"
        else:
            copy_video(media.base.mp4, start, end, tmp / "video.mp4")
            if packets_in(video_packets(tmp / "video.mp4"), 0, end - start) == packets_in(media.packets, start, end):
                how = "copy"
            else:
                why = "its stream copy doesn't match the base packet for packet"
        if how == "encode":
            log.warning("scene %s: %s; re-encoding it", part.scene, why)
            (tmp / "video.mp4").unlink(missing_ok=True)
            encode_video(media.base.mp4, start, end, tmp / "video.mp4")
            got = video_frames(tmp / "video.mp4")
            if got != end - start:
                raise SpliceError(f"scene {part.scene}: re-encoded {got} frames, wanted {end - start}")
        if audio is not None:
            assemble.mix_narration(audio, end - start, tmp / "audio.wav", f"scene {part.scene} audio")
        else:
            pad = cut_audio(media.audio(), start * SAMPLES_PER_FRAME, end * SAMPLES_PER_FRAME, tmp / "audio.wav")
            if pad > SAMPLES_PER_FRAME:
                log.warning("scene %s: the base audio ends %.3f s early; padded with silence", part.scene,
                            pad / AUDIO_RATE)
        (tmp / "reuse.json").write_text(json.dumps({"scene": part.scene, "frames": [start, end], "video": how,
                                                    "why": why or None, "base": media.base.source}) + "\n")
        if dest.exists():
            shutil.rmtree(dest)
        tmp.rename(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
    for old in dest.parent.iterdir():  # keep only the newest cut of each scene
        if old != dest and not old.name.startswith(".tmp-"):
            shutil.rmtree(old, ignore_errors=True)
    log.info("scene %s: reused from the base, frames %d-%d (video %s)", part.scene, start, end, how)
    return dest, how


def base_cues(base: Base, work: Path) -> list[captions.Cue]:
    """The base's caption cues: its MP4's `mov_text` track, else the SRT or VTT beside it."""
    probe = _ffprobe(["-select_streams", "s", "-show_entries", "stream=index", str(base.mp4)])
    if probe.get("streams"):
        with tempfile.TemporaryDirectory(dir=work) as t:
            srt = Path(t) / "base.srt"
            run_ffmpeg(["-i", str(base.mp4), "-map", "0:s:0", "-c:s", "srt", str(srt)], "read the base captions")
            return captions.parse_cues(srt.read_text(encoding="utf-8"))
    if base.captions is not None:
        return captions.parse_cues(base.captions.read_text(encoding="utf-8"))
    return []


# --- the whole video -------------------------------------------------------------------

def _shift(entry: dict[str, Any], by: float) -> dict[str, Any]:
    out = dict(entry)
    for k in ("out_start", "out_end"):
        if out.get(k) is not None:
            out[k] = round(float(out[k]) + by, 4)
    return out


def _beat_cues(old: list[captions.Cue], base_scene: dict[str, Any], entries: list[dict[str, Any]],
               beats: list[str], to: dict[str, float]) -> list[captions.Cue]:
    """The base's cues of `beats` (one scene's narration `entries`: a beat's cues are those that
    start between its `out_start` and the next narrated beat's, or the scene's end), each beat's
    moved so that it starts at `to[beat]` (output seconds)."""
    order = sorted(entries, key=lambda e: float(e["out_start"]))
    out: list[captions.Cue] = []
    for i, e in enumerate(order):
        if e["beat"] not in beats:
            continue
        a = float(e["out_start"])
        b = float(order[i + 1]["out_start"]) if i + 1 < len(order) else float(base_scene["out_end"])
        by = to[e["beat"]] - a
        out += [captions.Cue(c.start + by, c.end + by, c.lines) for c in old if a - 1e-3 <= c.start < b - 1e-3]
    return out


def splice_video(
    video: Video,
    base: Base,
    fresh: list[str],
    takes: dict[str, Take],
    narrations: dict[tuple[str, str], Narration],
    out_dir: Path,
    *,
    keys: dict[tuple[str, str], set[str]],
    work_dir: Path | None = None,
    parallel: int = 2,
    old_keys: dict[tuple[str, str], set[str]] | None = None,
    video_takes: Path | None = None,
    revoiced: dict[str, Any] | None = None,
    cache: Path | None = None,
) -> SplicedVideo:
    """Re-assemble the `fresh` scenes of `video`, reuse every other scene from `base`, and
    write the outputs `assemble_video` writes (plus `poster.jpg`) into `out_dir`.

    `takes`: scene id -> take, for the fresh app scenes. `narrations`: (scene, beat) ->
    Narration for the fresh scenes' beats. `keys`: (scene, beat) -> the narration cache keys
    of the reused scenes' beats now (`narration_keys`), and `old_keys` their keys under
    earlier cut revisions (`older_cut_keys`), for `check_narration`.
    `video_takes`: this video's takes (<takes>/<video>), where a reused scene that the base
    has no release marker for finds the take it names (`markers.splice_cut_from`).
    `revoiced`: scene id -> `revoice.ScenePlan`, for reused scenes given new narration (their
    beats' Narration in `narrations`). `cache`: the narration cache, where reused scenes' audio
    is mixed from when every narrated beat is there.
    """
    from . import revoice

    revoiced = revoiced or {}
    parts = plan_splice(video, base.timeline, fresh)
    errors, warnings = check_narration(video, [p for p in parts if p.scene not in revoiced], base.timeline,
                                       keys, old_keys)
    if errors:
        raise SpliceError("\n".join(errors))
    for w in warnings:
        log.warning("%s", w)
    ws = assemble.workspace(video, out_dir, work_dir)

    jobs = {}
    for p in parts:
        if p.fresh:
            job = (assemble.closing_job(video) if p.scene == CLOSING
                   else assemble.plan_scene(video, video.scene(p.scene), takes.get(p.scene), narrations, ws))
            jobs[p.scene] = job
            for w in job.plan.warnings:
                log.warning("%s", w)
    rendered = dict(zip(jobs, assemble.render_scenes(list(jobs.values()), ws, parallel)))

    reused = [p for p in parts if not p.fresh]
    media = _Media.probe(base, ws.work) if reused else None
    segs_by: dict[str, list[dict[str, Any]]] = {}
    for s in base.timeline.get("segments") or []:
        segs_by.setdefault(s.get("scene"), []).append(s)
    narr_by: dict[str, list[dict[str, Any]]] = {}
    for n in base.timeline.get("narration") or []:
        narr_by.setdefault(n.get("scene"), []).append(n)
    how: dict[str, str] = {}
    voiced: dict[str, revoice.RevoicedAudio] = {}
    for p in reused:
        if p.scene in revoiced:
            plan = revoiced[p.scene]
            dest = ws.work / "revoiced" / p.scene
            try:
                ra = voiced[p.scene] = revoice.revoiced_audio(plan, narr_by.get(p.scene, []), narrations, cache,
                                                              media.audio,
                                                              ws.work / "revoiced" / f".{p.scene}.base-audio")
            except revoice.RevoiceError as e:
                raise SpliceError(f"scene {e}") from e
            if ra.from_base:
                log.info("scene %s: the audio and captions of %s are the base's (the narration cache has no "
                         "matching WAV)", p.scene, ", ".join(ra.from_base))
            revoice.render_scene(base.mp4, p.span[0], plan, ra.audio, dest)
            rendered[p.scene], how[p.scene] = dest, "revoice"
            continue
        audio = revoice.scene_audio(narr_by.get(p.scene, []), float(p.base["out_start"]), narrations, cache, p.scene)
        rendered[p.scene], how[p.scene] = reuse_scene(media, p, audio)

    # timeline.json: fresh scenes from their plans, reused ones from the base, shifted
    titles = {s.id: s.title for s in video.scenes}
    base_warnings = list(base.timeline.get("warnings") or [])
    scenes, segments, narration = [], [], []
    shifts: dict[str, float] = {}
    t_f = 0
    for p in parts:
        if p.fresh:
            sc, sg, nr = tl.scene_timeline(jobs[p.scene].plan, t_f / tl.FPS)
            warnings += jobs[p.scene].plan.warnings
            n = jobs[p.scene].plan.frames
        elif p.scene in revoiced:
            plan = revoiced[p.scene]
            at = t_f / tl.FPS
            sc = {**p.base, "out_start": round(at, 4), "out_end": round((t_f + plan.frames) / tl.FPS, 4)}
            if p.scene in titles:
                sc["title"] = titles[p.scene]
            sg = [_shift(s, at) for s in plan.segments]
            nr = [_shift(x, at) for x in plan.narration]
            warnings += [w for w in base_warnings if w.startswith((f"{p.scene}/", f"{p.scene}:"))]
            n = plan.frames
        else:
            start, end = p.span
            by = shifts[p.scene] = (t_f - start) / tl.FPS
            sc = {**p.base, "out_start": round(t_f / tl.FPS, 4), "out_end": round((t_f + end - start) / tl.FPS, 4)}
            if p.scene in titles:
                sc["title"] = titles[p.scene]  # chapters follow video.yaml, like the transcript
            sg = [_shift(s, by) for s in segs_by.get(p.scene, [])]
            nr = [_shift(x, by) for x in narr_by.get(p.scene, [])]
            warnings += [w for w in base_warnings if w.startswith((f"{p.scene}/", f"{p.scene}:"))]
            n = end - start
        scenes.append(sc)
        segments += sg
        narration += nr
        t_f += n
    stem = video.output_name
    timeline = {
        "format": 1, "video": video.id, "output": f"{stem}.mp4", "duration_s": round(t_f / tl.FPS, 4), "fps": tl.FPS,
        "scenes": scenes, "segments": segments, "narration": narration, "warnings": warnings,
        "splice": {"base": public_base(base.source, base.mp4.name),
                   "base_sha256": media.sha if media else None,
                   "fresh": [p.scene for p in parts if p.fresh], "reused": how,
                   "dropped": dropped_scenes(video, base.timeline),
                   **({"revoice": {sid: [b.beat for b in pl.beats] for sid, pl in revoiced.items()}}
                      if revoiced else {})},
    }
    from . import markers

    markers.annotate(timeline, markers.splice_cut_from(scenes, {sid: t.path for sid, t in takes.items()},
                                                     video_takes))

    # captions: reused scenes keep the base's cues (by where each starts), shifted; so do the
    # beats of revoiced scenes whose audio was cut from the base, each moved to its new start
    cues: list[captions.Cue] = []
    if reused:
        old = base_cues(base, ws.work)
        if not old and any(narr_by.get(p.scene) for p in reused):
            raise SpliceError(f"the base {base.mp4.name} has narration but no caption track, and there is no "
                              "SRT or VTT beside it")
        out_scene = {sc["scene"]: sc for sc in scenes}
        for i, p in enumerate(parts):
            if p.scene in voiced:
                at = float(out_scene[p.scene]["out_start"])
                now = {x["beat"]: x for x in revoiced[p.scene].narration}
                cues += _beat_cues(old, p.base, narr_by.get(p.scene, []), voiced[p.scene].from_base,
                                   {b: at + float(now[b]["out_start"]) for b in voiced[p.scene].from_base})
            if p.fresh or p.scene in revoiced:
                continue
            a, b = (float(p.base["out_start"]), float(p.base["out_end"]))
            mine = [c for c in old if a <= c.start < b]
            nxt = parts[i + 1] if i + 1 < len(parts) else None
            if nxt is not None and (nxt.fresh or nxt.scene in revoiced):  # a reused next scene is the base's next one, shifted alike
                over = [c for c in mine if c.end > b]
                if over:
                    warnings.append(f"{p.scene}: {len(over)} caption cue(s) run past the scene's end into "
                                    f"{nxt.scene}, which was re-assembled; they end where its first cue starts")
            cues += [captions.Cue(c.start + shifts[p.scene], c.end + shifts[p.scene], c.lines) for c in mine]
    # fresh scenes' captions from their narration; a revoiced scene's other beats from the
    # narration their audio is (given, or from the cache)
    placements = captions.placements_from_timeline({"narration": [n for n in narration if n["scene"] in jobs]},
                                                   narrations)
    placements += [(float(n["out_start"]), voiced[n["scene"]].spoken[n["beat"]]) for n in narration
                   if n["scene"] in voiced and n["beat"] in voiced[n["scene"]].spoken]
    cues += captions.build_cues(placements)
    cues = captions.tidy_cues(cues)
    if not cues:
        warnings.append("no narration: the MP4 has no caption track")

    files = captions.write_outputs(video, timeline, narrations, out_dir, cues=cues)
    mp4 = assemble.mux_scenes([rendered[p.scene] for p in parts], out_dir / f"{stem}.mp4", files.chapters,
                              files.srt if cues else None, ws.work)
    tl_path = out_dir / "timeline.json"
    tl.write_timeline(tl_path, timeline)

    # the output must have every frame, and every stream-copied scene packet for packet
    out_packets = video_packets(mp4)
    if len(out_packets) != t_f:
        raise SpliceError(f"{mp4} has {len(out_packets)} video frames, the timeline {t_f}")
    for sc, p in zip(scenes, parts):
        if how.get(p.scene) == "copy":
            start, end = p.span
            at = tl.frames(sc["out_start"])
            if packets_in(out_packets, at, at + end - start) != packets_in(media.packets, start, end):
                raise SpliceError(f"scene {p.scene}: the output's video differs from the base's (a bug)")

    (out_dir / poster.POSTER).unlink(missing_ok=True)
    made = poster.ensure_poster(out_dir, {"mp4": mp4.name, "timeline": tl_path.name}, video.title_beat)
    log.info("spliced %s: %.2f s; %d scene(s) re-assembled, %d reused (%d stream-copied)", mp4, t_f / tl.FPS,
             len(jobs), len(reused), sum(1 for v in how.values() if v == "copy"))
    return SplicedVideo(
        mp4=mp4, vtt=files.vtt, srt=files.srt, transcript=files.transcript, chapters=files.chapters,
        timeline=tl_path, poster=out_dir / made if made else None, duration_s=round(t_f / tl.FPS, 4),
        reused=how, fresh=tuple(jobs), warnings=tuple(warnings),
    )

