#!/usr/bin/env bash
# Installs what the recorder needs at runtime, on Ubuntu 24.04 (or Debian) with Python 3.12,
# for example the Playwright image mcr.microsoft.com/playwright/python:v1.65.2-noble.
# Run it as root for the apt packages (or install them yourself and set SKIP_APT=1).
#
#   pipeline/bin/install-runtime.sh            # apt tools + uv + the pipeline venv + Chromium
#
# - apt: xvfb openbox xdotool ffmpeg (plus x11-xserver-utils for xsetroot, fonts, and
#   python3.12-venv, which install-kokoro.sh needs and the image lacks);
# - uv (pinned, checksum-verified), then `uv sync --extra record` for the pipeline's venv;
# - Playwright's Chromium for the pinned Playwright (already in the image under
#   /ms-playwright when the versions match, so normally nothing is downloaded).
#
# Environment:
#   DEMO_VIDEOS_VENV       the venv directory (default: pipeline/.venv)
#   UV_CACHE_DIR           uv's cache (default: uv's own)
#   PLAYWRIGHT_BROWSERS_PATH  where Chromium lives (the image sets /ms-playwright)
#   SKIP_APT=1             skip apt (tools already installed)
#
# Idempotent: re-running skips what is installed. apt (and Chromium's system libraries) need
# root: as another user it uses sudo when it can.
set -euo pipefail

HERE=$(cd "$(dirname "$0")/.." && pwd)   # pipeline/
UV_VERSION=0.13.7
UV_SHA256=c5221ff41b7892bfc223543883600125f6a47fe845093e0f5bdff4f359196d83   # same pin as tts-gpu-start.sh

log() { printf '[install-runtime] %s\n' "$*"; }
SUDO=()
if [ "$(id -u)" != 0 ] && command -v sudo >/dev/null; then SUDO=(sudo); fi

# --- apt --------------------------------------------------------------------------------
APT_PKGS=(xvfb openbox xdotool ffmpeg x11-xserver-utils python3.12-venv fonts-dejavu-core fonts-liberation2 fonts-noto-color-emoji)
if [ "${SKIP_APT:-0}" != 1 ]; then
  missing=()
  for p in "${APT_PKGS[@]}"; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || missing+=("$p")
  done
  if [ "${#missing[@]}" -gt 0 ]; then
    log "apt install ${missing[*]}"
    "${SUDO[@]}" env DEBIAN_FRONTEND=noninteractive apt-get update -qq
    "${SUDO[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${missing[@]}" >/dev/null
  else
    log "apt packages present"
  fi
fi
for t in Xvfb openbox xdotool ffmpeg ffprobe; do
  command -v "$t" >/dev/null || { echo "install-runtime: $t is missing" >&2; exit 1; }
done

# --- uv ---------------------------------------------------------------------------------
# An existing uv is used as it is; without one, the pinned version goes to /usr/local/bin (as
# root) or ~/.local/bin.
if ! command -v uv >/dev/null; then
  log "install uv $UV_VERSION"
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/uv.tar.gz" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
  echo "$UV_SHA256  $tmp/uv.tar.gz" | sha256sum -c --quiet -
  tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
  if [ "$(id -u)" = 0 ]; then bindir=/usr/local/bin; else bindir=$HOME/.local/bin; mkdir -p "$bindir"; fi
  install -m 0755 "$tmp/uv-x86_64-unknown-linux-gnu/uv" "$bindir/uv"
  rm -rf "$tmp"
  export PATH="$bindir:$PATH"
fi

# --- the pipeline venv ------------------------------------------------------------------
if [ -n "${DEMO_VIDEOS_VENV:-}" ]; then
  export UV_PROJECT_ENVIRONMENT="$DEMO_VIDEOS_VENV"
fi
export UV_PYTHON_DOWNLOADS=${UV_PYTHON_DOWNLOADS:-never}   # the system's Python 3.12
log "uv sync (extra: record)"
uv sync --project "$HERE" --locked --extra record --quiet

# --- Chromium ---------------------------------------------------------------------------
log "playwright install chromium"
uv run --project "$HERE" --locked --extra record --no-sync playwright install chromium >/dev/null
if [ "${SKIP_APT:-0}" != 1 ]; then
  # Chromium's own system libraries (already there on the Playwright image)
  pw=$(uv run --project "$HERE" --no-sync python -c 'import shutil; print(shutil.which("playwright"))')
  "${SUDO[@]}" "$pw" install-deps chromium >/dev/null
fi
exe=$(uv run --project "$HERE" --no-sync python -c \
  "from playwright.sync_api import sync_playwright as s; p=s().start(); print(p.chromium.executable_path); p.stop()")
[ -x "$exe" ] || { echo "install-runtime: Chromium not found at $exe" >&2; exit 1; }
log "ready: $(ffmpeg -version | head -1 | cut -d' ' -f1-3), $("$exe" --version 2>/dev/null || echo chromium)"
