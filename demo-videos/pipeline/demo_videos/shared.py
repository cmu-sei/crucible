"""Loaders for the shared configuration in `videos/_shared/`.

- `voices.yaml`: voice presets (engine, voice, speed, prosody options, post chain).
- `pronunciations.yaml`: the written-to-spoken table applied to narration before synthesis.

The narration task interprets these; this module only parses and checks their shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from . import paths

if TYPE_CHECKING:
    from .manifest import Issue

ENGINES = ("kokoro",)


@dataclass
class VoicePreset:
    name: str
    engine: str
    voice: str
    speed: float
    sample_rate: int = 24000
    lang: str = "a"
    engine_version: str | None = None
    model: str | None = None
    model_revision: str | None = None
    #: option name -> settings; every option has `enabled: bool` (see voices.yaml)
    prosody: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: ffmpeg audio filters applied in order, per sentence
    post: list[str] = field(default_factory=list)

    def prosody_enabled(self, option: str) -> bool:
        return bool(self.prosody.get(option, {}).get("enabled", False))


@dataclass
class Pronunciation:
    written: str  # matched case-sensitively, on word boundaries, longest first
    spoken: str  # replacement text; may contain misaki inline phonemes: [word](/phonemes/)


def _issue(level: str, where: str, msg: str) -> "Issue":
    from .manifest import Issue

    return Issue(level, where, msg)  # type: ignore[arg-type]


def load_voices(path: Path, root: Path | None = None) -> tuple[dict[str, VoicePreset] | None, list["Issue"]]:
    file = paths.display(path, root)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, [_issue("error", file, "file not found")]
    except yaml.YAMLError as e:
        return None, [_issue("error", file, f"invalid YAML: {e}")]
    issues: list[Issue] = []
    presets: dict[str, VoicePreset] = {}
    raw = (data or {}).get("presets") if isinstance(data, dict) else None
    if not isinstance(raw, dict) or not raw:
        return {}, [_issue("error", file, "expected a non-empty 'presets' mapping")]
    for name, p in raw.items():
        where = f"{file}: presets.{name}"
        if not isinstance(p, dict):
            issues.append(_issue("error", where, "a preset must be a mapping"))
            continue
        missing = [k for k in ("engine", "voice", "speed") if k not in p]
        if missing:
            issues.append(_issue("error", where, f"missing {', '.join(missing)}"))
            continue
        if p["engine"] not in ENGINES:
            issues.append(_issue("error", where, f"unknown engine {p['engine']!r} (known: {', '.join(ENGINES)})"))
        prosody = p.get("prosody") or {}
        for opt, settings in prosody.items():
            if not isinstance(settings, dict) or not isinstance(settings.get("enabled"), bool):
                issues.append(_issue("error", f"{where}.prosody.{opt}", "each option needs 'enabled: true|false'"))
        post = p.get("post") or []
        if not isinstance(post, list) or not all(isinstance(f, str) for f in post):
            issues.append(_issue("error", f"{where}.post", "must be a list of ffmpeg filter strings"))
            post = []
        known = {"engine", "voice", "speed", "sample_rate", "lang", "engine_version", "model", "model_revision", "prosody", "post"}
        for k in sorted(set(p) - known):
            issues.append(_issue("error", where, f"unknown key {k!r}"))
        presets[name] = VoicePreset(
            name=name,
            engine=p["engine"],
            voice=p["voice"],
            speed=float(p["speed"]),
            sample_rate=int(p.get("sample_rate", 24000)),
            lang=str(p.get("lang", "a")),
            engine_version=p.get("engine_version"),
            model=p.get("model"),
            model_revision=p.get("model_revision"),
            prosody=prosody if isinstance(prosody, dict) else {},
            post=post,
        )
    return presets, issues


def load_pronunciations(path: Path, root: Path | None = None) -> tuple[list[Pronunciation], list["Issue"]]:
    """Entries sorted longest `written` first (the order they must be applied in)."""
    file = paths.display(path, root)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [_issue("error", file, "file not found")]
    except yaml.YAMLError as e:
        return [], [_issue("error", file, f"invalid YAML: {e}")]
    raw = (data or {}).get("pronunciations") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return [], [_issue("error", file, "expected a 'pronunciations' mapping of written: spoken")]
    issues = []
    entries = []
    for written, spoken in raw.items():
        if not isinstance(written, str) or not isinstance(spoken, str) or not spoken.strip():
            issues.append(_issue("error", f"{file}: {written!r}", "written and spoken forms must be non-empty strings"))
            continue
        entries.append(Pronunciation(written, spoken))
    entries.sort(key=lambda e: (-len(e.written), e.written))
    return entries, issues
