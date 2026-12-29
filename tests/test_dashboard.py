"""The dashboard template, rendered with stand-ins for Home Assistant's functions."""

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import jinja2
import yaml

TEMPLATE = Path(__file__).parent.parent / "docs" / "dashboard.yaml.jinja"
MONITOR = "sensor.philips_m3046a_0d348a"
DEVICE = "Philips M3046A 0D348A"
ALARMS = {"alarm_state": "Alarm Status", "patient_alarms": "Patient Alarms"}


def render(text: str, names: dict[str, str], alarms: Any = None, state: str = "x") -> str:
    entities = {f"{MONITOR}_{key}": f"{DEVICE} {name}" for key, name in names.items()}
    attributes = {"friendly_name": entities.get, "alarms": lambda _: alarms}

    class States:
        sensor = tuple(SimpleNamespace(entity_id=i) for i in (*entities, "sensor.other_1"))

        def __call__(self, _: str) -> str:
            return state

    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    env.tests["match"] = lambda value, pattern: bool(re.match(pattern, value))
    env.tests["search"] = lambda value, pattern: bool(re.search(pattern, value))
    env.filters["regex_replace"] = lambda value, find, new: re.sub(find, new, value)
    env.filters["to_json"] = lambda value: json.dumps(value, ensure_ascii=False)
    return env.from_string(text).render(
        states=States(),
        state_attr=lambda entity, name: attributes[name](entity),
        device_id=lambda _: "device",
        device_attr=lambda _, name: DEVICE if name == "name" else None,
    )


def dashboard(names: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    """The cards of each section, by its heading."""
    config = yaml.safe_load(render(TEMPLATE.read_text(encoding="utf-8"), names))
    sections = [section["cards"] for section in config["views"][0]["sections"]]
    return {cards[0]["heading"]: cards[1:] for cards in sections}


def tiles(cards: list[dict[str, Any]]) -> dict[str, str]:
    found = {c["entity"]: c["name"] for c in cards if c["type"] == "tile"}
    return {entity.removeprefix(f"{MONITOR}_"): name for entity, name in found.items()}


def test_every_reading_is_shown_once_in_its_group() -> None:
    sections = dashboard(
        {
            **ALARMS,
            "heart_rate_1": "Heart Rate 1",
            "nbp_pulse_rate_2": "Pulse from NBP 2",
            "nbp_diastolic_2": "NBP diastolic 2",
            "nbp_mean_2": "NBP mean 2",
            "nbp_systolic_2": "NBP systolic 2",
            "respiration_rate_3": "Respiration Rate 3",
            "spo2_4": "SpO₂ 4",
            "scada_f0f0_5": "Scada f0f0 5",
        }
    )

    assert {heading: list(tiles(cards)) for heading, cards in sections.items()} == {
        "Alarms": ["alarm_state"],
        "Heart and pulse": ["heart_rate_1", "nbp_pulse_rate_2"],
        "Oxygen": ["spo2_4"],
        "Blood pressure": ["nbp_systolic_2", "nbp_mean_2", "nbp_diastolic_2"],
        "Respiration": ["respiration_rate_3"],
        "Other readings": ["scada_f0f0_5"],
    }


def test_number_is_shown_only_to_tell_sensors_apart() -> None:
    one = dashboard({**ALARMS, "temperature_33562": "Temperature 33562"})
    assert tiles(one["Temperature"]) == {"temperature_33562": "Temperature"}

    names = {"temperature_33562": "Temperature 33562", "temperature_33570": "Temperature 33570"}
    assert tiles(dashboard(ALARMS | names)["Temperature"]) == names


def test_wrong_monitor_is_reported() -> None:
    assert "correct" in render(TEMPLATE.read_text(encoding="utf-8"), {})


def test_alarm_card() -> None:
    card = next(c for c in dashboard(ALARMS)["Alarms"] if c["type"] == "markdown")["content"]

    alarm = {"text": "**HR <LOW", "priority": "high", "state": "latched"}
    text = render(card, ALARMS, [alarm])
    assert '<ha-alert alert-type="error">&#42;&#42;HR &lt;LOW (latched)</ha-alert>' in text
    assert "No alarms" not in text

    assert "No alarms" in render(card, ALARMS, [])
    # Neither may look like the all-clear.
    for state, message in (("unavailable", "No data"), ("suspended", "Alarms are suspended")):
        text = render(card, ALARMS, [], state)
        assert message in text
        assert "No alarms" not in text
