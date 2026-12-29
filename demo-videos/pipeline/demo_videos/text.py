"""Narration text: whitespace, sentence splitting and the pronunciation table.

The written text (from a beat's `text`) goes to captions and the transcript. The spoken
text, after `apply_pronunciations`, is what the TTS engine synthesizes.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable

from .shared import Pronunciation

# Abbreviations that are never the end of a sentence (titles and Latin/short forms that
# are always followed by more of the same sentence). Compared lowercased, without the
# final period.
NEVER_FINAL = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "mt", "ft", "gen", "lt", "col", "capt",
    "sgt", "rep", "sen", "gov", "vs", "v", "e.g", "i.e", "cf", "approx", "ca", "no", "nos",
    "fig", "figs", "vol", "p", "pp", "ch", "sec", "dept", "est", "incl", "ref", "al",
}

# A run of terminators, optional closing quotes/brackets, then whitespace.
_BOUNDARY = re.compile(r"([.!?…]+)([\"'”’)\]]*)(\s+)")
_INITIALS = re.compile(r"^(?:[A-Za-z]\.)*[A-Za-z]$")  # "J", "U.S", "e.g" (final '.' removed)
_INLINE = re.compile(r"\[[^\]\n]+\]\(/[^)\n]*/\)")  # misaki inline phonemes: [word](/phonemes/)


def normalize(text: str) -> str:
    """Collapse runs of whitespace (YAML folded/literal blocks) to single spaces."""
    return " ".join((text or "").split())


def split_sentences(text: str) -> list[str]:
    """Split narration into sentences, aware of abbreviations, initials and decimals.

    A sentence ends at `.`, `!`, `?` or `…` (plus closing quotes or brackets) followed by
    whitespace, unless:
    - the next word starts with a lowercase letter ("e.g. the", "approx. three");
    - the terminator is a single `.` after a title or short form in `NEVER_FINAL`
      ("Dr. Patel", "vs. Caster"), or after initials ("J. Smith", "U.S. Steel").
    Numbers ("1.25") and host names ("cmu-sei.github.io") have no space after the dot, so
    they never split.
    """
    text = normalize(text)
    if not text:
        return []
    out: list[str] = []
    start = 0
    for m in _BOUNDARY.finditer(text):
        nxt = text[m.end():m.end() + 1]
        if not nxt or nxt.islower():
            continue
        if m.group(1) == ".":
            word = text[start:m.start()].rsplit(" ", 1)[-1].lstrip("\"'“‘([")
            if word.lower() in NEVER_FINAL or _INITIALS.match(word):
                continue
        out.append(text[start:m.end(2)].strip())
        start = m.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _entry_pattern(written: str) -> str:
    p = re.escape(written)
    if re.match(r"\w", written):
        p = r"(?<!\w)" + p
    if re.search(r"\w$", written):
        p = p + r"(?!\w)"
    return p


class PronunciationTable:
    """Written-to-spoken rewrites: case-sensitive, on word boundaries, longest match first,
    one pass (a replacement is never rewritten again). Text already in misaki inline
    phoneme markup, `[word](/phonemes/)`, is left alone."""

    def __init__(self, entries: Iterable[Pronunciation]):
        self.entries = sorted(entries, key=lambda e: (-len(e.written), e.written))
        self._map = {e.written: e.spoken for e in self.entries}
        self._re = (re.compile("|".join(_entry_pattern(e.written) for e in self.entries))
                    if self.entries else None)

    def apply(self, text: str) -> str:
        if self._re is None:
            return text
        out: list[str] = []
        pos = 0
        for m in _INLINE.finditer(text):
            out.append(self._sub(text[pos:m.start()]))
            out.append(m.group(0))
            pos = m.end()
        out.append(self._sub(text[pos:]))
        return "".join(out)

    def _sub(self, s: str) -> str:
        assert self._re is not None
        return self._re.sub(lambda m: self._map[m.group(0)], s)

    def digest(self) -> str:
        """sha256 of the canonical JSON of the whole table."""
        return _digest(self._map)

    def matching(self, text: str) -> dict[str, str]:
        """The entries (written -> spoken) whose written form occurs in `text` outside inline
        phoneme markup, on word boundaries. A superset of what `apply` rewrites (an entry a
        longer one covers counts too), so a change to any entry that can touch `text` shows."""
        plain = _INLINE.sub(" ", text)
        return {e.written: e.spoken for e in self.entries if re.search(_entry_pattern(e.written), plain)}

    def digest_for(self, text: str) -> str:
        """sha256 of the canonical JSON of the entries that can rewrite `text` (`matching`):
        part of the narration cache key, so a pronunciation change re-voices only the beats
        it can touch."""
        return _digest(self.matching(text))


def _digest(mapping: dict[str, str]) -> str:
    canon = json.dumps(mapping, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def apply_pronunciations(text: str, entries: Iterable[Pronunciation]) -> str:
    return PronunciationTable(entries).apply(text)
