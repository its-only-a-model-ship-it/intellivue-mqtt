#!/usr/bin/env bash
set -e

# The Supervisor writes the user's options here (add-on mode). In a plain
# container there is no options file, so the bridge falls back to env vars.
OPTIONS=/data/options.json

if [ -f "$OPTIONS" ]; then
    export INTELLIVUE_MQTT_HOST="$(jq -r '.mqtt_host // empty' "$OPTIONS")"
    export INTELLIVUE_MQTT_PORT="$(jq -r '.mqtt_port // 1883' "$OPTIONS")"
    export INTELLIVUE_MQTT_USERNAME="$(jq -r '.mqtt_username // empty' "$OPTIONS")"
    export INTELLIVUE_MQTT_PASSWORD="$(jq -r '.mqtt_password // empty' "$OPTIONS")"
    export INTELLIVUE_MQTT_DISCOVERY_PREFIX="$(jq -r '.discovery_prefix // "homeassistant"' "$OPTIONS")"
    export INTELLIVUE_MONITOR_HOST="$(jq -r '.monitor_host // empty' "$OPTIONS")"
    export INTELLIVUE_MONITOR_PORT="$(jq -r '.monitor_port // 24105' "$OPTIONS")"
    export INTELLIVUE_LOG_LEVEL="$(jq -r '.log_level // "info"' "$OPTIONS")"
fi

exec intellivue-mqtt
