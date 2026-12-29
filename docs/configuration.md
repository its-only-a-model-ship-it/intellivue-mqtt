# Configuration

`intellivue-mqtt` is configured from three sources, merged with the following
precedence (highest wins):

1. **CLI flags** (`--mqtt-host`, `--monitor-host`, …)
2. **Environment variables** (`INTELLIVUE_*`)
3. **TOML file** (passed with `--config`)
4. **Built-in defaults**

## TOML file

```toml
[mqtt]
host = "192.168.30.10"
port = 1883
username = ""          # optional; empty = no authentication
password = ""          # optional
# tls = true           # the port is then usually 8883
# ca_cert = "/etc/intellivue-mqtt/ca.crt"
discovery_prefix = "homeassistant"
availability_topic = "intellivue/status"

[monitor]
# name = "Bed 1"
# host = "192.168.60.20"   # uncomment to connect directly by IP (cross-subnet)
port = 24105
bind_host = "0.0.0.0"
bind_port = 24005
timeout = 25.0
reconnect_delay = 5.0

[names]
language = "en"
# file = "/etc/intellivue-mqtt/names.toml"
```

### `[mqtt]`

| Key | Default | Meaning |
| --- | --- | --- |
| `host` | — (required) | MQTT broker hostname/IP |
| `port` | `1883` | MQTT broker port |
| `username` | — | Broker username (optional) |
| `password` | — | Broker password (optional) |
| `tls` | `false` | Encrypt the connection; the broker's certificate and host name are verified. Set `port` too, usually `8883` |
| `ca_cert` | — | CA certificate (PEM) which signed the broker's; default: the system's CAs |
| `discovery_prefix` | `homeassistant` | HA MQTT discovery prefix |
| `availability_topic` | `intellivue/status` | `online` while data from the monitor is flowing, else `offline` (also the Last Will) |

### `[monitor]`

| Key | Default | Meaning |
| --- | --- | --- |
| `name` | — | Name of the device in Home Assistant; default: `Philips M3046A` and the last six digits of its MAC address |
| `host` | — (none) | Monitor IP; when set, connect directly. When omitted, auto-discover via UDP broadcast (only on the monitor's own subnet). |
| `port` | `24105` | Monitor data port (Philips IntelliVue default) |
| `bind_host` | `0.0.0.0` | Local UDP bind address |
| `bind_port` | `24005` | Local UDP discovery port |
| `timeout` | `25.0` | Seconds any single read may block |
| `reconnect_delay` | `5.0` | Seconds to wait before reconnecting after a drop |

### `[names]`

| Key | Default | Meaning |
| --- | --- | --- |
| `language` | `en` | Language of the sensor names: `en` or `de` |
| `file` | — | TOML file with your own names |

Only the displayed names change. Topics, entity IDs and states are the same in
every language, and the alarm texts are the monitor's own. The terms are those of Philips'
manuals; the language files name the sources. Your file takes
precedence over the language and needs only the names to change. A name for a
sensor's full label is used as it is; to others the object number is added:

```toml
[sensors]
temperature_33562 = "Skin temperature"
heart_rate = "Pulse"                    # shown as "Pulse 33423"
```

For a new language, copy
[`en.toml`](../src/intellivue_mqtt/locales/en.toml) and translate the names. Use
the copy as `file`, or contribute it: put it into `src/intellivue_mqtt/locales/`
and add the language to `addon/config.yaml`.

## Environment variables

Every `[mqtt]`, `[monitor]` and `[names]` key has a matching variable, uppercased and
prefixed with `INTELLIVUE_`:

- `INTELLIVUE_MQTT_HOST`, `INTELLIVUE_MQTT_PORT`, `INTELLIVUE_MQTT_USERNAME`,
  `INTELLIVUE_MQTT_PASSWORD`, `INTELLIVUE_MQTT_TLS`, `INTELLIVUE_MQTT_CA_CERT`,
  `INTELLIVUE_MQTT_DISCOVERY_PREFIX`,
  `INTELLIVUE_MQTT_AVAILABILITY_TOPIC`
- `INTELLIVUE_MONITOR_NAME`, `INTELLIVUE_MONITOR_HOST`, `INTELLIVUE_MONITOR_PORT`, `INTELLIVUE_MONITOR_BIND_HOST`,
  `INTELLIVUE_MONITOR_BIND_PORT`, `INTELLIVUE_MONITOR_TIMEOUT`,
  `INTELLIVUE_MONITOR_RECONNECT_DELAY`
- `INTELLIVUE_NAMES_LANGUAGE`, `INTELLIVUE_NAMES_FILE`
- `INTELLIVUE_LOG_LEVEL` (default `INFO`)

Environment variables are useful in containers (see
[deployment](deployment.md)) and for keeping secrets out of config files.
