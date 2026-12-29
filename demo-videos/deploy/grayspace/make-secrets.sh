#!/usr/bin/env bash
# Creates the Secret GraySpace needs (deploy/grayspace/), with random values, if it doesn't exist
# yet. Nothing here is committed: the values only ever live in the namespace. Run it once
# before the first `kubectl apply -k deploy/grayspace/`.
#
#   grayspace-settings   GRAYSPACE_API_TOKEN (the service token: acts as an admin on the API) and
#                        GRAYSPACE_SEED_PASSWORD (the password of every seed user,
#                        GRAYSPACE_SEED_USERS in environment.sh: admin and builder). The chart's
#                        existingSecret: an initContainer copies each key, and the site
#                        environment file exports it under the key's name.
#
# An existing Secret is left alone, so this is safe to run again. To rotate: delete it, run this
# again, and restart deploy/grayspace (the server reads its settings at start; seed users that
# already exist keep their old password, so also delete /data/deployments/users.json or reset them).
#
# Usage: deploy/grayspace/make-secrets.sh <namespace>     (needs kubectl and openssl or python3)
#
# To read the values for the seed and the recorder (don't print them in shared logs):
#   export GRAYSPACE_API_TOKEN=$(kubectl -n <namespace> get secret grayspace-settings -o jsonpath='{.data.GRAYSPACE_API_TOKEN}' | base64 -d)
#   export GRAYSPACE_SEED_PASSWORD=$(kubectl -n <namespace> get secret grayspace-settings -o jsonpath='{.data.GRAYSPACE_SEED_PASSWORD}' | base64 -d)
set -euo pipefail

NS=${1:?usage: make-secrets.sh <namespace>}
SECRET=grayspace-settings

rand() {  # 32 alphanumeric characters
  if command -v openssl >/dev/null; then
    openssl rand -base64 64 | tr -dc 'A-Za-z0-9' | head -c 32
  else
    python3 -c 'import secrets,string; a=string.ascii_letters+string.digits; print("".join(secrets.choice(a) for _ in range(32)), end="")'
  fi
}

if kubectl -n "$NS" get secret "$SECRET" >/dev/null 2>&1; then
  echo "secret/$SECRET exists: left as it is"
else
  kubectl -n "$NS" create secret generic "$SECRET" \
    --from-literal=GRAYSPACE_API_TOKEN="gs_$(rand)" \
    --from-literal=GRAYSPACE_SEED_PASSWORD="$(rand)" >/dev/null
  kubectl -n "$NS" label secret "$SECRET" app.kubernetes.io/part-of=grayspace >/dev/null
  echo "secret/$SECRET created"
fi
