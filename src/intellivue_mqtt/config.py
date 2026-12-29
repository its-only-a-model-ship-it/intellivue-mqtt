"""Configuration: a TOML file with environment-variable overrides.

Precedence (highest first): CLI flags > environment variables > TOML file >
built-in defaults. ``load_config`` handles the file + environment; the CLI
layers its flags on top.
"""

from __future__ import annotations

import json
import math
import os
import re
import ssl
import tomllib
from collections import Counter
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from intellivue_mqtt.names import DEFAULT_LANGUAGE, Names
from intellivue_mqtt.source import DEFAULT_DATA_PORT

ENV_PREFIX = "INTELLIVUE_"

#: Port on which monitors announce themselves.
DISCOVERY_PORT = 24005


@dataclass(frozen=True)
class MqttConfig:
    host: str = ""
    port: int = 1883
    username: str | None = None
    password: str | None = None
    discovery_prefix: str = "homeassistant"
    tls: bool = False
    ca_cert: str | None = None  # None -> the system's CA certificates


@dataclass(frozen=True)
class MonitorConfig:
    name: str | None = None  # of the device in Home Assistant
    host: str | None = None  # None -> broadcast discovery on the monitor's subnet
    port: int = DEFAULT_DATA_PORT
    bind_host: str = "0.0.0.0"
    bind_port: int | None = None  # None -> see local_port
    timeout: float = 25.0
    reconnect_delay: float = 5.0

    @property
    def local_port(self) -> int:
        """Port to bind: monitors announce themselves on a fixed one, otherwise
        any free one does (0), so that several monitors don't compete for it."""
        if self.bind_port is not None:
            return self.bind_port
        return 0 if self.host else DISCOVERY_PORT

    @property
    def label(self) -> str:
        """What the log calls this monitor."""
        return self.name or self.host or "monitor"


@dataclass(frozen=True)
class NamesConfig:
    language: str = DEFAULT_LANGUAGE
    file: str | None = None  # the user's own names


@dataclass(frozen=True)
class Config:
    mqtt: MqttConfig
    monitors: tuple[MonitorConfig, ...]
    names: NamesConfig = NamesConfig()
    #: MAC address (twelve lower-case hex digits) -> the user's tag.
    tags: dict[str, str] = field(default_factory=dict)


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


def _opt_int(value: Any) -> int | None:
    return None if value is None else int(value)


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


def _monitor_list(raw: dict[str, Any]) -> list[Any]:
    """The entries of several monitors, from the environment or the file."""
    entries: Any
    if text := os.environ.get(f"{ENV_PREFIX}MONITORS"):
        entries = json.loads(text)
    elif _env("monitor", "host"):
        entries = []  # one monitor, which wins over the file
    else:
        entries = raw.get("monitors", [])
    if not isinstance(entries, list):
        raise ValueError("monitors must be a list")
    return entries


def _monitor_entry(defaults: MonitorConfig, entry: Any) -> MonitorConfig:
    """One entry of the list; ``defaults`` are the settings of ``[monitor]``."""
    if not isinstance(entry, dict):
        raise ValueError("each of the monitors must be a table")
    if unknown := set(entry) - {known.name for known in fields(MonitorConfig)}:
        raise ValueError(f"unknown setting of a monitor: {', '.join(sorted(unknown))}")
    convert = {
        "port": _int,
        "bind_port": _int,
        "timeout": _float,
        "reconnect_delay": _float,
    }
    settings: dict[str, Any] = {"name": None, "host": None}
    settings |= {
        key: convert.get(key, _str)(value)
        for key, value in entry.items()
        if value is not None and value != ""
    }
    return replace(defaults, **settings)


def _tags(raw: Any) -> dict[str, str]:
    """The table of tags: MAC address -> tag, or a list of ``mac`` and ``tag``."""
    if isinstance(raw, dict):
        pairs = list(raw.items())
    elif isinstance(raw, list) and all(
        isinstance(entry, dict) and set(entry) == {"mac", "tag"} for entry in raw
    ):
        pairs = [(entry["mac"], entry["tag"]) for entry in raw]
    else:
        raise ValueError("tags must be a table of MAC addresses, or a list of mac and tag")
    tags: dict[str, str] = {}
    for given, tag in pairs:
        mac = re.sub(r"[:.-]", "", str(given).strip().lower())
        if not re.fullmatch(r"[0-9a-f]{12}", mac):
            raise ValueError(f"tags: {given!r} is not a MAC address")
        if mac in tags:
            raise ValueError(f"tags: {given} is listed twice")
        if not _str(tag):
            raise ValueError(f"tags: {given} has no tag")
        tags[mac] = _str(tag)
    if repeated := [tag for tag, count in Counter(tags.values()).items() if count > 1]:
        raise ValueError(f"tags: {', '.join(repeated)} is given to two monitors")
    return tags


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
        bind_port=_opt_int(_pick(_env("monitor", "bind_port"), monitor_raw.get("bind_port"), None)),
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

    monitors = tuple(_monitor_entry(monitor, entry) for entry in _monitor_list(raw))
    tags_env = os.environ.get(f"{ENV_PREFIX}TAGS")
    tags = _tags(json.loads(tags_env) if tags_env else raw.get("tags", {}))
    return Config(mqtt=mqtt, monitors=monitors or (monitor,), names=names, tags=tags)


def _check_port(name: str, port: int) -> None:
    if not 1 <= port <= 65535:
        raise ValueError(f"{name} must be between 1 and 65535, not {port}")


def validate(cfg: Config) -> None:
    """Raise :class:`ValueError` for settings which can't work."""
    _check_port("mqtt.port", cfg.mqtt.port)
    for monitor in cfg.monitors:
        _validate_monitor(monitor)
    if len(cfg.monitors) > 1:
        if not all(monitor.host for monitor in cfg.monitors):
            raise ValueError("each of several monitors needs a host: discovery finds only one")
        _check_unique("host", [monitor.host for monitor in cfg.monitors])
        _check_unique("name", [monitor.name for monitor in cfg.monitors])
        _check_unique("bind_port", [monitor.bind_port for monitor in cfg.monitors])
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


def _validate_monitor(monitor: MonitorConfig) -> None:
    _check_port("monitor.port", monitor.port)
    if monitor.bind_port is not None:
        _check_port("monitor.bind_port", monitor.bind_port)
    if not (math.isfinite(monitor.timeout) and monitor.timeout > 0):
        raise ValueError(f"monitor.timeout must be positive, not {monitor.timeout}")
    if not (math.isfinite(monitor.reconnect_delay) and monitor.reconnect_delay >= 0):
        raise ValueError(
            f"monitor.reconnect_delay must not be negative, not {monitor.reconnect_delay}"
        )


def _check_unique(setting: str, values: list[Any]) -> None:
    given = [value for value in values if value is not None]
    if len(set(given)) < len(given):
        raise ValueError(f"two monitors have the same {setting}")
