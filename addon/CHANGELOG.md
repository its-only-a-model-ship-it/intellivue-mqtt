# Changelog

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
