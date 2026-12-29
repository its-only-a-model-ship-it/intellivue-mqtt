# intellivue-mqtt

<img src="docs/logo.svg" alt="IntelliVue MQTT" width="420">

[![CI](https://github.com/its-only-a-model-ship-it/intellivue-mqtt/actions/workflows/ci.yml/badge.svg)](https://github.com/its-only-a-model-ship-it/intellivue-mqtt/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Bridge a **Philips IntelliVue patient monitor** (tested with the M3046A / M3 /
M4) to **MQTT** for **Home Assistant**.

It reads numerics and alarms over the IntelliVue Data Export protocol (UDP)
via [intellipy](https://github.com/jaj42/intellipy), labels them by their
`SCADAType`, and publishes them to an MQTT broker with Home Assistant
auto-discovery. Each monitor appears as a "Philips M3046A" device.

## Features

- Numerics (HR, respiration, temperature, NBP systolic/diastolic/mean, SpO₂,
  pulse rate, …) and alarms.
- Home Assistant MQTT auto-discovery (device + sensors, retained config).
- Availability (`online`/`offline`): follows the monitor's connection, with an
  MQTT Last Will for crashes.
- One or several monitors, each a device of its own.
- Config via TOML file and/or environment variables.
- Runs as a long-lived service: reconnects to the monitor and broker
  automatically.
- Ships with systemd, Docker, and Home Assistant OS add-on deployment files.

## Quick start

```console
python -m pip install .
intellivue-mqtt --mqtt-host 192.168.30.10 --monitor-host 192.168.60.20
```

`--monitor-host` connects directly to the monitor by IP (needed cross-subnet);
omit it to auto-discover via UDP broadcast on the monitor's own subnet.

## Documentation

- [Using with Home Assistant](docs/home-assistant.md) — install the add-on,
  configure it, verify, and troubleshoot.
- [Configuration](docs/configuration.md) — all options, TOML + env vars.
- [Deployment](docs/deployment.md) — systemd, Docker, and the HA OS add-on.
- [Device & protocol](docs/device-and-protocol.md) — the M3046A quirks we
  reverse-engineered (BOOTP, UDP ports, SCADAType labels).
- [Changelog](addon/CHANGELOG.md) — what changed in each release.

## Development

```console
python -m pip install -e ".[dev]"
make check     # ruff + mypy (strict) + pytest
```

Layout: `src/` package `intellivue_mqtt`, `tests/`, `deploy/` (systemd + example
config), `docs/`, and `stubs/` (type stubs for the untyped `intellipy`).

## License

MIT.
