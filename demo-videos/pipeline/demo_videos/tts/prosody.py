"""Prosody shaping for Kokoro, as plain Python on lists (no numpy, no torch).

The Kokoro worker (kokoro_worker.py, run with the Kokoro venv's python) loads this file by
path, so it must import nothing outside the standard library. Unit tests cover it in CI.

Kokoro facts these helpers rely on (kokoro 0.9.4, checked against the model):
- tokens are phoneme characters; input ids are `[0, *chars, 0]`, so the character at
  index `i` of the phoneme string is token `i + 1`;
- the predicted duration of a token is in frames of 600 samples at 24 kHz (40 frames/s);
- F0 is predicted at twice the frame rate (80 values/s).
"""

from __future__ import annotations

from dataclasses import dataclass, field

SAMPLE_RATE = 24000
FRAME_SAMPLES = 600
FRAMES_PER_S = SAMPLE_RATE / FRAME_SAMPLES  # 40
F0_PER_FRAME = 2
#: The search for a cut runs from the end of part k-1 to the first token of part k, at most
#: PRE_FRAMES before it. Reaching past that token lets the closure after a short first word
#: ("the", "a") into the window, and the word goes to the wrong side; starting earlier than
#: PRE_FRAMES keeps the murmur Kokoro puts in a pause, heard as "and" or "at".
LAG_FRAMES = 0
PRE_FRAMES = 6
CUT_TOL_DB = 4.0  # a pause this close to the quietest point wins if it comes first
#: Revision of how the worker cuts a chunk into sentences (in the engine version, so a
#: change re-synthesizes the cache). 2: earliest valley; 3: PRE_FRAMES, LAG_FRAMES 0, no lead pause.
CUT_REVISION = 3
PHRASE_PUNCT = ",;:"
SENTENCE_PUNCT = ".!?…"

#: The options, in the order they appear in the engine version string.
OPTION_ORDER = ("passage", "lead_in", "lead_words", "style_len", "sentence_pause_ms",
                "comma_ms", "phrase_stretch", "onset_pitch")


def option_tag(name: str, settings: dict) -> str:
    """`name(values)` for the engine version string (cache key)."""
    if name == "passage":
        return f"passage({int(settings.get('max_phonemes', 510))})"
    if name == "lead_in":
        return f"lead_in({settings.get('phrase', 'Okay.')})"
    if name == "lead_words":
        return f"lead_words({int(settings.get('count', 3))})"
    if name == "onset_pitch":
        return f"onset_pitch({float(settings.get('value', 0.35))!r},{float(settings.get('window_s', 0.72))!r})"
    return f"{name}({settings.get('value')!r})"


def enabled_options(prosody: dict[str, dict]) -> dict[str, dict]:
    return {k: v for k, v in prosody.items() if isinstance(v, dict) and v.get("enabled")}


def ms_to_frames(ms: float) -> int:
    return max(0, round(ms / 1000.0 * FRAMES_PER_S))


# --- chunking ------------------------------------------------------------------------

def split_long(ps: str, limit: int) -> list[str]:
    """Split a phoneme string longer than `limit` at spaces, preferring the last space
    after `,;:` that keeps the piece within the limit."""
    pieces: list[str] = []
    rest = ps.strip()
    while len(rest) > limit:
        window = rest[:limit + 1]
        cut = -1
        for i in range(len(window) - 1, 0, -1):
            if window[i] == " " and window[i - 1] in PHRASE_PUNCT:
                cut = i
                break
        if cut <= limit // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = limit
        pieces.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return pieces


@dataclass
class Piece:
    sentence: int  # index of the sentence this piece belongs to
    ps: str  # phonemes
    first: bool  # the first piece of its sentence
    last: bool  # the last piece of its sentence


@dataclass
class Chunk:
    lead: str  # phonemes synthesized first and cut off ("" for none)
    pieces: list[Piece] = field(default_factory=list)

    def parts(self) -> list[str]:
        return ([self.lead] if self.lead else []) + [p.ps for p in self.pieces]

    def phonemes(self) -> str:
        return " ".join(self.parts())

    def pause_ends(self) -> list[int]:
        """Char indices in `phonemes()` of each sentence's last char (they get the sentence
        pause). Not the lead's: Kokoro fills a longer pause after it with murmur."""
        spans = part_spans(self.parts())
        off = 1 if self.lead else 0
        return [spans[k + off][1] - 1 for k, pc in enumerate(self.pieces) if pc.last and pc.ps]


def make_pieces(sentence_ps: list[str], limit: int) -> list[Piece]:
    out: list[Piece] = []
    for i, ps in enumerate(sentence_ps):
        parts = split_long(ps, limit) or [""]
        for j, part in enumerate(parts):
            out.append(Piece(i, part, j == 0, j == len(parts) - 1))
    return out


def last_words(ps: str, count: int) -> str:
    words = ps.split()
    return " ".join(words[-count:]) if count > 0 else ""


def plan_chunks(pieces: list[Piece], *, max_phonemes: int = 510, passage: bool = True,
                lead_in: str = "", lead_words: int = 0) -> list[Chunk]:
    """Group pieces into chunks of at most `max_phonemes` phonemes, leads included.

    - `passage`: as many whole pieces per chunk as fit; otherwise one piece per chunk.
    - The first chunk leads with `lead_in` (if any). A later chunk leads with the last
      `lead_words` words of the piece before it, when that piece ends a sentence;
      otherwise with `lead_in`. A chunk that continues a split sentence has no lead.
    - A lead that would not fit is dropped.
    """
    chunks: list[Chunk] = []
    prev: Piece | None = None
    for piece in pieces:
        cur = chunks[-1] if chunks else None
        if cur is not None and passage and len(cur.phonemes()) + 1 + len(piece.ps) <= max_phonemes:
            cur.pieces.append(piece)
            prev = piece
            continue
        if prev is None:
            lead = lead_in
        elif not piece.first:
            lead = ""
        elif lead_words and prev.last and prev.ps and prev.ps[-1] in SENTENCE_PUNCT + PHRASE_PUNCT:
            lead = last_words(prev.ps, lead_words)
        else:
            lead = lead_in
        if lead and len(lead) + 1 + len(piece.ps) > max_phonemes:
            lead = ""
        chunks.append(Chunk(lead, [piece]))
        prev = piece
    return chunks


def part_spans(parts: list[str]) -> list[tuple[int, int]]:
    """Character spans `[start, end)` of each part in `" ".join(parts)`."""
    spans = []
    pos = 0
    for p in parts:
        spans.append((pos, pos + len(p)))
        pos += len(p) + 1
    return spans


# --- durations and pitch ---------------------------------------------------------------

def adjust_durations(durs: list[int], ps: str, *, comma_frames: int = 0, stretch: float = 1.0,
                     sentence_ends: list[int] = (), sentence_frames: int = 0) -> list[int]:
    """Shape Kokoro's predicted durations (one per token, `len(ps) + 2` of them).

    - `stretch`: phrase-final lengthening; the word right before each `,;:` has its
      durations multiplied (at least 1 frame each);
    - `comma_frames`: extra frames on each `,;:` token (a longer phrase pause);
    - `sentence_ends`: character indices of the last character of each sentence; the
      token after it (the separating space, or the final pad token) gets
      `sentence_frames` more frames.
    """
    out = list(durs)
    if len(out) != len(ps) + 2:
        raise ValueError(f"{len(out)} durations for {len(ps)} phonemes (expected {len(ps) + 2})")
    for i, ch in enumerate(ps):
        if ch not in PHRASE_PUNCT:
            continue
        tok = i + 1
        if stretch != 1.0:
            j = i - 1
            while j >= 0 and ps[j] == " ":
                j -= 1
            while j >= 0 and ps[j] != " " and ps[j] not in PHRASE_PUNCT + SENTENCE_PUNCT:
                out[j + 1] = max(1, round(out[j + 1] * stretch))
                j -= 1
        out[tok] += comma_frames
    if sentence_frames:
        for end in sentence_ends:
            out[min(end + 2, len(out) - 1)] += sentence_frames
    return out


def frame_starts(durs: list[int]) -> list[int]:
    """The first frame of each token."""
    starts, acc = [], 0
    for d in durs:
        starts.append(acc)
        acc += d
    return starts


def median(values: list[float]) -> float:
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def damp_onset(f0: list[float], start: int, end: int, amount: float, window: int,
               voiced_hz: float = 10.0) -> list[float]:
    """Damp the pitch above the median over the first `window` values of `f0[start:end]`.

    The median is over the voiced values of the whole span. Above it, a value becomes
    `median + (f0 - median) * (1 - amount * w)`, where `w` is 1 over the first 3/4 of the
    window, then falls linearly to 0, so there is no step at the window's end.
    """
    out = list(f0)
    end = min(end, len(out))
    voiced = [v for v in out[start:end] if v > voiced_hz]
    if not voiced or window <= 0:
        return out
    med = median(voiced)
    flat = int(window * 0.75)
    for k in range(min(window, end - start)):
        w = 1.0 if k < flat else max(0.0, 1.0 - (k - flat) / max(1, window - flat))
        v = out[start + k]
        if v > med:
            out[start + k] = med + (v - med) * (1.0 - amount * w)
    return out


# --- audio boundaries ------------------------------------------------------------------

def quietest(energy: list[float], lo: int, hi: int, smooth: int = 3, tol_db: float = 0.0) -> int:
    """Index in `[lo, hi)` of the quiet point to cut at, on `energy` smoothed over `smooth`.

    With `tol_db` 0 it is the minimum. Otherwise it is the earliest valley (a local minimum)
    within `tol_db` of the minimum: the closure of a stop just after a short word ("the",
    "a") can be a little quieter than the real pause before it, and cutting there would
    move the word to the wrong side of the cut.
    """
    lo, hi = max(0, lo), min(len(energy), hi)
    if hi <= lo:
        return max(0, min(lo, len(energy) - 1))
    half = smooth // 2
    vals = []
    for i in range(lo, hi):
        a, b = max(0, i - half), min(len(energy), i + half + 1)
        vals.append(sum(energy[a:b]) / (b - a))
    best_j = min(range(len(vals)), key=vals.__getitem__)
    if tol_db > 0:
        limit = vals[best_j] * 10 ** (tol_db / 20)
        for j in range(1, best_j):
            if vals[j] <= limit and vals[j] <= vals[j - 1] and vals[j] <= vals[j + 1]:
                return lo + j
    return lo + best_j


def speech_bounds(energy: list[float], hop_s: float, rel_db: float = -30.0,
                  floor_db: float = -50.0) -> tuple[float, float]:
    """Start and end (seconds) of the speech in a segment, from per-hop RMS energy (linear,
    full scale 1.0): the first and last hop at or above `rel_db` below the loudest hop, and
    never below `floor_db` dBFS (Kokoro's noise floor and breath tails sit under it)."""
    if not energy:
        return 0.0, 0.0
    thr = max(max(energy) * 10 ** (rel_db / 20.0), 10 ** (floor_db / 20.0))
    above = [i for i, e in enumerate(energy) if e >= thr]
    if not above:
        return 0.0, len(energy) * hop_s
    return above[0] * hop_s, (above[-1] + 1) * hop_s


def rms_hops(samples, hop: int, window: int) -> list[float]:
    """RMS (full scale 1.0) of `window`-sample windows every `hop` samples of int16
    `samples` (any sequence of ints)."""
    n = len(samples)
    out = []
    for i in range(0, max(1, n - window + hop), hop):
        chunk = samples[i:i + window]
        if not chunk:
            break
        out.append((sum(v * v for v in chunk) / len(chunk)) ** 0.5 / 32768.0)
    return out
