"""Orchestrate: read samples from the monitor and publish them to MQTT."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any, Protocol

from intellivue_mqtt.discovery import (
    availability_topic,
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


def device_slug(monitor: dict[str, Any] | None) -> str:
    """The monitor's MAC address as part of topics and ids."""
    return sanitize_identifier(str((monitor or {}).get("system_id") or NO_DEVICE_ID))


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
        tag: str | None = None,
        names: Names | None = None,
        several_monitors: bool = False,
    ) -> None:
        self._publisher = publisher
        self._device_name = device_name
        self._tag = tag
        self._bed_label: str | None = None
        self._names = names or Names()
        self._several_monitors = several_monitors
        #: Discovery config of each sensor announced in this session, by label.
        self._announced: dict[str, dict[str, Any]] = {}
        #: Object numbers of the readings, by kind (the label without the number).
        self._numbers: dict[str, list[int]] = {}

    def run(self, source: Source, duration: float | None = None) -> None:
        slug = device_slug(source.monitor)
        self._bed_label = (source.monitor or {}).get("bed_label")
        self._announced.clear()
        self._numbers.clear()

        for sample in source.stream(duration=duration):
            kind = sample.get("kind")
            if kind == "numeric":
                self._handle_numeric(sample, slug)
            elif kind == "alarms":
                self._handle_alarms(sample, slug)

    def _name_of_device(self, slug: str) -> str:
        """The user's name, else the model with what identifies the monitor."""
        if self._device_name:
            return self._device_name
        which = self._tag or self._bed_label or ""
        if not which and self._several_monitors:
            which = self._short_id(slug).upper()
        return f"Philips M3046A {which}".strip()

    def _short_id(self, slug: str) -> str:
        """The end of the MAC address, which differs between monitors."""
        return "" if slug == NO_DEVICE_ID else slug[-6:]

    def _handle_numeric(self, sample: dict[str, Any], slug: str) -> None:
        # The label is derived from the SCADA type, which two sensors can share
        # (e.g. two temperature probes). Only the handle tells them apart, so
        # it is part of every topic and id. The displayed name has it only if
        # there are several.
        plain = str(sample["label"])
        number = sample["handle"]
        label = f"{plain}_{number}"
        numbers = self._numbers.setdefault(plain, [])
        if number not in numbers:
            numbers.append(number)
            # Up to 0.1.5 the id had no handle: remove that entity.
            self._publisher.remove_discovery(f"intellivue_{slug}_{plain}")
            if len(numbers) == 2:
                self._rename(plain, numbers[0], slug)

        if sample.get("valid") and sample.get("value") is not None:
            payload = str(sample["value"])
        else:
            payload = PAYLOAD_NONE
        unit = short_unit(sample.get("unit"))
        metadata = numeric_metadata(unit)
        attributes = sample.get("attributes") or {}
        name = self._names.sensor(plain, number, several=len(numbers) > 1)
        self._publish(label, name, payload, metadata, attributes, unit, slug)

    def _rename(self, plain: str, number: int, slug: str) -> None:
        """Announce the first sensor of a kind again, now that there is a second."""
        label = f"{plain}_{number}"
        name = self._names.sensor(plain, number, several=True)
        if name != self._announced[label]["name"]:
            self._announce(label, self._announced[label] | {"name": name}, slug)

    def _announce(self, label: str, config: dict[str, Any], slug: str) -> None:
        self._announced[label] = config
        self._publisher.publish_discovery(f"intellivue_{slug}_{label}", config)

    def _handle_alarms(self, sample: dict[str, Any], slug: str) -> None:
        state = sample["state"]
        if state is not None:
            metadata = {"device_class": "enum", "options": ALARM_STATE_OPTIONS}
            label = "alarm_state"
            name = self._names.sensor(label)
            self._publish(label, name, state, metadata, {}, None, slug)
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
            self._publish(label, name, payload, {}, attributes, None, slug)

    def _publish(
        self,
        label: str,
        name: str,
        payload: str,
        metadata: dict[str, Any],
        attributes: dict[str, Any],
        unit: str | None,
        slug: str,
    ) -> None:
        """Publish a sensor's state, announcing the sensor the first time."""
        topic = state_topic(slug, label)
        attributes_topic = f"{topic}/attributes"
        if label not in self._announced:
            if (icon_name := icon(label)) is not None:
                metadata = metadata | {"icon": icon_name}
            self._announce(
                label,
                sensor_discovery_config(
                    name=name,
                    unique_id=f"{slug}_{label}",
                    label=label,
                    state_topic=topic,
                    unit=unit,
                    device_name=self._name_of_device(slug),
                    device_id=slug,
                    entity_prefix=f"philips_m3046a_{self._short_id(slug)}".strip("_"),
                    availability_topic=availability_topic(slug),
                    attributes_topic=attributes_topic,
                    metadata=metadata,
                ),
                slug,
            )
        self._publisher.publish_state(topic, payload)
        # Both, so that it shows if the tag and the monitor's label disagree.
        attributes = attributes | {"monitor": self._tag, "bed_label": self._bed_label}
        self._publisher.publish_state(attributes_topic, json.dumps(attributes))
