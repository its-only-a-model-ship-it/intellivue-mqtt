"""Orchestrate: read samples from the monitor and publish them to MQTT."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol

from intellivue_mqtt.discovery import (
    sanitize_identifier,
    sensor_discovery_config,
    short_unit,
    state_topic,
)

#: Home Assistant's MQTT sensor resets to "unknown" on this payload. An empty
#: payload would be ignored, leaving the last valid reading on display.
PAYLOAD_NONE = "None"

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
        device_name: str = "Philips M3046A",
        availability_topic: str = "intellivue/status",
    ) -> None:
        self._publisher = publisher
        self._device_name = device_name
        self._availability_topic = availability_topic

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

    def _device_id(self, source: Source) -> str:
        monitor = source.monitor or {}
        return str(monitor.get("system_id") or "m3046a")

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
        self._publish(label, payload, unit, device_id, slug, discovered)

    def _handle_alarms(
        self,
        sample: dict[str, Any],
        device_id: str,
        slug: str,
        discovered: set[str],
    ) -> None:
        state = sample["state"]
        if state is not None:
            self._publish("alarm_state", state, None, device_id, slug, discovered)
        for kind in ("patient", "technical"):
            texts = sample[kind]
            if texts is None:
                continue
            if texts:
                payload = ", ".join(texts)[:MAX_STATE_LENGTH]
            elif kind == "patient" and state in ("suspended", "inhibited"):
                # The monitor then withholds patient alarms: don't give the
                # all-clear.
                payload = state
            else:
                payload = "no alarms"
            self._publish(f"{kind}_alarms", payload, None, device_id, slug, discovered)

    def _publish(
        self,
        label: str,
        payload: str,
        unit: str | None,
        device_id: str,
        slug: str,
        discovered: set[str],
    ) -> None:
        """Publish a sensor's state, announcing the sensor the first time."""
        topic = state_topic(device_id, label)
        if label not in discovered:
            discovered.add(label)
            self._publisher.publish_discovery(
                f"intellivue_{slug}_{label}",
                sensor_discovery_config(
                    name=label.replace("_", " ").title(),
                    unique_id=f"{slug}_{label}",
                    state_topic=topic,
                    unit=unit,
                    device_name=self._device_name,
                    device_id=slug,
                    availability_topic=self._availability_topic,
                ),
            )
        self._publisher.publish_state(topic, payload)
