#!/usr/bin/env bash
# Renders the grayspace Helm chart into chart.yaml, once per chart bump. Source: https://github.com/cmu-sei/helm-charts charts/grayspace at 853cc9324a78
# (chart 1.0.0, appVersion 1.1.1), with values.yaml here and `helm template --skip-tests` (no
# test Pod). The chart's Secret (the site environment file) is dropped: nothing in deploy/ is a
# Secret, so kustomization.yaml makes
# it a ConfigMap from environment.sh, and the token and seed password come from the Secret
# grayspace-settings (make-secrets.sh) through the chart's existingSecret.
#
#   deploy/grayspace/render.sh [path/to/helm-charts]   (needs helm 3 and python3 with PyYAML)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PIN=853cc9324a78
charts=${1:-}
if [ -z "$charts" ]; then
  charts=$(mktemp -d)
  trap 'rm -rf "$charts"' EXIT
  git clone -q https://github.com/cmu-sei/helm-charts.git "$charts"
fi
git -C "$charts" checkout -q "$PIN"
out=$(helm template grayspace "$charts/charts/grayspace" --skip-tests -f "$HERE/values.yaml")
printf '%s\n' "$out" | python3 -c '
import sys, yaml
here, pin = sys.argv[1], sys.argv[2]
docs = [d for d in yaml.safe_load_all(sys.stdin) if d]
with open(f"{here}/chart.yaml", "w") as f:
    f.write("# Rendered by deploy/grayspace/render.sh: helm template grayspace charts/grayspace --skip-tests\n"
            f"# -f values.yaml, cmu-sei/helm-charts at {pin} (chart 1.0.0, image cmusei/grayspace:1.1.1),\n"
            "# without the chart\x27s Secret (see environment.sh). Do not edit: patch in kustomization.yaml.\n")
    f.write(yaml.safe_dump_all([d for d in docs if d["kind"] != "Secret"], sort_keys=False, width=100))
# The Secret\x27s environment file, without the placeholder token (existingSecret sets the real one)
env = next(d for d in docs if d["kind"] == "Secret")["stringData"]["environment"]
lines = [l for l in env.splitlines() if not l.startswith("export GRAYSPACE_API_TOKEN=")]
assert len(lines) == len(env.splitlines()) - 1, "no GRAYSPACE_API_TOKEN line in the environment file"
lines.insert(1, "# The chart\x27s site environment file (its Secret), from deploy/grayspace/render.sh: do not edit.\n"
                "# GRAYSPACE_API_TOKEN and GRAYSPACE_SEED_PASSWORD come from /etc/grayspace/env (Secret grayspace-settings).")
with open(f"{here}/environment.sh", "w") as f:
    f.write("\n".join(lines) + "\n")
' "$HERE" "$PIN"
echo "wrote $HERE/chart.yaml and $HERE/environment.sh"
