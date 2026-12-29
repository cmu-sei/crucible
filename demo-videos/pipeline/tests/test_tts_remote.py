"""The GPU narration path: kokoro_server.py's HTTP handler and KokoroEngine's client, with a
fake worker (no torch or Kokoro needed), and the fallback to the CPU worker."""

import threading
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from demo_videos.shared import load_voices
from demo_videos.tts import SynthResult, kokoro, kokoro_server

from .conftest import REPO


class FakeWorker:
    def __init__(self):
        self.requests = []

    def synth(self, req):
        self.requests.append(req)
        out = Path(req["out_dir"])
        sentences = []
        for i, text in enumerate(req["sentences"]):
            p = out / f"s{i}.wav"
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(b"\x01\x00" * (100 * (i + 1)))
            sentences.append({"wav": str(p), "samples": 100 * (i + 1), "speech_start_s": 0.0,
                              "speech_end_s": 0.004, "phonemes": text})
        return {"ok": True, "sentences": sentences, "skipped_options": [], "synth_s": 0.01}


@pytest.fixture
def preset():
    presets, _ = load_voices(REPO / "videos/_shared/voices.yaml")
    return presets["puck"]


@pytest.fixture
def server(preset):
    worker = FakeWorker()
    info = {"device": "cuda", "gpu": "Fake T4", "repo": preset.model or kokoro.DEFAULT_REPO,
            "revision": preset.model_revision or kokoro.DEFAULT_REVISION, "lang": preset.lang,
            "kokoro": "0.9.4", "torch": "x"}
    state = kokoro_server.State(worker, info, idle_s=600, first_idle_s=1800)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), kokoro_server.make_handler(state))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", worker, state
    srv.shutdown()


def _no_local(monkeypatch):
    def boom(self, preset):
        raise AssertionError("the CPU worker was started")

    monkeypatch.setattr(kokoro.KokoroEngine, "_start", boom)


def test_engine_synthesizes_on_the_server(server, preset, tmp_path, monkeypatch):
    url, worker, state = server
    monkeypatch.setenv("DEMO_VIDEOS_TTS_URL", url + "/")
    _no_local(monkeypatch)
    eng = kokoro.KokoroEngine()
    res = eng.synthesize(["One.", "Two."], preset, tmp_path / "raw")
    assert isinstance(res, SynthResult) and [s.samples for s in res.sentences] == [100, 200]
    assert res.sentences[1].wav.read_bytes()[:4] == b"RIFF" and res.sentences[1].wav.parent == tmp_path / "raw"
    req = worker.requests[0]
    assert req["voice"] == preset.voice and req["speed"] == preset.speed and req["sentences"] == ["One.", "Two."]
    assert req["out_dir"] != str(tmp_path / "raw")  # the server's own temp dir
    eng.synthesize(["Three."], preset, tmp_path / "raw2")
    assert eng.remote_beats == 2 and eng.local_beats == 0 and state.requests == 2
    assert eng.info["device"] == "cuda"


def _fake_local(monkeypatch, calls):
    def synth_local(self, sentences, preset, work_dir):
        calls.append(sentences)
        return SynthResult(sentences=[])

    # replace the CPU path (after the remote attempt) with a recorder
    orig = kokoro.KokoroEngine.synthesize

    def synthesize(self, sentences, preset, work_dir):
        if self._remote_ready(preset):
            res = self._synthesize_remote({"voice": preset.voice, "speed": preset.speed, "sentences": sentences,
                                           "options": {}, "out_dir": str(work_dir)}, preset, work_dir)
            if res is not None:
                return res
        return synth_local(self, sentences, preset, work_dir)

    monkeypatch.setattr(kokoro.KokoroEngine, "synthesize", synthesize)
    return orig


def test_engine_falls_back_to_cpu_when_the_server_is_missing(preset, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DEMO_VIDEOS_TTS_URL", "http://127.0.0.1:9")  # nothing listens there
    started = []
    monkeypatch.setattr(kokoro.KokoroEngine, "_start", lambda self, p: started.append(p) or (_ for _ in ()).throw(
        RuntimeError("cpu worker")))
    eng = kokoro.KokoroEngine()
    with pytest.raises(RuntimeError, match="cpu worker"):
        eng.synthesize(["One."], preset, tmp_path / "raw")
    assert started and eng._remote is None
    assert "synthesizing on CPU" in capsys.readouterr().err


def test_engine_falls_back_when_the_server_has_another_model(server, preset, tmp_path, monkeypatch):
    url, worker, state = server
    state.info["revision"] = "0" * 40
    monkeypatch.setenv("DEMO_VIDEOS_TTS_URL", url)
    calls = []
    _fake_local(monkeypatch, calls)
    eng = kokoro.KokoroEngine()
    eng.synthesize(["One."], preset, tmp_path / "raw")
    assert calls == [["One."]] and worker.requests == [] and eng._remote is None


def test_server_refuses_another_model_and_bad_requests(server):
    import json
    import urllib.error
    import urllib.request

    url, worker, state = server
    with urllib.request.urlopen(url + "/healthz") as r:
        h = json.loads(r.read())
    assert h["ready"] and h["device"] == "cuda" and h["requests"] == 0
    req = urllib.request.Request(url + "/synth", data=json.dumps({"repo": "x", "revision": "y", "lang": "a",
                                                                  "sentences": ["A."]}).encode())
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 409 and worker.requests == []
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(urllib.request.Request(url + "/synth", data=b"{nope"))
    assert e.value.code == 400


def test_server_idle_exit_rule():
    st = kokoro_server.State(None, {}, idle_s=10, first_idle_s=100)
    st.last -= 50
    assert not st.should_exit()  # no request yet: waits first_idle_s
    st.requests = 1
    assert st.should_exit()  # after a request: idle_s
    st.last = st.last + 45
    assert not st.should_exit()


def test_no_url_means_cpu(monkeypatch):
    monkeypatch.delenv("DEMO_VIDEOS_TTS_URL", raising=False)
    assert kokoro.remote_url() is None and kokoro.KokoroEngine()._remote is None
    monkeypatch.setenv("DEMO_VIDEOS_TTS_URL", "  ")
    assert kokoro.remote_url() is None
