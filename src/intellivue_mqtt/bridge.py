"""Orchestrate: read samples from the monitor and publish them to MQTT."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol

from intellivue_mqtt.discovery import (
    numeric_discovery_config,
    sanitize_identifier,
    short_unit,
    state_topic,
)

#: Home Assistant's MQTT sensor resets to "unknown" on this payload. An empty
#: payload would be ignored, leaving the last valid reading on display.
PAYLOAD_NONE = "None"


class Source(Protocol):
    monitor: dict[str, Any] | None

    def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]: ...


class Publisher(Protocol):
    def publish_state(self, topic: str, payload: str | float | None) -> None: ...

    def publish_discovery(self, object_id: str, config: dict[str, Any]) -> None: ...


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
            elif kind == "alarm":
                text = sample.get("text") or sample.get("label") or "alarm"
                self._publisher.publish_state(f"intellivue/{slug}/alarm", str(text))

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
        label = str(sample["label"])
        topic = state_topic(device_id, label)

        if label not in discovered:
            discovered.add(label)
            object_id = f"intellivue_{slug}_{label}"
            self._publisher.publish_discovery(
                object_id,
                numeric_discovery_config(
                    name=label.replace("_", " ").title(),
                    unique_id=f"{slug}_{label}",
                    state_topic=topic,
                    unit=short_unit(sample.get("unit")),
                    device_name=self._device_name,
                    device_id=slug,
                    availability_topic=self._availability_topic,
                ),
            )

        if sample.get("valid") and sample.get("value") is not None:
            payload = str(sample["value"])
        else:
            payload = PAYLOAD_NONE
        self._publisher.publish_state(topic, payload)
