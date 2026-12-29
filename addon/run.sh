#!/usr/bin/env bash
set -e

# The Supervisor writes the user's options here (add-on mode). In a plain
# container there is no options file, so the bridge falls back to env vars.
OPTIONS="${OPTIONS:-/data/options.json}"
SUPERVISOR_URL="${SUPERVISOR_URL:-http://supervisor}"

# Fill in the broker's login from the Supervisor, which knows the one the
# Mosquitto add-on created for other add-ons. Only for Home Assistant's own
# broker: the login must not be sent to any other host.
mqtt_from_supervisor() {
    local reply host

    case "$INTELLIVUE_MQTT_HOST" in
        "" | localhost | 127.0.0.1 | core-mosquitto) ;;
        *) return 0 ;;
    esac
    # A login set by the user wins.
    [ -z "$INTELLIVUE_MQTT_USERNAME" ] || return 0
    [ -n "$SUPERVISOR_TOKEN" ] || return 0

    if ! reply="$(curl -fsS --max-time 10 \
        -H "Authorization: Bearer $SUPERVISOR_TOKEN" \
        "$SUPERVISOR_URL/services/mqtt" | jq -ce '.data | select(.host)')"; then
        echo "no MQTT service from the Supervisor (is the Mosquitto add-on running?)" >&2
        return 0
    fi

    host="$(jq -r '.host' <<<"$reply")"
    if [ "$host" = core-mosquitto ]; then
        # An internal name; this add-on is on the host's network, where
        # Mosquitto listens on the host's port (mqtt_port).
        host=localhost
    else
        INTELLIVUE_MQTT_PORT="$(jq -r '.port // 1883' <<<"$reply")"
        if [ "$(jq -r '.ssl // false' <<<"$reply")" = true ]; then
            INTELLIVUE_MQTT_TLS=true
        fi
    fi
    INTELLIVUE_MQTT_HOST="$host"
    INTELLIVUE_MQTT_USERNAME="$(jq -r '.username // empty' <<<"$reply")"
    INTELLIVUE_MQTT_PASSWORD="$(jq -r '.password // empty' <<<"$reply")"
    echo "MQTT broker and login from the Supervisor: $host:$INTELLIVUE_MQTT_PORT"
}

if [ -f "$OPTIONS" ]; then
    export INTELLIVUE_MQTT_HOST="$(jq -r '.mqtt_host // empty' "$OPTIONS")"
    export INTELLIVUE_MQTT_PORT="$(jq -r '.mqtt_port // 1883' "$OPTIONS")"
    export INTELLIVUE_MQTT_USERNAME="$(jq -r '.mqtt_username // empty' "$OPTIONS")"
    export INTELLIVUE_MQTT_PASSWORD="$(jq -r '.mqtt_password // empty' "$OPTIONS")"
    export INTELLIVUE_MQTT_TLS="$(jq -r '.mqtt_tls // false' "$OPTIONS")"
    # A file name is relative to Home Assistant's /ssl folder.
    export INTELLIVUE_MQTT_CA_CERT="$(jq -r '.mqtt_ca_cert // empty
        | if startswith("/") or . == "" then . else "/ssl/" + . end' "$OPTIONS")"
    export INTELLIVUE_MQTT_DISCOVERY_PREFIX="$(jq -r '.discovery_prefix // "homeassistant"' "$OPTIONS")"
    # The list wins; monitor_host is the option for one monitor, up to 0.1.5.
    export INTELLIVUE_MONITORS="$(jq -c '.monitors // []' "$OPTIONS")"
    export INTELLIVUE_TAGS="$(jq -c '.tags // []' "$OPTIONS")"
    export INTELLIVUE_MONITOR_HOST="$(jq -r '.monitor_host // empty' "$OPTIONS")"
    export INTELLIVUE_MONITOR_PORT="$(jq -r '.monitor_port // 24105' "$OPTIONS")"
    export INTELLIVUE_NAMES_LANGUAGE="$(jq -r '.language // "en"' "$OPTIONS")"
    # A file name is relative to the add-on's own configuration folder.
    export INTELLIVUE_NAMES_FILE="$(jq -r '.names_file // empty
        | if startswith("/") or . == "" then . else "/config/" + . end' "$OPTIONS")"
    export INTELLIVUE_LOG_LEVEL="$(jq -r '.log_level // "info"' "$OPTIONS")"
    mqtt_from_supervisor
fi

exec intellivue-mqtt
