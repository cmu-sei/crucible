"""Kokoro over HTTP on a GPU: an optional narration engine, off the machine that renders.

Started by `pipeline/bin/tts-gpu-start.sh`, on any Linux host with an NVIDIA GPU or in the
short-lived Kubernetes Job of `deploy/jobs/tts-gpu.yaml`, with a CUDA Kokoro venv. It loads the pipeline's own
worker (kokoro_worker.py, `device=cuda`), so the phonemes, chunking, cuts and prosody hooks
are the same code as on CPU. `demo_videos.tts.kokoro.KokoroEngine` uses it when
$DEMO_VIDEOS_TTS_URL is set and it answers; otherwise it synthesizes on CPU as before.

    GET  /healthz  -> {"ready": true, "device": "cuda", "gpu": "Tesla T4", "repo": ..., "revision": ...}
    POST /synth    {"voice", "speed", "sentences", "options", "repo", "revision", "lang"}
                -> the worker's answer, each sentence with "wav_b64" (the s<i>.wav bytes)

A request for another model (repo, revision or lang) gets 409, and the client falls back to
CPU. The server exits when it has been idle for --idle-s after its last request (or
--first-idle-s before the first one), so a Job never holds the GPU while nothing renders.
"""

from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _load_worker():
    spec = importlib.util.spec_from_file_location("_wt_kokoro_worker", Path(__file__).with_name("kokoro_worker.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class State:
    def __init__(self, worker, info: dict, idle_s: float, first_idle_s: float):
        self.worker = worker
        self.info = info
        self.lock = threading.Lock()  # one synthesis at a time on the GPU
        self.idle_s, self.first_idle_s = idle_s, first_idle_s
        self.started = self.last = time.monotonic()
        self.requests = 0

    def idle_for(self) -> float:
        return time.monotonic() - self.last

    def should_exit(self) -> bool:
        return self.idle_for() > (self.idle_s if self.requests else self.first_idle_s)


def make_handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # one line per request on stderr
            sys.stderr.write("kokoro server: " + (fmt % args) + "\n")

        def _send(self, code: int, doc: dict) -> None:
            body = json.dumps(doc).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/healthz":
                self._send(200, {"ready": True, **state.info, "requests": state.requests,
                                 "idle_s": round(state.idle_for(), 1)})
            else:
                self._send(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            if self.path != "/synth":
                self._send(404, {"ok": False, "error": "not found"})
                return
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            except ValueError as e:
                self._send(400, {"ok": False, "error": f"bad JSON: {e}"})
                return
            want = (req.get("repo"), req.get("revision"), req.get("lang"))
            have = (state.info["repo"], state.info["revision"], state.info["lang"])
            if want != have:
                self._send(409, {"ok": False, "error": f"this server has {have}, not {want}"})
                return
            state.last = time.monotonic()
            with state.lock, tempfile.TemporaryDirectory(prefix="kokoro-") as tmp:
                try:
                    resp = state.worker.synth({**req, "out_dir": tmp})
                    for s in resp["sentences"]:
                        s["wav_b64"] = base64.b64encode(Path(s.pop("wav")).read_bytes()).decode()
                    code = 200
                except Exception as e:  # noqa: BLE001
                    import traceback

                    resp, code = {"ok": False, "error": f"{e}\n{traceback.format_exc()}"}, 500
                state.requests += 1
                state.last = time.monotonic()
            self._send(code, resp)

    return Handler


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--repo", default="hexgrad/Kokoro-82M")
    ap.add_argument("--revision", required=True)
    ap.add_argument("--lang", default="a")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--idle-s", type=float, default=600, help="exit this long after the last request")
    ap.add_argument("--first-idle-s", type=float, default=1800, help="exit this long after start without a request")
    args = ap.parse_args(argv)

    import kokoro
    import torch

    kw = _load_worker()
    t0 = time.monotonic()
    worker = kw.Worker(Path(args.model_dir), args.repo, args.revision, args.lang, args.threads, args.device)
    gpu = torch.cuda.get_device_name(0) if worker.device.type == "cuda" else None
    info = {"device": str(worker.device), "gpu": gpu, "repo": args.repo, "revision": args.revision,
            "lang": args.lang, "kokoro": kokoro.__version__, "torch": torch.__version__}
    state = State(worker, info, args.idle_s, args.first_idle_s)
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), make_handler(state))
    print(f"kokoro server: ready on :{args.port} in {time.monotonic() - t0:.1f} s: {json.dumps(info)}", flush=True)

    def reaper():
        while not state.should_exit():
            time.sleep(5)
        print(f"kokoro server: idle for {state.idle_for():.0f} s after {state.requests} request(s); exiting",
              flush=True)
        srv.shutdown()

    threading.Thread(target=reaper, daemon=True).start()
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
