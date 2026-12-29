"""Kokoro-82M on CPU, run in a worker subprocess with its own venv (or on a GPU server).

Kokoro needs torch, spaCy and misaki; the pipeline itself needs none of them, so they live
in a separate venv (created by `pipeline/bin/install-kokoro.sh`, pinned by
`kokoro-requirements.txt` and `kokoro-constraints.txt`). One worker process per run loads
the model once and synthesizes every beat.

Configuration (environment):

- `DEMO_VIDEOS_KOKORO_VENV`: the venv (default `$DEMO_VIDEOS_CACHE/kokoro-venv`). If it
  doesn't exist and this interpreter can import `kokoro`, the worker uses this interpreter.
- `DEMO_VIDEOS_KOKORO_MODELS`: weights directory (default `$DEMO_VIDEOS_CACHE/models`);
  files go in `<dir>/<repo with / as -->/<revision>/` and are downloaded on first use.
- `DEMO_VIDEOS_TTS_THREADS`: torch threads (default: the CPUs this container may use).
- `DEMO_VIDEOS_TTS_URL`: optional, a Kokoro server on a GPU (`kokoro_server.py`, started by
  `pipeline/bin/tts-gpu-start.sh` on a GPU host or by the Job in `deploy/jobs/tts-gpu.yaml`).
  Unset (the default), every beat is synthesized on CPU. When set and it answers `/healthz` for
  the preset's model, beats are synthesized there; when it doesn't (not running, no GPU free,
  still starting, a request fails), this process uses the CPU worker. Same worker code either
  way; on the GPU the durations match within a few ms but the samples aren't bit-identical.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
import urllib.error
import urllib.request
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING

from .. import paths
from . import SynthResult, SynthSentence, prosody

if TYPE_CHECKING:
    from ..shared import VoicePreset

PACKAGE_VERSION = "0.9.4"
DEFAULT_REPO = "hexgrad/Kokoro-82M"
#: hexgrad/Kokoro-82M at 2025-04-10 (Kokoro v1.0 weights, kokoro-v1_0.pth)
DEFAULT_REVISION = "f3ff3571791e39611d31c381e3a41a3af07b4987"
HERE = Path(__file__).resolve().parent
WORKER = HERE / "kokoro_worker.py"
REQUIREMENTS = HERE / "kokoro-requirements.txt"
CONSTRAINTS = HERE / "kokoro-constraints.txt"


class EngineError(RuntimeError):
    pass


def venv_dir() -> Path:
    env = os.environ.get("DEMO_VIDEOS_KOKORO_VENV")
    return Path(env) if env else paths.cache_dir() / "kokoro-venv"


def models_dir() -> Path:
    env = os.environ.get("DEMO_VIDEOS_KOKORO_MODELS")
    return Path(env) if env else paths.cache_dir() / "models"


def cpu_count() -> int:
    """CPUs this process may use: the cgroup CPU limit, else the affinity mask."""
    env = os.environ.get("DEMO_VIDEOS_TTS_THREADS")
    if env:
        return max(1, int(env))
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            n = min(n, max(1, round(int(quota) / int(period))))
    except (OSError, ValueError):
        pass
    return max(1, n)


def engine_version(preset: "VoicePreset", cut_revision: int | None = None) -> str:
    """`kokoro-<version>@<revision[:12]>/cut<N>+<option(values)>,...`: every enabled option.
    `cut_revision` (default `prosody.CUT_REVISION`) 1 is the form before the cut revision
    was in the key: no `/cut<N>`."""
    rev = (preset.model_revision or DEFAULT_REVISION)[:12]
    cut = prosody.CUT_REVISION if cut_revision is None else cut_revision
    version = preset.engine_version or PACKAGE_VERSION
    opts = prosody.enabled_options(preset.prosody)
    tags = [prosody.option_tag(name, opts[name]) for name in prosody.OPTION_ORDER if name in opts]
    tags += [prosody.option_tag(name, opts[name]) for name in sorted(opts) if name not in prosody.OPTION_ORDER]
    return f"kokoro-{version}@{rev}" + (f"/cut{cut}" if cut > 1 else "") + ("+" + ",".join(tags) if tags else "")


def python_for_worker() -> str:
    py = venv_dir() / "bin" / "python"
    if py.exists():
        return str(py)
    if importlib.util.find_spec("kokoro") is not None:
        return sys.executable
    raise EngineError(
        f"no Kokoro venv at {venv_dir()} (and `kokoro` isn't importable here). Create it with "
        f"pipeline/bin/install-kokoro.sh {venv_dir()}, or set DEMO_VIDEOS_KOKORO_VENV.")


#: Seconds to wait for the GPU server: to connect / for one beat's synthesis.
REMOTE_CONNECT_S = 3.0
REMOTE_SYNTH_S = 300.0


def remote_url() -> str | None:
    url = (os.environ.get("DEMO_VIDEOS_TTS_URL") or "").strip().rstrip("/")
    return url or None


class RemoteUnavailable(RuntimeError):
    pass


def _http_json(url: str, body: dict | None, timeout: float) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - in-cluster URL from the env
            return json.loads(r.read())
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RemoteUnavailable(f"{url}: {e}") from e


class KokoroEngine:
    name = "kokoro"

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._key: tuple | None = None
        self._stderr: deque[str] = deque(maxlen=40)
        self.info: dict = {}
        self.startup_s = 0.0
        self._remote: str | None = remote_url()  # None once it failed: CPU for the rest of this run
        self._remote_key: tuple | None = None
        self.remote_beats = 0
        self.local_beats = 0

    def _remote_ready(self, preset: "VoicePreset") -> bool:
        """Whether the GPU server answers for the preset's model (checked once per model)."""
        if not self._remote:
            return False
        key = (preset.model or DEFAULT_REPO, preset.model_revision or DEFAULT_REVISION, preset.lang)
        if self._remote_key == key:
            return True
        try:
            h = _http_json(self._remote + "/healthz", None, REMOTE_CONNECT_S)
        except RemoteUnavailable as e:
            return self._remote_off(f"not answering ({e})")
        if not h.get("ready") or (h.get("repo"), h.get("revision"), h.get("lang")) != key:
            return self._remote_off(f"serves {h.get('repo')}@{h.get('revision')} ({h.get('lang')}), not {key}")
        print(f"kokoro: synthesizing on {self._remote} ({h.get('device')}, {h.get('gpu')})", file=sys.stderr, flush=True)
        self.info = {k: h.get(k) for k in ("kokoro", "torch", "device", "gpu")}
        self._remote_key = key
        return True

    def _remote_off(self, why: str) -> bool:
        print(f"kokoro: GPU server {self._remote} {why}; synthesizing on CPU", file=sys.stderr, flush=True)
        self._remote = None
        return False

    def _synthesize_remote(self, req: dict, preset: "VoicePreset", work_dir: Path) -> SynthResult | None:
        body = {k: v for k, v in req.items() if k != "out_dir"}
        body.update(repo=preset.model or DEFAULT_REPO, revision=preset.model_revision or DEFAULT_REVISION,
                    lang=preset.lang)
        try:
            resp = _http_json(self._remote + "/synth", body, REMOTE_SYNTH_S)
        except RemoteUnavailable as e:
            self._remote_off(f"failed ({e})")
            return None
        if not resp.get("ok"):
            self._remote_off(f"failed: {str(resp.get('error'))[:500]}")
            return None
        work_dir.mkdir(parents=True, exist_ok=True)
        out = []
        for i, s in enumerate(resp["sentences"]):
            wav = work_dir / f"s{i}.wav"
            wav.write_bytes(base64.b64decode(s["wav_b64"]))
            out.append(SynthSentence(wav, int(s["samples"]), float(s["speech_start_s"]), float(s["speech_end_s"])))
        self.remote_beats += 1
        return SynthResult(sentences=out, skipped_options=list(resp.get("skipped_options") or []),
                           synth_s=float(resp.get("synth_s") or 0.0))

    def version(self, preset: "VoicePreset") -> str:
        return engine_version(preset)

    def _start(self, preset: "VoicePreset") -> subprocess.Popen:
        repo = preset.model or DEFAULT_REPO
        rev = preset.model_revision or DEFAULT_REVISION
        key = (repo, rev, preset.lang)
        if self._proc is not None and self._proc.poll() is None and self._key == key:
            return self._proc
        self.close()
        t0 = time.monotonic()
        mdir = models_dir() / repo.replace("/", "--") / rev
        cmd = [python_for_worker(), "-I", str(WORKER), "--model-dir", str(mdir), "--repo", repo,
               "--revision", rev, "--lang", preset.lang, "--threads", str(cpu_count())]
        env = dict(os.environ, PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", env=env)
        threading.Thread(target=self._drain, args=(proc,), daemon=True).start()
        self._proc, self._key = proc, key
        ready = self._read()
        if not ready.get("ready"):
            raise EngineError(f"Kokoro worker failed to start: {ready.get('error') or self._tail()}")
        self.info = ready
        self.startup_s += time.monotonic() - t0
        return proc

    def _drain(self, proc: subprocess.Popen) -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            self._stderr.append(line.rstrip())

    def _tail(self) -> str:
        return "\n".join(self._stderr)

    def _read(self) -> dict:
        assert self._proc is not None and self._proc.stdout is not None
        line = self._proc.stdout.readline()
        if not line:
            self._proc.wait()
            raise EngineError(f"Kokoro worker exited ({self._proc.returncode}):\n{self._tail()}")
        return json.loads(line)

    def synthesize(self, sentences: list[str], preset: "VoicePreset", work_dir: Path) -> SynthResult:
        req = {"voice": preset.voice, "speed": preset.speed, "sentences": sentences,
               "options": prosody.enabled_options(preset.prosody), "out_dir": str(work_dir)}
        if self._remote_ready(preset):
            res = self._synthesize_remote(req, preset, work_dir)
            if res is not None:
                return res
        proc = self._start(preset)
        self.local_beats += 1
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(req) + "\n")
        proc.stdin.flush()
        resp = self._read()
        if not resp.get("ok"):
            raise EngineError(f"Kokoro synthesis failed: {resp.get('error')}")
        return SynthResult(
            sentences=[SynthSentence(Path(s["wav"]), int(s["samples"]), float(s["speech_start_s"]),
                                     float(s["speech_end_s"])) for s in resp["sentences"]],
            skipped_options=list(resp.get("skipped_options") or []),
            synth_s=float(resp.get("synth_s") or 0.0),
        )

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
