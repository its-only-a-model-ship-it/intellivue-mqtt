"""Home Assistant MQTT discovery payloads."""

from __future__ import annotations

import re
from typing import Any

_SAFE = re.compile(r"[^0-9a-z_]+")


def sanitize_identifier(value: str) -> str:
    """Turn an arbitrary id (e.g. a MAC address) into a topic-safe slug."""
    return _SAFE.sub("", value.lower()) or "unknown"


def state_topic(device_id: str, label: str) -> str:
    """MQTT topic a numeric value is published to."""
    return f"intellivue/{sanitize_identifier(device_id)}/{label}"


def short_unit(unit: str | None) -> str | None:
    """Trim a verbose 11073 unit to its short symbol (``"bpm (...)"`` -> ``"bpm"``)."""
    if not unit:
        return None
    return unit.split(" (", 1)[0].strip() or None


def numeric_discovery_config(
    *,
    name: str,
    unique_id: str,
    state_topic: str,
    unit: str | None,
    device_name: str,
    device_id: str,
    availability_topic: str | None = None,
    expire_after: int = 30,
) -> dict[str, Any]:
    """Home Assistant sensor discovery payload for one numeric value."""
    config: dict[str, Any] = {
        "name": name,
        "unique_id": unique_id,
        "state_topic": state_topic,
        "unit_of_measurement": unit,
        # Mark the sensor unavailable after 30 s without an update: the monitor
        # publishes about once a second, so a gap this long means it is gone.
        "expire_after": expire_after,
        "device": {
            "identifiers": [device_id],
            "name": device_name,
            "manufacturer": "Philips",
            "model": "M3046A",
        },
    }
    if availability_topic:
        config["availability_topic"] = availability_topic
        config["payload_available"] = "online"
        config["payload_not_available"] = "offline"
    return config
