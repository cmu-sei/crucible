"""Check that every narrated sentence starts with its first word, using speech recognition.

Usage (from demo-videos/):
    uv run --project pipeline --with faster-whisper python -I scripts/check_openers.py \
        .data/splice/<app>/timeline.json [...]

The narrator synthesizes a lead ("Okay." or the previous sentence's last words) in front of
a sentence and cuts it off, and cuts a chunk into sentences, at a quiet point just before
each sentence (prosody.PRE_FRAMES, LAG_FRAMES). A cut in the wrong place moves a short first
word ("The", "A") to the other side, so the sentence starts on its second word ("Player
enters their answer"), or leaves a fragment of the lead in front of it. Listening to a whole
video rarely catches it; this does.

For each beat in the timeline it reads the narration cache entry (`<cache>/tts/`, see
pipeline/FORMATS.md), runs faster-whisper (small.en, CPU) on each sentence alone, and
compares the first word it hears with the first word of the text. A mismatch is checked
again in a transcript of the whole beat (a short sentence heard alone is often misheard), and
it prints each one that fails there too and exits 1 if there are any. A recognizer still
mishears names ("Site" for CITE, "Topo Mojo"): listen to each flagged sentence before you
change anything, and when the model itself doesn't say the word clearly ("An admin" heard as
"and admin"), reword the line. It needs the model download the first time (about 500 MB),
so it is a review step, not part of scripts/test.sh. See
docs/video-review-lessons.md, "Audio".
"""

from __future__ import annotations

import json
import re
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from demo_videos.narrate import entry_dir  # noqa: E402
from demo_videos.paths import cache_dir  # noqa: E402

RATE = 16000  # what the recognizer expects
#: How the recognizer spells words the voice says right (first words only)
HEARD_AS = {"cite": {"site"}, "caster": {"castor"}, "ctrlclick": {"controlclick", "control"},
            "eight": {"8"}, "two": {"2"}, "three": {"3"}}


def load(path: Path) -> np.ndarray:
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        audio = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
    step = rate / RATE
    return np.interp(np.arange(0, len(audio), step), np.arange(len(audio)), audio).astype(np.float32)


def words(text: str) -> list[str]:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # pronunciation markup: [word](/ipa/)
    return [w for w in (re.sub(r"[^a-z0-9]", "", t.lower()) for t in text.split()) if w]


def opener_ok(expected: list[str], heard: list[str]) -> bool:
    if not expected:
        return True
    first = expected[0]
    if not heard:
        return False
    # a name heard as two words ("Topo Mojo") still starts the sentence
    return (heard[0] == first or heard[0] in HEARD_AS.get(first, ())
            or "".join(heard[:2]) == first or "".join(heard[:3]) == first)


def opener_in_context(expected: list[str], prev_last: str | None, beat: list[str]) -> bool:
    """The sentence's first words in the whole beat's transcript, right after the sentence
    before it (or at the start). A short sentence heard alone is often misheard ("and they
    keep..." for "They keep..."); heard in context it isn't."""
    k = min(3, len(expected))
    if not k:
        return True
    for i in range(len(beat) - k + 1):
        if beat[i:i + k] == expected[:k] and ((i == 0) if prev_last is None else (i > 0 and beat[i - 1] == prev_last)):
            return True
    return False


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    from faster_whisper import WhisperModel

    model = WhisperModel("small.en", device="cpu", compute_type="int8")
    cache = cache_dir()
    pad = np.zeros(RATE // 5, np.float32)
    checked = flagged = missing = 0
    for timeline in argv:
        t = json.loads(Path(timeline).read_text(encoding="utf-8"))
        video = t.get("video", Path(timeline).parent.name)
        for n in t.get("narration", []):
            entry = entry_dir(cache, n["cache_key"])
            if not (entry / "marks.json").exists():
                missing += 1
                print(f"{video}/{n['scene']}/{n['beat']}: not in the local cache, skipped")
                continue
            marks = json.loads((entry / "marks.json").read_text(encoding="utf-8"))
            audio = load(entry / marks.get("audio", "audio.wav"))
            beat_words: list[str] | None = None
            prev_last: str | None = None
            for s in marks["sentences"]:
                seg = audio[int(s["start_s"] * RATE):int(s["end_s"] * RATE)]
                segs, _ = model.transcribe(np.concatenate([pad, seg, pad]), beam_size=5, language="en",
                                           condition_on_previous_text=False)
                heard = " ".join(x.text.strip() for x in segs)
                checked += 1
                expected = words(s["text"])
                if not opener_ok(expected, words(heard)):
                    if beat_words is None:
                        segs, _ = model.transcribe(np.concatenate([pad, audio, pad]), beam_size=5, language="en")
                        beat_words = words(" ".join(x.text.strip() for x in segs))
                    if not opener_in_context(expected, prev_last, beat_words):
                        flagged += 1
                        print(f"{video}/{n['scene']}/{n['beat']}#{s['index']}: {s['text'][:50]!r} heard as {heard[:50]!r}")
                prev_last = expected[-1] if expected else prev_last
    print(f"{checked} sentences checked, {flagged} flagged, {missing} beats not in the cache")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
