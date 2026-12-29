"""Orchestrate: read samples from the monitor and publish them to MQTT."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any, Protocol

from intellivue_mqtt.discovery import (
    icon,
    numeric_metadata,
    sanitize_identifier,
    sensor_discovery_config,
    short_unit,
    state_topic,
)
from intellivue_mqtt.names import Names

#: Home Assistant's MQTT sensor resets to "unknown" on this payload. An empty
#: payload would be ignored, leaving the last valid reading on display.
PAYLOAD_NONE = "None"

#: States of the sensor alarm_state.
ALARM_STATE_OPTIONS = ["on", "suspended", "inhibited", "silenced", "latched"]

#: Stands in for the id of a monitor which doesn't send one.
NO_DEVICE_ID = "m3046a"

#: Longest state Home Assistant accepts.
MAX_STATE_LENGTH = 255


class Source(Protocol):
    monitor: dict[str, Any] | None

    def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]: ...


class Publisher(Protocol):
    def publish_state(self, topic: str, payload: str | float | None) -> None: ...

    def publish_discovery(self, object_id: str, config: dict[str, Any]) -> None: ...

    def remove_discovery(self, object_id: str) -> None: ...


class Bridge:
    """Stream samples from a source and publish them with HA discovery."""

    def __init__(
        self,
        publisher: Publisher,
        *,
        device_name: str | None = None,
        availability_topic: str = "intellivue/status",
        names: Names | None = None,
    ) -> None:
        self._publisher = publisher
        self._device_name = device_name
        self._availability_topic = availability_topic
        self._names = names or Names()

    def run(self, source: Source, duration: float | None = None) -> None:
        device_id = self._device_id(source)
        slug = sanitize_identifier(device_id)
        discovered: set[str] = set()

        for sample in source.stream(duration=duration):
            kind = sample.get("kind")
            if kind == "numeric":
                self._handle_numeric(sample, device_id, slug, discovered)
            elif kind == "alarms":
                self._handle_alarms(sample, device_id, slug, discovered)

    def _short_id(self, slug: str) -> str:
        """The end of the MAC address, which differs between monitors."""
        return "" if slug == NO_DEVICE_ID else slug[-6:]

    def _device_id(self, source: Source) -> str:
        monitor = source.monitor or {}
        return str(monitor.get("system_id") or NO_DEVICE_ID)

    def _handle_numeric(
        self,
        sample: dict[str, Any],
        device_id: str,
        slug: str,
        discovered: set[str],
    ) -> None:
        # The label is derived from the SCADA type, which two sensors can share
        # (e.g. two temperature probes). Only the handle tells them apart, so
        # it is part of every name.
        plain = str(sample["label"])
        label = f"{plain}_{sample['handle']}"
        if label not in discovered:
            # Up to 0.1.5 the name had no handle: remove that entity.
            self._publisher.remove_discovery(f"intellivue_{slug}_{plain}")

        if sample.get("valid") and sample.get("value") is not None:
            payload = str(sample["value"])
        else:
            payload = PAYLOAD_NONE
        unit = short_unit(sample.get("unit"))
        metadata = numeric_metadata(unit)
        attributes = sample.get("attributes")
        name = self._names.sensor(plain, sample["handle"])
        self._publish(label, name, payload, metadata, attributes, unit, device_id, slug, discovered)

    def _handle_alarms(
        self,
        sample: dict[str, Any],
        device_id: str,
        slug: str,
        discovered: set[str],
    ) -> None:
        state = sample["state"]
        if state is not None:
            metadata = {"device_class": "enum", "options": ALARM_STATE_OPTIONS}
            label = "alarm_state"
            name = self._names.sensor(label)
            self._publish(label, name, state, metadata, None, None, device_id, slug, discovered)
        for kind in ("patient", "technical"):
            alarms = sample[kind]
            if alarms is None:
                continue
            if alarms:
                # Latched: the cause is gone, but nobody has confirmed it yet.
                payload = ", ".join(
                    a["text"] + (" (latched)" if a["state"] == "latched" else "") for a in alarms
                )[:MAX_STATE_LENGTH]
            elif kind == "patient" and state in ("suspended", "inhibited"):
                # The monitor then withholds patient alarms: don't give the
                # all-clear.
                payload = state
            else:
                payload = "no alarms"
            attributes = {"alarms": alarms, "count": len(alarms)}
            label = f"{kind}_alarms"
            name = self._names.sensor(label)
            self._publish(label, name, payload, {}, attributes, None, device_id, slug, discovered)

    def _publish(
        self,
        label: str,
        name: str,
        payload: str,
        metadata: dict[str, Any],
        attributes: dict[str, Any] | None,
        unit: str | None,
        device_id: str,
        slug: str,
        discovered: set[str],
    ) -> None:
        """Publish a sensor's state, announcing the sensor the first time."""
        topic = state_topic(device_id, label)
        attributes_topic = f"{topic}/attributes"
        if label not in discovered:
            discovered.add(label)
            if (icon_name := icon(label)) is not None:
                metadata = metadata | {"icon": icon_name}
            self._publisher.publish_discovery(
                f"intellivue_{slug}_{label}",
                sensor_discovery_config(
                    name=name,
                    unique_id=f"{slug}_{label}",
                    label=label,
                    state_topic=topic,
                    unit=unit,
                    device_name=self._device_name
                    or f"Philips M3046A {self._short_id(slug).upper()}".strip(),
                    device_id=slug,
                    entity_prefix=f"philips_m3046a_{self._short_id(slug)}".strip("_"),
                    availability_topic=self._availability_topic,
                    attributes_topic=attributes_topic if attributes is not None else None,
                    metadata=metadata,
                ),
            )
        self._publisher.publish_state(topic, payload)
        if attributes is not None:
            self._publisher.publish_state(attributes_topic, json.dumps(attributes))
