"""Configuration: a TOML file with environment-variable overrides.

Precedence (highest first): CLI flags > environment variables > TOML file >
built-in defaults. ``load_config`` handles the file + environment; the CLI
layers its flags on top.
"""

from __future__ import annotations

import math
import os
import ssl
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from intellivue_mqtt.names import DEFAULT_LANGUAGE, Names
from intellivue_mqtt.source import DEFAULT_DATA_PORT

ENV_PREFIX = "INTELLIVUE_"


@dataclass(frozen=True)
class MqttConfig:
    host: str = ""
    port: int = 1883
    username: str | None = None
    password: str | None = None
    discovery_prefix: str = "homeassistant"
    availability_topic: str = "intellivue/status"
    tls: bool = False
    ca_cert: str | None = None  # None -> the system's CA certificates


@dataclass(frozen=True)
class MonitorConfig:
    name: str | None = None  # of the device in Home Assistant
    host: str | None = None  # None -> broadcast discovery on the monitor's subnet
    port: int = DEFAULT_DATA_PORT
    bind_host: str = "0.0.0.0"
    bind_port: int = 24005
    timeout: float = 25.0
    reconnect_delay: float = 5.0


@dataclass(frozen=True)
class NamesConfig:
    language: str = DEFAULT_LANGUAGE
    file: str | None = None  # the user's own names


@dataclass(frozen=True)
class Config:
    mqtt: MqttConfig
    monitor: MonitorConfig
    names: NamesConfig = NamesConfig()


def _env(section: str, key: str) -> str | None:
    return os.environ.get(f"{ENV_PREFIX}{section.upper()}_{key.upper()}") or None


def _pick(env_value: str | None, file_value: Any, default: Any) -> Any:
    if env_value is not None:
        return env_value
    if file_value is not None:
        return file_value
    return default


def _str(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _opt_str(value: Any) -> str | None:
    return _str(value) or None


def _int(value: Any) -> int:
    return int(value)


def _float(value: Any) -> float:
    return float(value)


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"{value!r} is neither true nor false")


def load_config(path: str | Path | None = None) -> Config:
    """Load configuration from an optional TOML file and the environment."""
    raw: dict[str, Any] = {}
    if path is not None:
        with open(path, "rb") as fh:
            raw = tomllib.load(fh)

    mqtt_raw = raw.get("mqtt", {})
    monitor_raw = raw.get("monitor", {})
    names_raw = raw.get("names", {})

    mqtt = MqttConfig(
        host=_opt_str(_pick(_env("mqtt", "host"), mqtt_raw.get("host"), "")) or "",
        port=_int(_pick(_env("mqtt", "port"), mqtt_raw.get("port"), 1883)),
        username=_opt_str(_pick(_env("mqtt", "username"), mqtt_raw.get("username"), None)),
        password=_opt_str(_pick(_env("mqtt", "password"), mqtt_raw.get("password"), None)),
        discovery_prefix=_str(
            _pick(
                _env("mqtt", "discovery_prefix"), mqtt_raw.get("discovery_prefix"), "homeassistant"
            )
        ),
        availability_topic=_str(
            _pick(
                _env("mqtt", "availability_topic"),
                mqtt_raw.get("availability_topic"),
                "intellivue/status",
            )
        ),
        tls=_bool(_pick(_env("mqtt", "tls"), mqtt_raw.get("tls"), False)),
        ca_cert=_opt_str(_pick(_env("mqtt", "ca_cert"), mqtt_raw.get("ca_cert"), None)),
    )

    monitor = MonitorConfig(
        name=_opt_str(_pick(_env("monitor", "name"), monitor_raw.get("name"), None)),
        host=_opt_str(_pick(_env("monitor", "host"), monitor_raw.get("host"), None)),
        port=_int(_pick(_env("monitor", "port"), monitor_raw.get("port"), DEFAULT_DATA_PORT)),
        bind_host=_str(
            _pick(_env("monitor", "bind_host"), monitor_raw.get("bind_host"), "0.0.0.0")
        ),
        bind_port=_int(_pick(_env("monitor", "bind_port"), monitor_raw.get("bind_port"), 24005)),
        timeout=_float(_pick(_env("monitor", "timeout"), monitor_raw.get("timeout"), 25.0)),
        reconnect_delay=_float(
            _pick(_env("monitor", "reconnect_delay"), monitor_raw.get("reconnect_delay"), 5.0)
        ),
    )

    names = NamesConfig(
        language=_str(
            _pick(_env("names", "language"), names_raw.get("language"), DEFAULT_LANGUAGE)
        ),
        file=_opt_str(_pick(_env("names", "file"), names_raw.get("file"), None)),
    )

    return Config(mqtt=mqtt, monitor=monitor, names=names)


def validate(cfg: Config) -> None:
    """Raise :class:`ValueError` for settings which can't work."""
    for name, port in (
        ("mqtt.port", cfg.mqtt.port),
        ("monitor.port", cfg.monitor.port),
        ("monitor.bind_port", cfg.monitor.bind_port),
    ):
        if not 1 <= port <= 65535:
            raise ValueError(f"{name} must be between 1 and 65535, not {port}")
    try:
        Names(cfg.names.language, cfg.names.file)
    except (OSError, ValueError) as err:
        raise ValueError(f"names: {err}") from err
    if cfg.mqtt.ca_cert:
        if not cfg.mqtt.tls:
            raise ValueError("mqtt.ca_cert is set, but mqtt.tls is off")
        try:
            ssl.create_default_context(cafile=cfg.mqtt.ca_cert)
        except OSError as err:
            raise ValueError(f"mqtt.ca_cert {cfg.mqtt.ca_cert}: {err}") from err
    if not (math.isfinite(cfg.monitor.timeout) and cfg.monitor.timeout > 0):
        raise ValueError(f"monitor.timeout must be positive, not {cfg.monitor.timeout}")
    if not (math.isfinite(cfg.monitor.reconnect_delay) and cfg.monitor.reconnect_delay >= 0):
        raise ValueError(
            f"monitor.reconnect_delay must not be negative, not {cfg.monitor.reconnect_delay}"
        )
