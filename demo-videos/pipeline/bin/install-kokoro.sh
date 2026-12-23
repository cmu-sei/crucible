#!/usr/bin/env bash
# Create (or update) the Kokoro venv that demo_videos.tts.kokoro runs its worker with.
#
#   pipeline/bin/install-kokoro.sh [VENV_DIR]
#
# VENV_DIR defaults to $DEMO_VIDEOS_KOKORO_VENV, else $DEMO_VIDEOS_CACHE/kokoro-venv, else
# ~/.cache/demo-videos/kokoro-venv. A no-op after the first run: the venv is reinstalled only
# when the pinned requirements change. CPU torch only: the default path needs no GPU (the
# optional GPU server installs its own CUDA venv: pipeline/bin/tts-gpu-start.sh).
# Needs python3.12 (with venv) and network access; ffmpeg is needed at narration time.
# The weights (hexgrad/Kokoro-82M at the revision in voices.yaml) are downloaded by the
# worker on first use into $DEMO_VIDEOS_KOKORO_MODELS (default $DEMO_VIDEOS_CACHE/models).
set -euo pipefail

HERE=$(cd "$(dirname "$0")/.." && pwd)
REQ="$HERE/demo_videos/tts/kokoro-requirements.txt"
CON="$HERE/demo_videos/tts/kokoro-constraints.txt"
CACHE=${DEMO_VIDEOS_CACHE:-$HOME/.cache/demo-videos}
VENV=${1:-${DEMO_VIDEOS_KOKORO_VENV:-$CACHE/kokoro-venv}}
PY=${PYTHON:-python3.12}
command -v "$PY" >/dev/null || PY=python3

stamp=$(cat "$REQ" "$CON" | sha256sum | cut -c1-16)
if [ -x "$VENV/bin/python" ] && [ "$(cat "$VENV/.demo-videos-stamp" 2>/dev/null)" = "$stamp" ]; then
  echo "install-kokoro: $VENV is up to date ($stamp)"
  exit 0
fi

echo "install-kokoro: installing into $VENV"
# The stamp is written last, so an interrupted install is redone on the next run.
rm -rf "$VENV"
"$PY" -m venv "$VENV"
export PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1
"$VENV/bin/pip" install -q -r "$REQ" -c "$CON"
"$VENV/bin/python" -I -c 'import kokoro, misaki.en, spacy, torch, en_core_web_sm; print("install-kokoro: kokoro", kokoro.__version__, "torch", torch.__version__)'
echo "$stamp" > "$VENV/.demo-videos-stamp"
echo "install-kokoro: done"
