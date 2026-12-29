"""Home Assistant MQTT discovery payloads."""

from __future__ import annotations

import re
from typing import Any

from intellivue_mqtt import __version__

_SAFE = re.compile(r"[^0-9a-z_]+")


#: Icon by the start of a sensor's name; the first match wins.
ICONS = (
    ("heart_rate", "mdi:heart-pulse"),
    ("pulse_rate", "mdi:heart-pulse"),
    ("nbp_pulse_rate", "mdi:heart-pulse"),
    ("respiration_rate", "mdi:lungs"),
    ("spo2", "mdi:water-percent"),
    ("nbp", "mdi:gauge"),
    ("abp", "mdi:gauge"),
    ("art", "mdi:gauge"),
    ("etco2", "mdi:molecule-co2"),
    ("insp_co2", "mdi:molecule-co2"),
    ("alarm_state", "mdi:bell-cog"),
    ("patient_alarms", "mdi:bell-alert"),
    ("technical_alarms", "mdi:bell-cog-outline"),
)


def icon(label: str) -> str | None:
    """Icon for a sensor; None leaves it to Home Assistant."""
    return next((name for prefix, name in ICONS if label.startswith(prefix)), None)


def sanitize_identifier(value: str) -> str:
    """Turn an arbitrary id (e.g. a MAC address) into a topic-safe slug."""
    return _SAFE.sub("", value.lower()) or "unknown"


def _slug(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", "_", text.lower()).strip("_")


def state_topic(device_id: str, label: str) -> str:
    """MQTT topic a numeric value is published to."""
    return f"intellivue/{sanitize_identifier(device_id)}/{label}"


def availability_topic(device_id: str) -> str:
    """MQTT topic which tells whether data of a monitor is flowing."""
    return f"intellivue/{sanitize_identifier(device_id)}/status"


def short_unit(unit: str | int | None) -> str | None:
    """Trim a verbose 11073 unit to its short symbol (``"bpm (...)"`` -> ``"bpm"``).

    The codec leaves a unit it does not know as an integer: no unit.
    """
    if not isinstance(unit, str):
        return None
    return unit.split(" (", 1)[0].strip() or None


def numeric_metadata(unit: str | None) -> dict[str, Any]:
    """Discovery fields for a reading: statistics, and unit conversion for °C.

    Blood pressure gets no device class: with "pressure", Home Assistant may
    convert mmHg to a unit for the weather, such as inHg.
    """
    metadata = {"state_class": "measurement"}
    if unit == "°C":
        metadata["device_class"] = "temperature"
    return metadata


def sensor_discovery_config(
    *,
    name: str,
    unique_id: str,
    label: str,
    state_topic: str,
    unit: str | None,
    device_name: str,
    device_id: str,
    entity_prefix: str,
    availability_topic: str | None = None,
    attributes_topic: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Home Assistant sensor discovery payload for one sensor.

    ``metadata`` holds further fields, e.g. ``device_class`` or ``icon``.
    """
    config: dict[str, Any] = {
        "name": name,
        "unique_id": unique_id,
        # Home Assistant would derive it from the names, which can be changed.
        "default_entity_id": f"sensor.{entity_prefix}_{_slug(label)}",
        "state_topic": state_topic,
        "unit_of_measurement": unit,
        "device": {
            "identifiers": [device_id],
            "name": device_name,
            "manufacturer": "Philips",
            "model": "M3046A",
        },
        "origin": {
            "name": "intellivue-mqtt",
            "sw_version": __version__,
            "support_url": "https://github.com/its-only-a-model-ship-it/intellivue-mqtt",
        },
        **(metadata or {}),
    }
    if attributes_topic:
        config["json_attributes_topic"] = attributes_topic
    if availability_topic:
        config["availability_topic"] = availability_topic
        config["payload_available"] = "online"
        config["payload_not_available"] = "offline"
    return config
