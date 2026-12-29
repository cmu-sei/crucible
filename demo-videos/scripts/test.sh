#!/usr/bin/env bash
# The demo video pipeline's local checks. Run from anywhere: demo-videos/scripts/test.sh
#
# 1. the pipeline's unit tests (tests marked `media` need ffmpeg, Xvfb, Chromium or Kokoro, and
#    `live` a live Crucible stack: both skipped; run them with `uv run pytest -m media`);
# 2. `demo-videos validate --strict` over every videos/*/video.yaml (schema, beats, budgets,
#    the Revision 3 rules of pipeline/demo_videos/rules.py);
# 3. the narration style check (scripts/check_narration.py), after proving it fails on a
#    banned word;
# 4. the release markers of the committed timelines (scripts/check_markers.py), after proving
#    it fails on a draft scene;
# 5. the posters of the committed timelines are their title slides (scripts/check_posters.py);
# 6. byte-compiles every scene script, and checks the shell scripts' syntax;
# 7. parses the manifests and examples under deploy/ (kubectl kustomize for deploy/grayspace/
#    when kubectl is installed), checks that deploy/ghosts/compose.yaml publishes its ports on
#    127.0.0.1 only, and runs deploy/stack/seed-users.py --list;
# 8. terraform fmt and validate for the Caster Terraform (caster/alpine-vm, seed/caster/demo-vms)
#    when terraform is installed (validate downloads the providers; skipped when it can't).
#
# Needs uv. Takes under a minute once the venv exists.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
UV_RUN=(uv run --project pipeline --locked)
step() { printf '\n== %s\n' "$*"; }
command -v uv >/dev/null || { echo "scripts/test.sh: needs uv (https://docs.astral.sh/uv/)" >&2; exit 1; }

step "pytest (not media, not live)"
(cd pipeline && uv run --locked pytest -q -m "not media and not live")

step "demo-videos validate --strict"
"${UV_RUN[@]}" demo-videos validate --strict

step "narration style check (banned words, scripts/check_narration.py)"
bad=$(mktemp -d)
trap 'rm -rf "$bad"' EXIT
cat > "$bad/video.yaml" <<'YAML'
scenes:
  - id: s
    beats:
      - id: b
        text: >-
          This view lets planners leverage
          the feed.
YAML
if "${UV_RUN[@]}" python -I scripts/check_narration.py "$bad/video.yaml" 2>/dev/null; then
  echo "check_narration.py passed a narration with a banned word" >&2
  exit 1
fi
"${UV_RUN[@]}" python -I scripts/check_narration.py

step "release markers of the committed timelines (scripts/check_markers.py)"
cat > "$bad/timeline.json" <<'JSON'
{"released": false, "scenes": [{"scene": "s", "kind": "app", "cut_from": {"draft": true}}]}
JSON
if "${UV_RUN[@]}" python -I scripts/check_markers.py "$bad/timeline.json" >/dev/null 2>&1; then
  echo "check_markers.py passed a timeline with a draft scene" >&2
  exit 1
fi
"${UV_RUN[@]}" python -I scripts/check_markers.py

step "posters of the committed timelines (scripts/check_posters.py)"
"${UV_RUN[@]}" python -I scripts/check_posters.py

step "py_compile scene scripts, shell syntax"
mapfile -t scripts < <(find videos -path '*/scenes/*.py' -type f | sort)
PYTHONPYCACHEPREFIX=$bad/pycache "${UV_RUN[@]}" python -m py_compile "${scripts[@]}" deploy/stack/seed-users.py
echo "${#scripts[@]} scene script(s) compile"
for f in pipeline/bin/*.sh scripts/*.sh deploy/grayspace/*.sh deploy/ghosts/*.sh; do bash -n "$f"; done
echo "shell scripts parse"

step "deploy/: manifests and examples"
"${UV_RUN[@]}" python -I - <<'PY'
import sys
from pathlib import Path

import yaml

sys.path.insert(0, "pipeline")
from demo_videos import stack, stackmerge

for p in sorted(Path("deploy").rglob("*.yaml")):
    docs = [d for d in yaml.safe_load_all(p.read_text(encoding="utf-8")) if d is not None]
    for d in docs:
        if isinstance(d, dict) and "kind" in d:
            assert "namespace" not in (d.get("metadata") or {}), f"{p}: no fixed namespace"
    print(f"{p}: {len(docs)} document(s)")
cfg = stack.load("deploy/stack/stack.example.yaml")
stackmerge.check_fragment(yaml.safe_load(Path("deploy/stack/grayspace.example.yaml").read_text()), "grayspace")
print(f"stack.example.yaml: {len(cfg.apps)} apps; grayspace.example.yaml is a valid fragment")
# GHOSTS runs without sign-in (every caller is an administrator), and its UI's nginx forwards
# /api to the API: every port it publishes must be on 127.0.0.1 only
compose = yaml.safe_load(Path("deploy/ghosts/compose.yaml").read_text(encoding="utf-8"))
for name, svc in compose["services"].items():
    for port in svc.get("ports") or []:
        # long syntax {host_ip: ...}, or short "HOST_IP:HOST_PORT:CONTAINER_PORT"
        short = str(port).split(":")
        host_ip = port.get("host_ip") if isinstance(port, dict) else (short[0] if len(short) == 3 else None)
        assert host_ip == "127.0.0.1", f"deploy/ghosts/compose.yaml: {name} publishes {port} beyond 127.0.0.1"
print("deploy/ghosts/compose.yaml publishes only on 127.0.0.1")
# GHOSTS's own demo data (machines on military sites, NPCs listing real brands) must never load
# into the videos' GHOSTS: the seed leaves objects that aren't its own alone
api_env = compose["services"]["api"].get("environment") or {}
assert str(api_env.get("ApplicationSettings__SeedDemoData")).lower() == "false", \
    "deploy/ghosts/compose.yaml: the api needs ApplicationSettings__SeedDemoData: \"false\""
print("deploy/ghosts/compose.yaml loads no GHOSTS demo data")
PY
if command -v kubectl >/dev/null; then
  kubectl kustomize deploy/grayspace >/dev/null && echo "deploy/grayspace builds"
else
  echo "kubectl not installed: kustomize build of deploy/grayspace skipped"
fi
"${UV_RUN[@]}" python -I deploy/stack/seed-users.py --list >/dev/null && echo "seed-users.py --list works"

step "Caster Terraform (terraform fmt, validate)"
if command -v terraform >/dev/null; then
  export CHECKPOINT_DISABLE=1 TF_IN_AUTOMATION=1
  for d in caster/alpine-vm seed/caster/demo-vms; do
    terraform fmt -check -diff -recursive "$d"
    tfdata=$(mktemp -d)
    # validate needs the providers from registry.terraform.io; without access, only fmt runs
    if TF_DATA_DIR="$tfdata" terraform -chdir="$d" init -backend=false -input=false -no-color >"$tfdata.log" 2>&1; then
      TF_DATA_DIR="$tfdata" terraform -chdir="$d" validate -no-color
    else
      echo "$d: terraform init failed (no registry access?): validate skipped; fmt passed"
    fi
    rm -rf "$tfdata" "$tfdata.log" "$d/.terraform.lock.hcl"
  done
else
  echo "terraform not installed: skipped"
fi

step "scripts/test.sh: all checks passed"
