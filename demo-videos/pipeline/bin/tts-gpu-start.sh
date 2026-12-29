#!/usr/bin/env bash
# Optional: the GPU narration server. Runs on a Linux host with an NVIDIA GPU (and its driver),
# or as the Kubernetes Job in deploy/jobs/tts-gpu.yaml. Nothing in the default, CPU-only
# pipeline needs it: point a render at it with DEMO_VIDEOS_TTS_URL=http://<host>:8080, and the
# narrator synthesizes there while it answers, and on CPU otherwise.
#
#   pipeline/bin/tts-gpu-start.sh          # from a checkout; DEMO_VIDEOS_ROOT defaults to it
#
# 1. installs (into $TTS_WORK) uv if it isn't on PATH, Python 3.12 and a CUDA Kokoro venv: the
#    pins of pipeline/demo_videos/tts/kokoro-requirements.txt and -constraints.txt, with torch
#    from the CUDA index ($TTS_TORCH_INDEX, default cu126) instead of the CPU one (same version);
# 2. starts pipeline/demo_videos/tts/kokoro_server.py for the model of the puck preset
#    (videos/_shared/voices.yaml) on port $TTS_PORT (8080).
# The server exits after $TTS_IDLE_S without requests ($TTS_FIRST_IDLE_S before the first), so
# a Job ends and frees the GPU; set both high on a host of your own.
set -euo pipefail
ROOT=${DEMO_VIDEOS_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}
WORK=${TTS_WORK:-${DEMO_VIDEOS_CACHE:-$HOME/.cache/demo-videos}/tts-gpu}
INDEX=${TTS_TORCH_INDEX:-cu126}
PORT=${TTS_PORT:-8080}
UV_VERSION=0.13.7
UV_SHA256=c5221ff41b7892bfc223543883600125f6a47fe845093e0f5bdff4f359196d83  # same pin as install-runtime.sh
cd "$ROOT"
mkdir -p "$WORK"
t() { date -u +%FT%TZ; }
echo "tts-gpu: start $(t), commit $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo '?')"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true

if ! command -v uv >/dev/null; then
  if ! command -v curl >/dev/null && [ "$(id -u)" = 0 ]; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates curl >/dev/null
  fi
  curl -fsSL -o "$WORK/uv.tgz" "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
  echo "$UV_SHA256  $WORK/uv.tgz" | sha256sum -c --quiet -
  tar -xzf "$WORK/uv.tgz" -C "$WORK"
  export PATH="$WORK/uv-x86_64-unknown-linux-gnu:$PATH"
fi
export UV_PYTHON_DOWNLOADS=automatic UV_CACHE_DIR="${UV_CACHE_DIR:-$WORK/uv-cache}"
uv python install -q 3.12
PY=$(uv python find 3.12)

REQ=pipeline/demo_videos/tts/kokoro-requirements.txt
CON=pipeline/demo_videos/tts/kokoro-constraints.txt
sed "s#/whl/cpu#/whl/$INDEX#; s#^torch==\(.*\)+cpu#torch==\1#" "$REQ" > "$WORK/req-gpu.txt"
grep -v -E '^(torch|nvidia-|triton)' "$CON" > "$WORK/con-gpu.txt"
VENV="$WORK/kokoro-gpu"
stamp=$(cat "$WORK/req-gpu.txt" "$WORK/con-gpu.txt" | sha256sum | cut -c1-16)
if [ "$(cat "$VENV/.demo-videos-stamp" 2>/dev/null)" != "$stamp" ]; then
  rm -rf "$VENV"
  "$PY" -m venv "$VENV"
  "$VENV/bin/pip" install -q --disable-pip-version-check -r "$WORK/req-gpu.txt" -c "$WORK/con-gpu.txt"
  echo "$stamp" > "$VENV/.demo-videos-stamp"
fi
"$VENV/bin/python" -I -c 'import torch, kokoro; assert torch.cuda.is_available(), "no CUDA"; print("tts-gpu: kokoro", kokoro.__version__, "torch", torch.__version__, torch.cuda.get_device_name(0))'

# the puck preset's model (every preset uses the same one today)
read -r REPO REV LANG_CODE < <("$VENV/bin/python" -I -c '
import sys, yaml
p = yaml.safe_load(open(sys.argv[1]))["presets"]["puck"]
print(p.get("model") or "hexgrad/Kokoro-82M", p["model_revision"], p.get("lang") or "a")' videos/_shared/voices.yaml)
MODELS="$WORK/models/${REPO//\//--}/$REV"
echo "tts-gpu: installed $(t); serving $REPO@${REV:0:12} lang $LANG_CODE on port $PORT"
export HF_HOME="$WORK/hf" PYTHONUNBUFFERED=1 TOKENIZERS_PARALLELISM=false
exec "$VENV/bin/python" -I pipeline/demo_videos/tts/kokoro_server.py --model-dir "$MODELS" --repo "$REPO" \
  --revision "$REV" --lang "$LANG_CODE" --device cuda --port "$PORT" \
  --idle-s "${TTS_IDLE_S:-900}" --first-idle-s "${TTS_FIRST_IDLE_S:-1800}"
