# IntelliVue MQTT

Bridges a **Philips IntelliVue patient monitor** (tested with the M3046A / M3 /
M4) to **MQTT** for Home Assistant. Sensors appear automatically as a single
"Philips M3046A" device via MQTT discovery.

## Prerequisites

1. The monitor must have an IP address. It speaks **BOOTP, not DHCP**, so most
   DHCP servers ignore it — add a **"Fixed IP Address" reservation** for its
   MAC in your DHCP server (verified working on UniFi).
2. The add-on must be able to reach the monitor over **UDP port 24105**. When
   the monitor is on a different subnet than Home Assistant, set
   **`monitor_host`** to the monitor's IP (direct-connect). Leave it empty only
   if the monitor is on the same subnet as Home Assistant (broadcast discovery).
3. Home Assistant's **MQTT integration** with **discovery enabled** (default).

## Configuration

- **`mqtt_host`** — leave it empty for the Mosquitto add-on: broker and login
  then come from Home Assistant. Set it only for another broker.
- **`mqtt_port`** — broker port (default `1883`). For the Mosquitto add-on, its
  port on the host.
- **`mqtt_username` / `mqtt_password`** — only for another broker, or to use a login of
  your own with the Mosquitto add-on.
- **`mqtt_tls`** — encrypt the connection to another broker. Set `mqtt_port` too,
  usually `8883`. Not needed for the Mosquitto add-on: that connection doesn't
  leave the machine.
- **`mqtt_ca_cert`** — CA certificate for a broker with a private CA: a file in
  Home Assistant's `/ssl` folder, e.g. `ca.crt`.
- **`discovery_prefix`** — HA MQTT discovery prefix (default `homeassistant`).
- **`monitor_name`** — name of the device in Home Assistant, e.g. `Bed 1`.
- **`monitor_host`** — monitor IP for direct-connect (empty = broadcast discovery).
- **`monitor_port`** — monitor data port (default `24105`).
- **`language`** — language of the sensor names, `en` or `de`. Entity IDs and
  states don't change with it; the alarm texts are the monitor's own.
- **`names_file`** — your own sensor names, e.g. `names.toml` in the add-on's
  configuration folder (`/addon_configs/…_intellivue-mqtt/`):

  ```toml
  [sensors]
  temperature_33562 = "Skin temperature"
  ```

- **`log_level`** — `debug`, `info`, `warning`, or `error`.

The add-on uses **host networking** so it can bind UDP and reach the monitor.

## Notes

- This project is a research/automation tool — it is **not** a medical device
  and must not be used for clinical decision-making.
- 64-bit Home Assistant OS (`aarch64`) is recommended; 32-bit (`armv7`) may
  fail to build `numpy` from source.
