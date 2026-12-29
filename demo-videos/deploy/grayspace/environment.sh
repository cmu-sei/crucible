#!/bin/bash
# The chart's site environment file (its Secret), from deploy/grayspace/render.sh: do not edit.
# GRAYSPACE_API_TOKEN and GRAYSPACE_SEED_PASSWORD come from /etc/grayspace/env (Secret grayspace-settings).
# Written by the grayspace Helm chart from its values (env, platformSeed, existingSecret).
# GraySpace's container/environment.template describes each setting.
export GRAYSPACE_AUTH_PROVIDERS='local'
export GRAYSPACE_BOOTSTRAP_DEPLOYMENTS='net1'
export GRAYSPACE_SEED_USERS='admin:admin,builder:builder'
export GRAYSPACE_SIMULATE='true'
export GRAYSPACE_SIMULATE_STATE_FILE='/simulation/stopped.json'
export GRAYSPACE_SIMULATE_TFVARS='/opt/grayspace/tests/golden/tfvars-full.json'
export PROMETHEUS_URL='http://localhost:9090'
export STATE_POLL_INTERVAL='5'
# existingSecret's keys, each a variable, over the values above (copied at the pod's start)
for _grayspace_f in /etc/grayspace/env/*; do
    _grayspace_name=${_grayspace_f##*/}
    case $_grayspace_name in
        ''|[0-9]*|*[!A-Za-z0-9_]*) continue ;;
    esac
    [ -f "$_grayspace_f" ] && export "$_grayspace_name=$(cat "$_grayspace_f")"
done
unset _grayspace_f _grayspace_name
