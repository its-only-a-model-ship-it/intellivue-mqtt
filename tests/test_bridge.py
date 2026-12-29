import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from intellivue_mqtt.bridge import Bridge
from intellivue_mqtt.names import Names


class FakePublisher:
    def __init__(self) -> None:
        self.states: list[tuple[str, str | float | None]] = []
        self.discoveries: list[tuple[str, dict[str, Any]]] = []
        self.removed: list[str] = []

    def publish_state(self, topic: str, payload: str | float | None) -> None:
        self.states.append((topic, payload))

    def publish_discovery(self, object_id: str, config: dict[str, Any]) -> None:
        self.discoveries.append((object_id, config))

    def remove_discovery(self, object_id: str) -> None:
        self.removed.append(object_id)


class FakeSource:
    def __init__(self) -> None:
        self.monitor: dict[str, Any] = {"system_id": "00:09:fb:0d:34:8a"}

    def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
        yield {
            "kind": "numeric",
            "label": "heart_rate",
            "handle": 33423,
            "scada_type": "NOM_ECG_CARD_BEAT_RATE",
            "value": 72.0,
            "unit": "bpm ( beats per minute used e.g. for HR/PULSE )",
            "valid": True,
        }
        yield {
            "kind": "numeric",
            "label": "heart_rate",
            "handle": 33423,
            "scada_type": "NOM_ECG_CARD_BEAT_RATE",
            "value": 73.0,
            "unit": "bpm ( beats per minute used e.g. for HR/PULSE )",
            "valid": True,
        }


def test_bridge_publishes_discovery_once_and_every_state() -> None:
    publisher = FakePublisher()
    Bridge(publisher).run(FakeSource())

    assert len(publisher.discoveries) == 1
    states = [state for state in publisher.states if not state[0].endswith("/attributes")]
    assert len(states) == 2
    assert states[0] == ("intellivue/0009fb0d348a/heart_rate_33423", "72.0")
    assert states[1] == ("intellivue/0009fb0d348a/heart_rate_33423", "73.0")

    config = publisher.discoveries[0][1]
    assert config["unit_of_measurement"] == "bpm"  # short unit, not the verbose string
    assert config["availability_topic"] == "intellivue/0009fb0d348a/status"
    assert config["device"]["identifiers"] == ["0009fb0d348a"]


def test_bridge_resets_state_when_invalid() -> None:
    class InvalidSource(FakeSource):
        def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
            yield {
                "kind": "numeric",
                "label": "temperature",
                "handle": 33562,
                "scada_type": "NOM_TEMP",
                "value": None,
                "unit": "°C ( degree-celsius )",
                "valid": False,
            }

    publisher = FakePublisher()
    Bridge(publisher).run(InvalidSource())

    assert publisher.states[0] == ("intellivue/0009fb0d348a/temperature_33562", "None")


def _alarm(text: str, state: str = "active") -> dict[str, Any]:
    return {"text": text, "source": "s", "code": "c", "priority": "medium", "state": state}


def test_bridge_publishes_alarms_and_their_end() -> None:
    low, hr, ecg = _alarm("** T1 LOW", "latched"), _alarm("HR"), _alarm("ECG")

    class AlarmSource(FakeSource):
        def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
            yield {"kind": "alarms", "patient": [low, hr], "technical": [], "state": "on"}
            yield {"kind": "alarms", "patient": [], "technical": [ecg], "state": "suspended"}
            yield {"kind": "alarms", "patient": [], "technical": None, "state": "on"}

    publisher = FakePublisher()
    Bridge(publisher).run(AlarmSource())

    prefix = "intellivue/0009fb0d348a/"
    states = [(t.removeprefix(prefix), p) for t, p in publisher.states]
    assert [s for s in states if not s[0].endswith("/attributes")] == [
        ("alarm_state", "on"),
        ("patient_alarms", "** T1 LOW (latched), HR"),
        ("technical_alarms", "no alarms"),
        ("alarm_state", "suspended"),
        ("patient_alarms", "suspended"),  # withheld, not the all-clear
        ("technical_alarms", "ECG"),
        ("alarm_state", "on"),
        ("patient_alarms", "no alarms"),
    ]
    attributes = [json.loads(str(p)) for t, p in states if t == "patient_alarms/attributes"]
    which = {"monitor": None, "bed_label": None}
    assert attributes[0] == {"alarms": [low, hr], "count": 2} | which
    assert attributes[1] == {"alarms": [], "count": 0} | which

    configs = {config["name"]: config for _, config in publisher.discoveries}
    assert set(configs) == {"Alarm Status", "Patient Alarms", "Technical Alarms (INOPs)"}
    assert configs["Alarm Status"]["device_class"] == "enum"
    assert "suspended" in configs["Alarm Status"]["options"]
    topic = f"{prefix}patient_alarms/attributes"
    assert configs["Patient Alarms"]["json_attributes_topic"] == topic


def test_bridge_publishes_metadata() -> None:
    class TemperatureSource(FakeSource):
        def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
            yield {
                "kind": "numeric",
                "label": "temperature",
                "handle": 33562,
                "value": 36.4,
                "unit": "°C ( degree-celsius )",
                "valid": True,
                "attributes": {"status": "valid"},
            }

    publisher = FakePublisher()
    Bridge(publisher).run(TemperatureSource())
    topic = "intellivue/0009fb0d348a/temperature_33562"
    assert publisher.states[0] == (topic, "36.4")
    assert publisher.states[1][0] == f"{topic}/attributes"
    assert json.loads(str(publisher.states[1][1]))["status"] == "valid"
    config = publisher.discoveries[0][1]
    assert config["state_class"] == "measurement"
    assert config["device_class"] == "temperature"
    assert config["json_attributes_topic"] == f"{topic}/attributes"
    assert config["origin"]["name"] == "intellivue-mqtt"


def test_bridge_keeps_sensors_of_the_same_type_apart() -> None:
    class TwoProbes(FakeSource):
        def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
            for _ in range(2):
                for handle, value in ((33562, 36.4), (33570, 22.1)):
                    yield {
                        "kind": "numeric",
                        "label": "temperature",
                        "handle": handle,
                        "value": value,
                        "valid": True,
                    }

    publisher = FakePublisher()
    Bridge(publisher).run(TwoProbes())

    prefix = "intellivue/0009fb0d348a/"
    states = [(t.removeprefix(prefix), p) for t, p in publisher.states]
    assert [state for state in states if not state[0].endswith("/attributes")] == [
        ("temperature_33562", "36.4"),
        ("temperature_33570", "22.1"),
    ] * 2
    # The second one gives the first a number too, which changes nothing else.
    assert [config["name"] for _, config in publisher.discoveries] == [
        "Temperature",
        "Temperature 33562",
        "Temperature 33570",
    ]
    (first_id, first), (again_id, again), _ = publisher.discoveries
    assert first_id == again_id == "intellivue_0009fb0d348a_temperature_33562"
    assert first | {"name": again["name"]} == again
    assert again["unique_id"] == "0009fb0d348a_temperature_33562"
    # The entity of 0.1.5, which had no handle in its name, goes away.
    assert set(publisher.removed) == {"intellivue_0009fb0d348a_temperature"}


def test_own_name_is_not_announced_again(tmp_path: Path) -> None:
    class ThreeProbes(FakeSource):
        def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
            for handle in (1, 2, 3):
                yield {"kind": "numeric", "label": "temperature", "handle": handle, "value": 36.4}

    file = tmp_path / "names.toml"
    file.write_text('[sensors]\ntemperature_1 = "Skin"\n')
    publisher = FakePublisher()
    Bridge(publisher, names=Names("en", file)).run(ThreeProbes())
    names = [config["name"] for _, config in publisher.discoveries]
    assert names == ["Skin", "Temperature 2", "Temperature 3"]


def test_language_changes_the_name_only() -> None:
    configs = []
    for language in ("en", "de"):
        publisher = FakePublisher()
        Bridge(publisher, names=Names(language)).run(FakeSource())
        configs.append(publisher.discoveries[0][1])
    assert [config.pop("name") for config in configs] == ["Heart Rate", "Herzfrequenz"]
    assert configs[0] == configs[1]
    assert configs[0]["default_entity_id"] == "sensor.philips_m3046a_0d348a_heart_rate_33423"


def test_monitors_are_told_apart() -> None:
    def config(system_id: str | None, name: str | None = None) -> dict[str, Any]:
        source = FakeSource()
        source.monitor = {"system_id": system_id}
        publisher = FakePublisher()
        Bridge(publisher, device_name=name, several_monitors=True).run(source)
        return publisher.discoveries[0][1]

    first, second = config("00:09:fb:0d:34:8a"), config("00:09:fb:0d:34:8b", "Bett 2")
    assert first["device"]["name"] == "Philips M3046A 0D348A"
    assert second["device"]["name"] == "Bett 2"
    # The name of the device doesn't change the entity id.
    assert first["default_entity_id"] == "sensor.philips_m3046a_0d348a_heart_rate_33423"
    assert second["default_entity_id"] == "sensor.philips_m3046a_0d348b_heart_rate_33423"
    # A monitor which doesn't send its id.
    assert config(None)["device"]["name"] == "Philips M3046A"
    assert config(None)["default_entity_id"] == "sensor.philips_m3046a_heart_rate_33423"


@pytest.mark.parametrize(
    ("name", "tag", "bed_label", "several", "expected"),
    [
        ("Bett 1", "M3-07", "ICU 4", True, "Bett 1"),
        (None, "M3-07", "ICU 4", True, "Philips M3046A M3-07"),
        (None, None, "ICU 4", True, "Philips M3046A ICU 4"),
        (None, None, None, True, "Philips M3046A 0D348A"),
        (None, "M3-07", None, False, "Philips M3046A M3-07"),
        (None, None, "ICU 4", False, "Philips M3046A ICU 4"),
        (None, None, None, False, "Philips M3046A"),
    ],
)
def test_device_name(
    name: str | None, tag: str | None, bed_label: str | None, several: bool, expected: str
) -> None:
    source = FakeSource()
    source.monitor["bed_label"] = bed_label
    publisher = FakePublisher()
    Bridge(publisher, device_name=name, tag=tag, several_monitors=several).run(source)

    config = publisher.discoveries[0][1]
    assert config["device"]["name"] == expected
    assert config["default_entity_id"] == "sensor.philips_m3046a_0d348a_heart_rate_33423"
    attributes = json.loads(str(publisher.states[1][1]))
    assert (attributes["monitor"], attributes["bed_label"]) == (tag, bed_label)
