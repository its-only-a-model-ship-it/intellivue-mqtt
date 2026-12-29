# IntelliVue MQTT

Bridges a **Philips IntelliVue patient monitor** (tested with the M3046A / M3 /
M4) to **MQTT** for Home Assistant. Each monitor appears automatically as a
"Philips M3046A" device with its sensors via MQTT discovery.

## Prerequisites

1. The monitor must have an IP address. It speaks **BOOTP, not DHCP**, so most
   DHCP servers ignore it — add a **"Fixed IP Address" reservation** for its
   MAC in your DHCP server (verified working on UniFi).
2. The add-on must be able to reach the monitor over **UDP port 24105**. When
   the monitor is on a different subnet than Home Assistant, set
   its IP address in **`monitors`** (direct-connect). Leave that empty only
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
- **`monitors`** — the monitors to connect to. `host` is the monitor's IP address;
  `name`, the name of the device in Home Assistant, and `port` are optional:

  ```yaml
  monitors:
    - host: 192.168.60.20
      name: Bed 1
    - host: 192.168.60.21
      name: Bed 2
  ```

  Empty: discover one monitor by broadcast, on Home Assistant's own subnet.
- **`tags`** — your tags for the monitors, by MAC address:

  ```yaml
  tags:
    - mac: "00:09:fb:0d:34:8a"
      tag: M3-07
  ```

  A device without a `name` is named by its tag, else by the label entered at the
  monitor, else, if there are several monitors, by the end of its MAC address.
- **`monitor_host`** / **`monitor_port`** — for one monitor, from before 0.2.0; not
  used if `monitors` is set.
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
