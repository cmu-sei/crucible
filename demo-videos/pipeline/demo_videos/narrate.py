"""Narration: one beat's text to audio plus sentence marks.

`narrate_beat` (implemented by the narration task):

1. splits the beat's written text into sentences (aware of abbreviations);
2. rewrites each sentence's spoken form with the pronunciation table (longest match first,
   misaki inline phonemes allowed). Captions keep the written text;
3. computes the cache key, `sha256(engine|voice|speed|spoken text|engine version|post
   chain|pronunciations)`, and returns the cached result when there is one;
4. otherwise synthesizes with the preset's engine (Kokoro on CPU), applying the enabled
   prosody options, runs the ffmpeg post chain per sentence, and writes `audio.wav` and
   `marks.json` (formats in pipeline/FORMATS.md) into the cache.

Silent beats (empty text) return a Narration with no audio and no marks.

`cache_dir` is the pipeline's cache root (`demo_videos.paths.cache_dir()`); entries go in
`<cache_dir>/tts/<key[0:2]>/<key>/`. `narrate_video` narrates every beat of a video and
reports cache hits, misses and the real-time factor (`demo-videos narrate`).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from pathlib import Path

from . import audio, paths, tts
from .manifest import Beat, Video
from .shared import Pronunciation, VoicePreset, load_pronunciations, load_voices
from .text import PronunciationTable, normalize, split_sentences

MARKS_FORMAT = 1


@dataclass(frozen=True)
class SentenceMark:
    index: int
    start_s: float  # from the start of audio.wav
    end_s: float  # end of the speech, before the pause that follows
    text: str  # as written (captions, transcript)
    spoken: str  # after the pronunciation table (what was synthesized)


@dataclass(frozen=True)
class Narration:
    beat_id: str
    audio: Path | None  # audio.wav (24 kHz mono, post chain applied); None for silent beats
    duration_s: float  # length of audio.wav; 0 for silent beats
    marks: list[SentenceMark] = field(default_factory=list)
    cache_key: str | None = None
    cache_hit: bool = False

    @property
    def silent(self) -> bool:
        return self.audio is None


def spoken_sentences(text: str, table: PronunciationTable) -> list[tuple[str, str]]:
    """(written, spoken) per sentence of a beat's text."""
    return [(w, table.apply(w)) for w in split_sentences(text)]


def cache_key(engine: str, voice: str, speed: float, spoken: str, engine_version: str,
              post: list[str], pronunciations_sha256: str) -> str:
    """sha256 of `engine|voice|speed|spoken text|engine version|post chain|pronunciations`."""
    fields = [engine, voice, repr(float(speed)), spoken, engine_version, ",".join(post),
              pronunciations_sha256]
    return hashlib.sha256("|".join(fields).encode("utf-8")).hexdigest()


def entry_dir(cache_dir: Path, key: str) -> Path:
    return Path(cache_dir) / "tts" / key[:2] / key


#: Digests of whole pronunciation tables that cache keys used before they took only the
#: entries that can touch a beat (`PronunciationTable.digest_for`). On a miss the narrator
#: looks for an entry under these too: the key's spoken text already fixes the audio, so an
#: old entry with the same spoken text, voice and engine is the same narration. This keeps
#: the voice cache (and the assembler's per-scene cache, which keys on these keys) across
#: that change; only beats whose spoken text changed are synthesized again.
LEGACY_TABLE_DIGESTS = (
    "64ed0c2d42241018a130d2113da72932a16e7d0c54247243af6825a88b055f18",  # main before TopoMojo's fix (2026-12-03)
)


def beat_cache_key(beat: Beat, voice: VoicePreset, table: PronunciationTable,
                   engine: "tts.Engine | None" = None) -> tuple[str, list[tuple[str, str]], str]:
    """(key, sentences, engine version) for a beat. The spoken text in the key is the
    beat's spoken sentences joined with newlines, so a different split is a new entry. The
    pronunciations field is the digest of the table entries that can touch the beat's text."""
    sentences = spoken_sentences(beat.text, table)
    version = (engine.version(voice) if engine is not None else _engine_version(voice))
    spoken = "\n".join(s for _, s in sentences)
    return (cache_key(voice.engine, voice.voice, voice.speed, spoken, version, voice.post,
                      table.digest_for(normalize(beat.text))), sentences, version)


def legacy_cache_keys(sentences: list[tuple[str, str]], voice: VoicePreset, version: str) -> list[str]:
    """The keys the same spoken sentences had under `LEGACY_TABLE_DIGESTS`."""
    spoken = "\n".join(s for _, s in sentences)
    return [cache_key(voice.engine, voice.voice, voice.speed, spoken, version, voice.post, d)
            for d in LEGACY_TABLE_DIGESTS]


def older_cut_keys(beat: Beat, voice: VoicePreset, table: PronunciationTable) -> set[str]:
    """The keys the beat's words had under the earlier `prosody.CUT_REVISION`s (and the
    legacy table digests): the same words, cut into sentences the old way."""
    if voice.engine != "kokoro":
        return set()
    from .tts import prosody
    from .tts.kokoro import engine_version

    sentences = spoken_sentences(beat.text, table)
    spoken = "\n".join(s for _, s in sentences)
    digest = table.digest_for(normalize(beat.text))
    out: set[str] = set()
    for rev in range(1, prosody.CUT_REVISION):
        version = engine_version(voice, rev)
        out.add(cache_key(voice.engine, voice.voice, voice.speed, spoken, version, voice.post, digest))
        out.update(legacy_cache_keys(sentences, voice, version))
    return out


def _engine_version(voice: VoicePreset) -> str:
    if voice.engine == "kokoro":
        from .tts.kokoro import engine_version

        return engine_version(voice)
    return tts.get_engine(voice.engine).version(voice)


def load_narration(beat_id: str, entry: Path, cache_hit: bool = True) -> Narration:
    marks = json.loads((entry / "marks.json").read_text(encoding="utf-8"))
    return Narration(
        beat_id=beat_id,
        audio=entry / marks.get("audio", "audio.wav"),
        duration_s=float(marks["duration_s"]),
        marks=[SentenceMark(int(m["index"]), float(m["start_s"]), float(m["end_s"]), m["text"], m["spoken"])
               for m in marks["sentences"]],
        cache_key=marks.get("cache_key", entry.name),
        cache_hit=cache_hit,
    )


def narrate_beat(
    beat: Beat,
    voice: VoicePreset,
    pronunciations: list[Pronunciation],
    cache_dir: Path,
    *,
    engine: "tts.Engine | None" = None,
) -> Narration:
    """Narrate one beat, using and filling the cache at `cache_dir` (layout in FORMATS.md).

    `engine` defaults to the registry's shared instance for `voice.engine`; it is only
    started on a cache miss.
    """
    table = pronunciations if isinstance(pronunciations, PronunciationTable) else PronunciationTable(pronunciations)
    if not beat.text.strip():
        return Narration(beat_id=beat.id, audio=None, duration_s=0.0)
    key, sentences, version = beat_cache_key(beat, voice, table, engine)
    entry = entry_dir(cache_dir, key)
    if (entry / "marks.json").exists():
        return load_narration(beat.id, entry, cache_hit=True)
    for old in legacy_cache_keys(sentences, voice, version):
        if (entry_dir(cache_dir, old) / "marks.json").exists():
            return load_narration(beat.id, entry_dir(cache_dir, old), cache_hit=True)
    eng = engine or tts.get_engine(voice.engine)
    entry.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".tmp-{key[:12]}-", dir=entry.parent))
    try:
        raw_dir = tmp / "raw"
        raw_dir.mkdir()
        result = eng.synthesize([s for _, s in sentences], voice, raw_dir)
        if len(result.sentences) != len(sentences):
            raise RuntimeError(f"engine returned {len(result.sentences)} sentences for {len(sentences)}")
        frames: list[bytes] = []
        marks: list[dict] = []
        offset = 0
        for i, ((written, spoken), syn) in enumerate(zip(sentences, result.sentences)):
            post = raw_dir / f"p{i}.wav"
            audio.apply_post_chain(syn.wav, post, voice.post, voice.sample_rate)
            data, n, rate = audio.read_wav(post)
            if rate != voice.sample_rate:
                raise RuntimeError(f"sentence {i}: {rate} Hz, expected {voice.sample_rate}")
            t0 = offset / rate
            s0, s1 = audio.speech_bounds(data, rate)  # on the final (post chain) audio
            start, end = round(t0 + s0, 3), round(t0 + s1, 3)
            if marks and start < marks[-1]["end_s"]:
                start = marks[-1]["end_s"]
            marks.append({"index": i, "start_s": start, "end_s": max(start, end), "text": written, "spoken": spoken})
            frames.append(data)
            offset += n
        audio.write_wav(tmp / "audio.wav", b"".join(frames), voice.sample_rate)
        doc = {
            "format": MARKS_FORMAT,
            "cache_key": key,
            "engine": voice.engine,
            "engine_version": version,
            "voice": voice.voice,
            "speed": voice.speed,
            "sample_rate": voice.sample_rate,
            "audio": "audio.wav",
            "duration_s": round(offset / voice.sample_rate, 3),
            "sentences": marks,
            "skipped_options": result.skipped_options,
            "synth_s": round(result.synth_s, 3),
        }
        (tmp / "marks.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        shutil.rmtree(raw_dir)
        try:
            os.rename(tmp, entry)
        except OSError:
            if not (entry / "marks.json").exists():  # not a concurrent writer: a real error
                raise
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
    return load_narration(beat.id, entry, cache_hit=False)


@dataclass
class BeatReport:
    scene: str
    beat: str
    narration: Narration
    wall_s: float  # time spent on this beat (lookup, or synthesis plus post chain)


@dataclass
class VideoNarration:
    video: Video
    narrations: dict[tuple[str, str], Narration]
    reports: list[BeatReport]
    engine_startup_s: float = 0.0  # part of the misses' wall time spent starting the engine

    @property
    def hits(self) -> int:
        return sum(1 for r in self.reports if r.narration.cache_hit)

    @property
    def misses(self) -> int:
        return sum(1 for r in self.reports if not r.narration.silent and not r.narration.cache_hit)

    @property
    def silent(self) -> int:
        return sum(1 for r in self.reports if r.narration.silent)

    @property
    def synthesized_s(self) -> float:
        """Seconds of audio synthesized in this run (cache misses only)."""
        return sum(r.narration.duration_s for r in self.reports if not r.narration.silent and not r.narration.cache_hit)

    @property
    def synth_wall_s(self) -> float:
        return sum(r.wall_s for r in self.reports if not r.narration.silent and not r.narration.cache_hit)

    @property
    def rtf(self) -> float | None:
        """Real-time factor of the misses: wall time (synthesis and post chain, engine
        start-up excluded) / audio time. Below 1 is faster than real time. None when
        nothing was synthesized."""
        if not self.synthesized_s:
            return None
        return max(0.0, self.synth_wall_s - self.engine_startup_s) / self.synthesized_s


def load_preset(root: Path, name: str) -> VoicePreset:
    presets, issues = load_voices(paths.shared_dir(root) / "voices.yaml", root)
    errors = [i for i in issues if i.level == "error"]
    if errors or not presets or name not in presets:
        msg = "; ".join(str(i) for i in errors) or f"voice preset {name!r} not found"
        raise ValueError(msg)
    return presets[name]


def load_table(root: Path) -> PronunciationTable:
    entries, issues = load_pronunciations(paths.shared_dir(root) / "pronunciations.yaml", root)
    errors = [i for i in issues if i.level == "error"]
    if errors:
        raise ValueError("; ".join(str(i) for i in errors))
    return PronunciationTable(entries)


def narrate_video(
    video: Video,
    root: Path,
    cache_dir: Path | None = None,
    *,
    scenes: list[str] | None = None,
    beats: Collection[tuple[str, str]] | None = None,
    engine: "tts.Engine | None" = None,
    progress: Callable[[BeatReport], None] | None = None,
) -> VideoNarration:
    """Narrate every beat of `video` (or of `scenes`; or only `beats`, (scene, beat) ids), in
    manifest order."""
    voice = load_preset(root, video.voice)
    table = load_table(root)
    cache = Path(cache_dir) if cache_dir else paths.cache_dir()
    out: dict[tuple[str, str], Narration] = {}
    reports: list[BeatReport] = []

    def startup() -> float:
        eng = engine or tts.peek(voice.engine)
        return float(getattr(eng, "startup_s", 0.0) or 0.0)

    startup0 = startup()
    for scene in video.scenes:
        if scenes and scene.id not in scenes:
            continue
        for beat in scene.kept_beats:
            if beats is not None and (scene.id, beat.id) not in beats:
                continue
            t0 = time.monotonic()
            n = narrate_beat(beat, voice, table, cache, engine=engine)  # type: ignore[arg-type]
            rep = BeatReport(scene.id, beat.id, n, time.monotonic() - t0)
            out[(scene.id, beat.id)] = n
            reports.append(rep)
            if progress:
                progress(rep)
    return VideoNarration(video, out, reports, engine_startup_s=startup() - startup0)
