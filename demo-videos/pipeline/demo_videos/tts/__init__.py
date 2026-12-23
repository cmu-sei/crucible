"""TTS engines: a small registry. Kokoro (demo_videos.tts.kokoro) is the only engine.

An engine turns a beat's spoken sentences into one raw (pre post-chain) WAV per sentence.
The narrator (demo_videos.narrate) does the rest: post chain, joining, marks and cache.

Keep this module free of heavy imports: the Kokoro worker loads `prosody.py` by path, and
cache lookups must not start an engine.
"""

from __future__ import annotations

import atexit
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..shared import VoicePreset


@dataclass(frozen=True)
class SynthSentence:
    wav: Path  # s16le mono at the preset's sample rate, no post chain
    samples: int
    speech_start_s: float  # where the speech starts and ends inside `wav`
    speech_end_s: float


@dataclass
class SynthResult:
    sentences: list[SynthSentence]
    skipped_options: list[str] = field(default_factory=list)
    synth_s: float = 0.0  # time the engine spent


class Engine(Protocol):
    name: str
    startup_s: float  # total time spent starting the engine (loading the model)

    def version(self, preset: "VoicePreset") -> str:
        """The `engine version` part of the cache key: package version, weights revision
        and every enabled option with its values. Must not start the engine."""

    def synthesize(self, sentences: list[str], preset: "VoicePreset", work_dir: Path) -> SynthResult:
        """One WAV per spoken sentence, contiguous: concatenated they are the beat."""

    def close(self) -> None: ...


_FACTORIES: dict[str, Callable[[], Engine]] = {}
_INSTANCES: dict[str, Engine] = {}


def register(name: str, factory: Callable[[], Engine]) -> None:
    _FACTORIES[name] = factory


def names() -> list[str]:
    return sorted(_FACTORIES)


def get_engine(name: str) -> Engine:
    """The shared instance of engine `name` (created on first use, closed at exit)."""
    if name not in _INSTANCES:
        try:
            factory = _FACTORIES[name]
        except KeyError:
            raise ValueError(f"unknown TTS engine {name!r} (known: {', '.join(names())})") from None
        _INSTANCES[name] = factory()
    return _INSTANCES[name]


def peek(name: str) -> Engine | None:
    """The shared instance of `name` if it was created, without creating it."""
    return _INSTANCES.get(name)


def close_all() -> None:
    while _INSTANCES:
        _, eng = _INSTANCES.popitem()
        eng.close()


atexit.register(close_all)


def _kokoro() -> Engine:
    from .kokoro import KokoroEngine

    return KokoroEngine()


register("kokoro", _kokoro)
