from intellivue_mqtt.source import MonitorSource


def _make_value(scada: str, state: int, value: object) -> dict:
    return {
        "SCADAType": scada,
        "MeasurementState": state,
        "UNITType": "bpm ( beats per minute used e.g. for HR/PULSE )",
        "FLOATType": value,
    }


def test_numeric_labeled_by_scada_type() -> None:
    source = MonitorSource("udp", timeout=1.0)
    sample = source._numeric_sample(None, 1234, 0.0, _make_value("NOM_ECG_CARD_BEAT_RATE", 0, 72.0))
    assert sample["label"] == "heart_rate"
    assert sample["scada_type"] == "NOM_ECG_CARD_BEAT_RATE"
    assert sample["value"] == 72.0
    assert sample["valid"] is True


def test_numeric_invalid_when_state_flagged() -> None:
    source = MonitorSource("udp", timeout=1.0)
    # 0x4000 is the INVALID bit of the MeasurementState field.
    sample = source._numeric_sample(None, 1234, 0.0, _make_value("NOM_RESP_RATE", 0x4000, 20.0))
    assert sample["label"] == "respiration_rate"
    assert sample["valid"] is False


def test_numeric_invalid_when_nan() -> None:
    source = MonitorSource("udp", timeout=1.0)
    sample = source._numeric_sample(None, 1234, 0.0, _make_value("NOM_TEMP", 0, "Not a number"))
    assert sample["label"] == "temperature"
    assert sample["valid"] is False
