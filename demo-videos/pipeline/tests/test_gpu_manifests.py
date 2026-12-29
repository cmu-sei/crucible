"""The optional GPU narration Job (deploy/jobs/tts-gpu.yaml, tts-service.yaml): a GPU only in
that short-lived Job, which clones the public repo with no token; the default path never
needs it (CPU Kokoro, libx264, Chromium without GPU)."""

from pathlib import Path

import yaml

from demo_videos import assemble, browser, capture
from demo_videos.tts import kokoro

from .conftest import REPO


def _load(rel):
    return [d for d in yaml.safe_load_all((REPO / rel).read_text()) if d]


def test_tts_job_holds_a_gpu_only_while_it_runs():
    (job,) = _load("deploy/jobs/tts-gpu.yaml")
    assert job["kind"] == "Job" and job["metadata"]["name"] == "demo-videos-tts-gpu"
    assert "namespace" not in job["metadata"]
    spec = job["spec"]
    assert spec["ttlSecondsAfterFinished"] <= 600 and spec["activeDeadlineSeconds"] <= 4 * 3600
    assert 1 <= spec["backoffLimit"] <= 5
    pod = spec["template"]["spec"]
    assert {"key": "nvidia.com/gpu", "operator": "Exists", "effect": "NoSchedule"} in pod["tolerations"]
    (c,) = pod["containers"]
    assert c["resources"]["limits"]["nvidia.com/gpu"] == 1
    assert "/src/repo/demo-videos/pipeline/bin/tts-gpu-start.sh" in c["command"]
    env = {e["name"]: e["value"] for e in c["env"]}
    assert env["DEMO_VIDEOS_ROOT"] == "/src/repo/demo-videos"
    assert 0 < float(env["TTS_IDLE_S"]) <= 1800 and 0 < float(env["TTS_FIRST_IDLE_S"]) <= 3600
    assert pod["automountServiceAccountToken"] is False
    # no Secret anywhere: the repo is public
    assert not any("secret" in v for v in pod.get("volumes", []))
    (clone,) = pod["initContainers"]
    clone_env = {e["name"]: e["value"] for e in clone["env"]}
    assert clone_env["REPO_URL"].startswith("https://github.com/")
    assert "while" in clone["args"][0] and "sleep" in clone["args"][0]
    # the Service selects the Job's pods
    (svc,) = _load("deploy/jobs/tts-service.yaml")
    labels = spec["template"]["metadata"]["labels"]
    assert all(labels.get(k) == v for k, v in svc["spec"]["selector"].items())
    assert svc["spec"]["ports"][0]["targetPort"] == "http"
    assert (REPO / "pipeline/bin/tts-gpu-start.sh").stat().st_mode & 0o111


def test_the_default_path_is_cpu_only(monkeypatch):
    monkeypatch.delenv("DEMO_VIDEOS_TTS_URL", raising=False)
    assert kokoro.remote_url() is None  # narration on the CPU worker unless the URL is set
    req = (REPO / "pipeline/demo_videos/tts/kokoro-requirements.txt").read_text()
    assert "download.pytorch.org/whl/cpu" in req and "+cpu" in req
    assert "libx264" in assemble.VIDEO_ENCODE
    assert "libx264" in capture.ffmpeg_argv(":99", Path("/tmp/x.mkv"), Path("/tmp/p.txt"))
    assert "--disable-gpu" in browser.BASE_FLAGS
    for mod in (assemble, capture):
        src = (REPO / "pipeline/demo_videos" / f"{mod.__name__.split('.')[-1]}.py").read_text()
        assert "nvenc" not in src and "cuda" not in src
