#!/usr/bin/env bash
# GHOSTS from source, next to the crucible-development Aspire stack (deploy/README.md,
# "GHOSTS on the Aspire Stack"). The AppHost has no GHOSTS, and GHOSTS's own AppHost
# (src/apphost) brings n8n, Grafana, Baserow and more, on ports the Aspire stack uses.
#
#   deploy/ghosts/ghosts.sh build    # publish the API and build the UI from $GHOSTS_SRC
#   deploy/ghosts/ghosts.sh up       # start PostgreSQL, the API and the UI; wait for the API
#   deploy/ghosts/ghosts.sh status   # the containers, and whether the API and UI answer
#   deploy/ghosts/ghosts.sh logs     # follow the API's log
#   deploy/ghosts/ghosts.sh down     # stop and remove the containers; the database is kept
#   deploy/ghosts/ghosts.sh reset    # down, and delete the database too
#
# GHOSTS_SRC    a GHOSTS checkout (github.com/cmu-sei/GHOSTS), for build
# GHOSTS_BUILD  where build writes the API and UI (default ~/.cache/demo-videos-ghosts)
#
# build needs the .NET SDK the API targets and Node.js 22 or later. It builds on the host,
# not in GHOSTS's Dockerfiles, so a TLS-inspecting proxy that the host trusts works too.
# The UI is built from a copy of src/Ghosts.Frontend, so the checkout gets only the API's
# (gitignored) bin/ and obj/.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
export GHOSTS_BUILD=${GHOSTS_BUILD:-$HOME/.cache/demo-videos-ghosts}
# the API container runs as you, so the logs it writes under $GHOSTS_BUILD/api stay
# yours and the next build can replace them
export GHOSTS_USER="$(id -u):$(id -g)"
COMPOSE=(docker compose -f "$HERE/compose.yaml")
API=http://localhost:5010
UI=http://localhost:4222

die() { echo "ghosts.sh: $*" >&2; exit 1; }

build() {
  [ -n "${GHOSTS_SRC:-}" ] || die "set GHOSTS_SRC to a GHOSTS checkout"
  [ -f "$GHOSTS_SRC/src/Ghosts.Api/Ghosts.Api.csproj" ] || die "$GHOSTS_SRC is not a GHOSTS checkout"
  mkdir -p "$GHOSTS_BUILD"
  echo "ghosts.sh: GHOSTS $(git -C "$GHOSTS_SRC" rev-parse --short=7 HEAD 2>/dev/null || echo '(no git)')"
  rm -rf "$GHOSTS_BUILD/api"
  dotnet publish "$GHOSTS_SRC/src/Ghosts.Api/Ghosts.Api.csproj" -c Release -o "$GHOSTS_BUILD/api" -v quiet -nologo
  rsync -a --delete --exclude node_modules --exclude dist --exclude .angular \
    "$GHOSTS_SRC/src/Ghosts.Frontend/" "$GHOSTS_BUILD/ui-src/"
  (cd "$GHOSTS_BUILD/ui-src" && npm ci --no-audit --no-fund && npm run build -- --configuration production)
  rm -rf "$GHOSTS_BUILD/ui"
  cp -r "$GHOSTS_BUILD/ui-src/dist/Ghosts.Frontend/browser" "$GHOSTS_BUILD/ui"
  # the footer's UI build, as GHOSTS's UI image writes it
  printf '{"commit":"%s"}\n' "$(git -C "$GHOSTS_SRC" rev-parse --short=7 HEAD 2>/dev/null)" > "$GHOSTS_BUILD/ui/build.json"
  echo "ghosts.sh: built into $GHOSTS_BUILD"
}

wait_api() {
  for _ in $(seq 90); do
    curl -fsS -o /dev/null "$API/api/machines" 2>/dev/null && return 0
    sleep 2
  done
  "${COMPOSE[@]}" logs --tail 40 api >&2
  die "the API didn't answer on $API within 3 minutes"
}

up() {
  [ -f "$GHOSTS_BUILD/api/ghosts.api.dll" ] && [ -f "$GHOSTS_BUILD/ui/index.html" ] \
    || die "no build in $GHOSTS_BUILD: run ghosts.sh build first"
  # recreated, so they mount the folders the last build wrote: build replaces them, and a
  # running container keeps serving the folder it started with
  "${COMPOSE[@]}" up -d --force-recreate
  wait_api
  echo "ghosts.sh: GHOSTS is up: UI $UI, API $API (Swagger $API/swagger)"
}

status() {
  "${COMPOSE[@]}" ps
  for u in "$API/api/machines" "$UI/"; do
    printf '%s: %s\n' "$u" "$(curl -s -o /dev/null -w '%{http_code}' "$u" || true)"
  done
}

case "${1:-}" in
  build) build ;;
  up) up ;;
  status) status ;;
  logs) "${COMPOSE[@]}" logs -f api ;;
  down) "${COMPOSE[@]}" down ;;
  reset) "${COMPOSE[@]}" down -v ;;
  *) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
