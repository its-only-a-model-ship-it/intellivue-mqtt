from intellivue_mqtt.discovery import (
    icon,
    numeric_metadata,
    sanitize_identifier,
    sensor_discovery_config,
    short_unit,
    state_topic,
)


def test_sanitize_identifier() -> None:
    assert sanitize_identifier("00:09:fb:0d:34:8a") == "0009fb0d348a"
    assert sanitize_identifier("A B-c") == "abc"
    assert sanitize_identifier("!!!") == "unknown"


def test_state_topic() -> None:
    assert state_topic("00:09:fb:0d:34:8a", "heart_rate") == ("intellivue/0009fb0d348a/heart_rate")


def test_short_unit() -> None:
    assert short_unit("bpm ( beats per minute used e.g. for HR/PULSE )") == "bpm"
    assert short_unit("°C ( degree-celsius )") == "°C"
    assert short_unit("mmHg ( mm mercury )") == "mmHg"
    assert short_unit(None) is None
    assert short_unit(0xFEDC) is None  # unknown to the codec


def test_sensor_discovery_config() -> None:
    config = sensor_discovery_config(
        name="Heart Rate",
        unique_id="0009fb0d348a_heart_rate",
        label="heart_rate",
        state_topic="intellivue/0009fb0d348a/heart_rate",
        unit="bpm",
        device_name="Philips M3046A",
        entity_prefix="philips_m3046a_0d348a",
        device_id="0009fb0d348a",
    )
    assert config["name"] == "Heart Rate"
    assert config["unique_id"] == "0009fb0d348a_heart_rate"
    assert config["state_topic"] == "intellivue/0009fb0d348a/heart_rate"
    assert config["unit_of_measurement"] == "bpm"
    assert config["device"]["identifiers"] == ["0009fb0d348a"]
    assert config["device"]["model"] == "M3046A"
    assert "availability_topic" not in config


def test_sensor_discovery_config_with_availability() -> None:
    config = sensor_discovery_config(
        name="Heart Rate",
        unique_id="id",
        label="heart_rate",
        state_topic="topic",
        unit="bpm",
        device_name="Philips M3046A",
        entity_prefix="philips_m3046a_0d348a",
        device_id="device",
        availability_topic="intellivue/status",
    )
    assert config["availability_topic"] == "intellivue/status"
    assert config["payload_available"] == "online"
    assert config["payload_not_available"] == "offline"


def test_metadata() -> None:
    assert numeric_metadata("°C") == {"state_class": "measurement", "device_class": "temperature"}
    assert numeric_metadata("mmHg") == {"state_class": "measurement"}  # not the weather's
    assert icon("heart_rate_33423") == "mdi:heart-pulse"
    assert icon("nbp_pulse_rate_1") == "mdi:heart-pulse"
    assert icon("foo") is None
