"""Captions, transcript and chapters, from the narration marks (formats: FORMATS.md §8).

- `build_cues(placements)`: caption cues from narrations placed at their output times
  (`timeline.json` `narration[].out_start`). At most 2 lines of 42 characters per cue;
  longer sentences become consecutive cues split at word boundaries, with their time shared
  out by characters. Cues are in order and never overlap.
- `srt_text`/`vtt_text`, `transcript_text`, `chapters_text` render the files, and
  `write_outputs` writes all four next to the MP4 from a timeline.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .manifest import Video
from .narrate import Narration
from .text import normalize

MAX_CHARS = 42
MAX_LINES = 2
CUE_TAIL_S = 0.4  # a sentence's last cue stays up this long after the speech (not past the next cue)
PUNCT_END = ",;:.!?…—)"


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    lines: tuple[str, ...]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


# --- line breaking ------------------------------------------------------------------------

def _hard_wrap(words: list[str], width: int) -> list[str]:
    """Words longer than `width` (URLs) are cut into width-sized pieces."""
    out = []
    for w in words:
        while len(w) > width:
            out.append(w[:width])
            w = w[width:]
        if w:
            out.append(w)
    return out


def wrap_lines(text: str, width: int = MAX_CHARS) -> tuple[str, ...] | None:
    """`text` as one line, or two balanced lines, each at most `width` characters; None if
    it doesn't fit in two. Two lines break at the word boundary that balances them best,
    preferring a break after punctuation."""
    words = _hard_wrap(text.split(), width)
    one = " ".join(words)
    if len(one) <= width:
        return (one,) if one else ()
    best: tuple[float, int] | None = None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if len(a) > width or len(b) > width:
            continue
        score = abs(len(a) - len(b)) - (6 if words[i - 1][-1] in PUNCT_END else 0)
        if best is None or score < best[0]:
            best = (score, i)
    if best is None:
        return None
    i = best[1]
    return (" ".join(words[:i]), " ".join(words[i:]))


def split_text(text: str, width: int = MAX_CHARS, lines: int = MAX_LINES) -> list[tuple[str, ...]]:
    """Split a sentence into the fewest cues that each fit (`lines` × `width`), with the
    words shared out as evenly as possible by characters."""
    words = _hard_wrap(normalize(text).split(), width)
    if not words:
        return []
    total = len(" ".join(words))
    n = max(1, math.ceil(total / (width * lines)))
    while n <= len(words):
        groups = _balanced_groups(words, n)
        wrapped = [wrap_lines(" ".join(g), width) if lines == 2 else _one_line(g, width) for g in groups]
        if all(w is not None for w in wrapped):
            return [w for w in wrapped if w]  # type: ignore[misc]
        n += 1
    return [(w,) for w in words]


def _one_line(words: list[str], width: int) -> tuple[str, ...] | None:
    s = " ".join(words)
    return (s,) if len(s) <= width else None


def _balanced_groups(words: list[str], n: int) -> list[list[str]]:
    """`n` consecutive groups of `words` whose character lengths are close to equal."""
    total = len(" ".join(words))
    groups: list[list[str]] = []
    cur: list[str] = []
    done = 0  # characters in finished groups, separators included
    for idx, w in enumerate(words):
        left_words = len(words) - idx
        left_groups = n - len(groups)
        if cur and left_groups > 1:
            target = (total - done) / left_groups
            cur_len = len(" ".join(cur))
            with_w = cur_len + 1 + len(w)
            # close the group when adding w overshoots the target more than stopping
            # short, or when the remaining words are needed for the remaining groups
            if abs(with_w - target) > abs(cur_len - target) or left_words < left_groups:
                groups.append(cur)
                done += cur_len + 1
                cur = []
        cur.append(w)
    groups.append(cur)
    return groups


# --- cues ---------------------------------------------------------------------------------

def sentence_cues(text: str, start: float, end: float) -> list[Cue]:
    parts = split_text(text)
    if not parts:
        return []
    lens = [len(" ".join(p)) for p in parts]
    total = sum(lens)
    out = []
    t = start
    for i, (p, n) in enumerate(zip(parts, lens)):
        t_end = end if i == len(parts) - 1 else t + (end - start) * n / total
        out.append(Cue(t, t_end, p))
        t = t_end
    return out


def build_cues(placements: Iterable[tuple[float, Narration]]) -> list[Cue]:
    """Cues for narrations placed at output times, sorted, with overlaps trimmed (a cue ends
    no later than the next one starts) and empty cues dropped. A sentence's last cue is held
    `CUE_TAIL_S` past the speech. Times are rounded to ms."""
    cues: list[Cue] = []
    for out_start, n in placements:
        for m in n.marks:
            parts = sentence_cues(m.text, out_start + m.start_s, out_start + m.end_s)
            if parts:
                parts[-1] = Cue(parts[-1].start, parts[-1].end + CUE_TAIL_S, parts[-1].lines)
            cues.extend(parts)
    return tidy_cues(cues)


def tidy_cues(cues: Iterable[Cue]) -> list[Cue]:
    """`cues` sorted, rounded to ms, with overlaps trimmed (a cue ends no later than the next
    one starts) and empty cues dropped."""
    cues = sorted(cues, key=lambda c: c.start)
    out: list[Cue] = []
    for i, c in enumerate(cues):
        start = _ms(c.start)
        end = _ms(c.end)
        if i + 1 < len(cues):
            end = min(end, _ms(cues[i + 1].start))
        if out:
            start = max(start, out[-1].end)
        if end > start:
            out.append(Cue(start, end, c.lines))
    return out


def _ms(t: float) -> float:
    return round(max(0.0, t), 3)


def _stamp(t: float, sep: str) -> str:
    ms = int(round(t * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


_STAMP = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})$")


def _parse_stamp(s: str) -> float:
    m = _STAMP.match(s.strip())
    if not m:
        raise ValueError(f"not a cue time: {s!r}")
    h, mi, se, ms = (int(g or 0) for g in m.groups())
    return h * 3600 + mi * 60 + se + ms / 1000


def parse_cues(text: str) -> list[Cue]:
    """The cues of an SRT or VTT file (what `srt_text` and `vtt_text` write), in file order."""
    cues: list[Cue] = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        at = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if at is None:  # the WEBVTT header, NOTE and STYLE blocks
            continue
        a, b = lines[at].split("-->", 1)
        b = b.split()[0] if b.split() else b  # a VTT cue may have settings after its end
        cues.append(Cue(_parse_stamp(a), _parse_stamp(b), tuple(lines[at + 1:])))
    return cues


def srt_text(cues: list[Cue]) -> str:
    blocks = [f"{i}\n{_stamp(c.start, ',')} --> {_stamp(c.end, ',')}\n{c.text}\n"
              for i, c in enumerate(cues, 1)]
    return "\n".join(blocks)


def vtt_text(cues: list[Cue]) -> str:
    blocks = [f"{_stamp(c.start, '.')} --> {_stamp(c.end, '.')}\n{c.text.replace('-->', '->')}\n" for c in cues]
    return "WEBVTT\n\n" + "\n".join(blocks)


# --- transcript and chapters ---------------------------------------------------------------

def transcript_text(video: Video) -> str:
    """`# title`, `## scene title` per scene, one paragraph per narrated beat (as written)."""
    out = [f"# {video.title}", ""]
    for scene in video.scenes:
        out += [f"## {scene.title}", ""]
        for beat in scene.kept_beats:
            text = normalize(beat.text)
            if text:
                out += [text, ""]
    return "\n".join(out).rstrip() + "\n"


def _ffmeta_escape(s: str) -> str:
    for ch in ("\\", "=", ";", "#", "\n"):
        s = s.replace(ch, "\\" + ch)
    return s


def chapters_text(chapters: Iterable[tuple[str, float, float]]) -> str:
    """FFMETADATA1 with one [CHAPTER] per (title, start_s, end_s), TIMEBASE=1/1000."""
    out = [";FFMETADATA1"]
    for title, start, end in chapters:
        out += ["", "[CHAPTER]", "TIMEBASE=1/1000", f"START={int(round(start * 1000))}",
                f"END={int(round(end * 1000))}", f"title={_ffmeta_escape(title)}"]
    return "\n".join(out) + "\n"


# --- from a timeline ------------------------------------------------------------------------

def placements_from_timeline(timeline: dict, narrations: dict[tuple[str, str], Narration]) -> list[tuple[float, Narration]]:
    """(out_start, Narration) for each `timeline.narration` entry."""
    out = []
    for e in timeline.get("narration", []):
        n = narrations.get((e["scene"], e["beat"]))
        if n is not None and not n.silent:
            out.append((float(e["out_start"]), n))
    return out


def chapters_from_timeline(timeline: dict) -> list[tuple[str, float, float]]:
    """One chapter per scene; consecutive scenes with the same title (the platform video's
    steps that span several scenes) share one chapter. No app video repeats a title."""
    out: list[tuple[str, float, float]] = []
    for s in timeline.get("scenes", []):
        title, start, end = s["title"], float(s["out_start"]), float(s["out_end"])
        if out and out[-1][0] == title:
            out[-1] = (title, out[-1][1], end)
        else:
            out.append((title, start, end))
    return out


@dataclass(frozen=True)
class CaptionFiles:
    srt: Path
    vtt: Path
    transcript: Path
    chapters: Path


def write_outputs(video: Video, timeline: dict, narrations: dict[tuple[str, str], Narration],
                  out_dir: Path, cues: list[Cue] | None = None) -> CaptionFiles:
    """Write `<output_name>.srt/.vtt/.md/.chapters.txt` into `out_dir`. The captions are
    `cues` when given, else built from the timeline's narration placements."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if cues is None:
        cues = build_cues(placements_from_timeline(timeline, narrations))
    name = video.output_name
    files = CaptionFiles(out_dir / f"{name}.srt", out_dir / f"{name}.vtt", out_dir / f"{name}.md",
                         out_dir / f"{name}.chapters.txt")
    files.srt.write_text(srt_text(cues), encoding="utf-8")
    files.vtt.write_text(vtt_text(cues), encoding="utf-8")
    files.transcript.write_text(transcript_text(video), encoding="utf-8")
    files.chapters.write_text(chapters_text(chapters_from_timeline(timeline)), encoding="utf-8")
    return files


# Draft placement, before assembly exists for a video: the assembler's scene structure
# (0.8 s fade in, 0.6 s lead, beats back to back, 0.8 s fade out), with each beat lasting
# max(narration, hold_min_s) plus 0.25 s at each edge. Footage length isn't known here.
FADE_IN_S, LEAD_S, FADE_OUT_S, BEAT_EDGE_S = 0.8, 0.6, 0.8, 0.25


def draft_timeline(video: Video, narrations: dict[tuple[str, str], Narration]) -> dict:
    """A timeline.json-shaped dict (scenes and narration only) for previewing captions."""
    t = 0.0
    scenes, narr = [], []
    for scene in video.scenes:
        s0 = t
        t += FADE_IN_S + LEAD_S
        for beat in scene.kept_beats:
            n = narrations.get((scene.id, beat.id))
            dur = max(n.duration_s if n else 0.0, beat.hold_min_s)
            t += BEAT_EDGE_S
            if n is not None and not n.silent:
                narr.append({"scene": scene.id, "beat": beat.id, "out_start": round(t, 3),
                             "cache_key": n.cache_key, "duration_s": n.duration_s})
            t += dur + BEAT_EDGE_S
        t += FADE_OUT_S
        scenes.append({"scene": scene.id, "kind": scene.kind, "title": scene.title, "take": None,
                       "out_start": round(s0, 3), "out_end": round(t, 3)})
    return {"format": 1, "video": video.id, "draft": True, "duration_s": round(t, 3),
            "scenes": scenes, "narration": narr}
