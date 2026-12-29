# Changelog

## Unreleased

- A sensor without a valid reading (e.g. a lead that came off) becomes
  `unknown`. Home Assistant kept showing the last valid value before.
  Other MQTT consumers: the payload is now `None`, not empty.
- A sensor code or unit unknown to the protocol library no longer interrupts
  the data.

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
