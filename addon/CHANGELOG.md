# Changelog

## 0.2.1 (2026-12-29)

- Shorter names: a reading has the object number in its displayed name only if the
  monitor has several sensors of the same kind ("Temperature", not "Temperature
  33562"), and a device has the end of its MAC address only if several monitors are
  configured. Entity IDs and MQTT topics stay the same.
- A dashboard for Home Assistant, with the alarms, current values and history of a
  monitor: see "Dashboard" in the
  [guide](https://github.com/its-only-a-model-ship-it/intellivue-mqtt/blob/main/docs/home-assistant.md#dashboard).

## 0.2.0 (2026-12-29)

- A sensor without a valid reading (e.g. a lead that came off) becomes
  `unknown`. Home Assistant kept showing the last valid value before.
  Other MQTT consumers: the payload is now `None`, not empty.
- The sensors become `unavailable` when the connection to the monitor is lost,
  and when the bridge is stopped. The topic is now
  `intellivue/<MAC address>/status`, one for each monitor; the setting
  `availability_topic` is gone.
- Stopping the add-on ends the session with the monitor properly, instead of
  being killed after 10 s.
- Alarms appear in Home Assistant: `patient_alarms` and `technical_alarms` list
  all active alarms and clear when they end, `alarm_state` tells whether alarms
  are suspended or silenced at the monitor. They replace the topic `alarm`, which held
  one alarm only and was never cleared.
- **Entities are renamed:** the name of every reading now ends with the monitor's
  object number, e.g. `temperature_33562`, so that two sensors of the same type
  no longer share one entity. The old entities are removed from Home Assistant;
  adapt dashboards and automations. The MQTT topics change the same way.
- A sensor code or unit unknown to the protocol library no longer interrupts
  the data.
- A monitor switched off and on again on the bridge's own subnet is noticed.
- Sensors have attributes (e.g. why a reading isn't valid; source, code and
  priority of each alarm), icons, long-term statistics and, for temperatures,
  the unit conversion of Home Assistant.
- Several monitors: `monitors` lists their addresses and names. Your
  `monitor_host` still works for one.
- `tags` names monitors by MAC address, e.g. from an inventory list. Without a tag,
  the label entered at the monitor is used.
- Entity IDs contain the end of the monitor's MAC address, so that monitors can
  be told apart.
- Sensor names in English or German (`language`), with the terms of Philips'
  manuals, or your own (`names_file`).
  Entity IDs don't depend on the names (Home Assistant 2025.10 or later).
- Optional TLS for a broker on another machine: `mqtt_tls` and `mqtt_ca_cert`.
- Invalid settings are reported with a clear message.

## 0.1.5 (2026-12-29)

- Drop the pre-built image and build locally again: Home Assistant did not
  detect the pre-built releases, and the GHCR packaging added friction for no
  benefit on a single-machine setup.

## 0.1.4 (2026-12-29)

- Detect a powered-off monitor using the monitor's own keep-alive timeout
  (~130 s) rather than a fixed 30 s window, which would have tripped on this
  monitor's slow poll rate.

## 0.1.3 (2026-12-29)

- The add-on ships as a pre-built image for `amd64` and `aarch64`, so updates
  are a quick pull instead of a local rebuild.
- The log shows the negotiated keep-alive timeout when the monitor associates.

## 0.1.2 (2026-12-29)

- The bridge notices when the monitor stops sending data and re-associates, so
  switching the monitor off and back on is picked up without a restart.
- A refused association (e.g. the monitor still holds the previous session after
  an unclean shutdown) is logged as a warning, not an error with a traceback.

## 0.1.1 (2026-12-28)

- The login for the Mosquitto add-on comes from Home Assistant: leave
  `mqtt_host`, `mqtt_username` and `mqtt_password` empty. A login you set
  yourself still takes precedence.
- The log shows when the MQTT broker accepts or refuses the connection. A
  missing or wrong login went unnoticed before.
- `mqtt_host`, `mqtt_username` and `mqtt_password` are optional.
- Icon and logo.
- Usage guide for Home Assistant.

## 0.1.0 (2026-12-28)

- First release: numerics and alarms of a Philips IntelliVue monitor (tested
  with the M3046A) to MQTT, with Home Assistant discovery.
- Runs as a Home Assistant add-on, a systemd service or a Docker container.
