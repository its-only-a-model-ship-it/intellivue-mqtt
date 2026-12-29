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

[monitor]
# name = "Bed 1"
# host = "192.168.60.20"   # uncomment to connect directly by IP (cross-subnet)
port = 24105
bind_host = "0.0.0.0"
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

### `[monitor]`

| Key | Default | Meaning |
| --- | --- | --- |
| `name` | — | Name of the device in Home Assistant; default: `Philips M3046A` with its [tag](#tags) or its label, or, among [several monitors](#monitors), the end of its MAC address |
| `host` | — (none) | Monitor IP; when set, connect directly. When omitted, auto-discover via UDP broadcast (only on the monitor's own subnet). |
| `port` | `24105` | Monitor data port (Philips IntelliVue default) |
| `bind_host` | `0.0.0.0` | Local UDP bind address |
| `bind_port` | — | Local UDP port; default: `24005` for discovery, where monitors announce themselves, otherwise any free one |
| `timeout` | `25.0` | Seconds any single read may block |
| `reconnect_delay` | `5.0` | Seconds to wait before reconnecting after a drop |

### `[[monitors]]`

For several monitors, one entry each. An entry can have all settings of
`[monitor]`, which has the defaults for those it leaves out. Every one needs a
`host`:

```toml
[[monitors]]
name = "Bed 1"
host = "192.168.60.20"

[[monitors]]
name = "Bed 2"
host = "192.168.60.21"
```

In the environment, `INTELLIVUE_MONITORS` has the list as JSON:
`[{"name": "Bed 1", "host": "192.168.60.20"}, …]`. On the command line, repeat
`--monitor-host`.

### `[tags]`

Tags by which you know the monitors, e.g. from an inventory list, by MAC address:

```toml
[tags]
"00:09:fb:0d:34:8a" = "M3-07"
```

Unlike `name`, a tag belongs to the monitor, not to its IP address. The device in
Home Assistant is named, in this order, by the `name` of the monitor's settings,
the tag, the label entered at the monitor, or, if several monitors are configured,
the end of the MAC address: "Bed 1", or "Philips M3046A" with one of "M3-07",
"ICU 4" or "0D348A". A single monitor without any of these is just "Philips
M3046A". Entity IDs always have the end of the MAC address. In the environment,
`INTELLIVUE_TAGS` has the table as JSON.

### `[names]`

| Key | Default | Meaning |
| --- | --- | --- |
| `language` | `en` | Language of the sensor names: `en` or `de` |
| `file` | — | TOML file with your own names |

Only the displayed names change. Topics, entity IDs and states are the same in
every language, and the alarm texts are the monitor's own. The terms are those
of Philips' manuals; the language files name the sources. Your file takes
precedence over the language and needs only the names to change. A name for a
sensor's full label is used as it is; to others the object number is added if the
monitor has several sensors of the same kind:

```toml
[sensors]
temperature_33562 = "Skin temperature"
heart_rate = "Pulse"                    # "Pulse 33423" if there are several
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
  `INTELLIVUE_MQTT_DISCOVERY_PREFIX`
- `INTELLIVUE_MONITOR_NAME`, `INTELLIVUE_MONITOR_HOST`, `INTELLIVUE_MONITOR_PORT`,
  `INTELLIVUE_MONITOR_BIND_HOST`, `INTELLIVUE_MONITOR_BIND_PORT`, `INTELLIVUE_MONITOR_TIMEOUT`,
  `INTELLIVUE_MONITOR_RECONNECT_DELAY`; for several monitors `INTELLIVUE_MONITORS`
- `INTELLIVUE_NAMES_LANGUAGE`, `INTELLIVUE_NAMES_FILE`
- `INTELLIVUE_LOG_LEVEL` (default `INFO`)

Environment variables are useful in containers (see
[deployment](deployment.md)) and for keeping secrets out of config files.
