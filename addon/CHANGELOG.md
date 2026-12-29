# Changelog

## 0.1.3 (2026-12-29)

- The bridge now notices a monitor that stops sending measurements (not just
  one that stops sending packets) and re-associates when it comes back.
- Home Assistant marks each sensor unavailable after 30 s without an update,
  so a powered-off monitor no longer leaves stale values on screen.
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
