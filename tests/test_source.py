import logging
import time

import pytest
from intellipy.client import IntellivueClient

from intellivue_mqtt.source import MonitorSource, _LivenessSocket, alarm_state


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


class _TimeoutSocket:
    """A fake socket whose ``receive`` always times out."""

    def receive(self) -> bytes:
        raise TimeoutError


def test_stale_after_none_before_association() -> None:
    source = MonitorSource("udp", timeout=1.0)
    assert source._stale_after() is None


def test_stale_after_equals_keep_alive_time() -> None:
    source = MonitorSource("udp", timeout=1.0)
    source.keep_alive_time = 130.0
    assert source._stale_after() == 130.0


def test_liveness_socket_raises_oserror_when_stale() -> None:
    gone: list[float] = []
    sock = _LivenessSocket(_TimeoutSocket(), stale_after=lambda: 130.0, on_gone=gone.append)
    sock._last_seen = time.monotonic() - 200.0  # 200 s of silence

    with pytest.raises(OSError):
        sock.receive()
    assert gone  # the monitor-gone callback fired once


def test_liveness_socket_reraises_timeout_when_fresh() -> None:
    gone: list[float] = []
    sock = _LivenessSocket(_TimeoutSocket(), stale_after=lambda: 130.0, on_gone=gone.append)

    with pytest.raises(TimeoutError):
        sock.receive()
    assert gone == []


def test_liveness_socket_disabled_reraises_timeout() -> None:
    gone: list[float] = []
    sock = _LivenessSocket(_TimeoutSocket(), stale_after=lambda: 130.0, on_gone=gone.append)
    sock._last_seen = time.monotonic() - 200.0
    sock.disable()

    with pytest.raises(TimeoutError):
        sock.receive()
    assert gone == []


class _IndicationSocket:
    """A fake socket receiving a restarted monitor's connect indication."""

    def receive(self) -> bytes:
        return b"\x00\x00\x01\x00rest"


def test_connect_indication_is_no_sign_of_life() -> None:
    gone: list[float] = []
    sock = _LivenessSocket(_IndicationSocket(), stale_after=lambda: 130.0, on_gone=gone.append)
    assert sock.receive()
    sock._last_seen = time.monotonic() - 200.0
    with pytest.raises(OSError):
        sock.receive()
    assert gone


def test_reads_do_not_block_past_the_keep_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    def complete(self: IntellivueClient) -> None:
        self.keep_alive_time = 10.0

    monkeypatch.setattr(IntellivueClient, "_complete_association", complete)
    source = MonitorSource("udp", timeout=25.0)
    source._complete_association()
    assert source.socket.timeout == pytest.approx(10 / 3)


def _alarm_entry(source: str, code: str, text: str, state: str | int = 0) -> dict:
    return {
        "DevAlarmEntry": {
            "al_source": source,
            "al_code": code,
            "AlertType": "MED_PRI_P_AL",
            "AlertState": state,
            "StrAlMonInfo": {"AlertFlags": 30720, "String": {"length": 38, "value": text}},
        }
    }


def _alarm(text: str, source: str, code: str, state: str = "active") -> dict:
    return {"text": text, "source": source, "code": code, "priority": "medium", "state": state}


def _alarm_record(state: str | int, patient: list[dict], technical: list[dict]) -> dict:
    """An alarm record, reduced from those captured from an M3046A."""

    def alarm_list(entries: list[dict]) -> dict:
        named = {f"DevAlarmEntry_{i}": entry for i, entry in enumerate(entries)}
        alarms = {"count": len(entries), "length": 68, **named}
        return {"length": 72, "AttributeValue": {"DevAlarmList": alarms}}

    condition = {"device_alert_state": {"AlertState": state}, "al_stat_chg_cnt": 771}
    attributes = {
        "NOM_ATTR_DEV_AL_COND": {"AttributeValue": {"DeviceAlertCondition": condition}},
        "NOM_ATTR_AL_MON_P_AL_LIST": alarm_list(patient),
        "NOM_ATTR_AL_MON_T_AL_LIST": alarm_list(technical),
    }
    return {"Handle": 33629, "AttributeList": {"count": 5, "length": 248, "AVAType": attributes}}


T1_LOW = _alarm_entry("NOM_TEMP", "NOM_EVT_LO", "\ue40d\ue40d T1     NIEDRIG")
RESP_OFF = _alarm_entry("NOM_RESP", "NOM_EVT_LEADS_OFF", "Resp  ELKTRODEN AB")
ECG_OFF = _alarm_entry("NOM_ECG_ELEC_POTL", "NOM_EVT_LEADS_OFF", "EKG   ELKTRODEN AB")


def test_alarms(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="intellivue_mqtt")
    source = MonitorSource("udp", timeout=1.0)
    technical = [
        _alarm("Resp ELKTRODEN AB", "NOM_RESP", "NOM_EVT_LEADS_OFF"),
        _alarm("EKG ELKTRODEN AB", "NOM_ECG_ELEC_POTL", "NOM_EVT_LEADS_OFF"),
    ]
    t1_low = _alarm("** T1 NIEDRIG", "NOM_TEMP", "NOM_EVT_LO")

    active = _alarm_record(0, [T1_LOW], [RESP_OFF, ECG_OFF])
    for _ in range(2):
        assert list(source._parse_alarms(active, 0.0)) == [
            {"kind": "alarms", "patient": [t1_low], "technical": technical, "state": "on"}
        ]
    # The button "alarms off" was pressed.
    suspended = _alarm_record("AL_SUSPENDED", [], [RESP_OFF, ECG_OFF])
    assert list(source._parse_alarms(suspended, 0.0)) == [
        {"kind": "alarms", "patient": [], "technical": technical, "state": "suspended"}
    ]
    assert len(caplog.records) == 2  # logged on change only


def test_alarm_latched_until_confirmed() -> None:
    source = MonitorSource("udp", timeout=1.0)
    t1_latched = _alarm_entry("NOM_TEMP", "NOM_EVT_LO", "\ue40d\ue40d T1     NIEDRIG", "AL_LATCHED")
    [sample] = source._parse_alarms(_alarm_record(0, [t1_latched], []), 0.0)
    assert sample["patient"] == [_alarm("** T1 NIEDRIG", "NOM_TEMP", "NOM_EVT_LO", "latched")]
    assert sample["state"] == "on"
    # The button "confirm alarms" was pressed.
    [sample] = source._parse_alarms(_alarm_record("AL_SILENCED_RESET", [], []), 0.0)
    assert sample["patient"] == []
    assert sample["state"] == "silenced"


def test_alarms_incomplete_record() -> None:
    source = MonitorSource("udp", timeout=1.0)
    observation = {"Handle": 1, "AttributeList": {"count": 0, "length": 0}}
    assert list(source._parse_alarms(observation, 0.0)) == [
        {"kind": "alarms", "patient": None, "technical": None, "state": None}
    ]


def test_alarm_state() -> None:
    assert alarm_state(0) == "on"
    assert alarm_state("AL_INHIBITED") == "inhibited"
    assert alarm_state(0x6000) == "suspended"  # and latched


@pytest.mark.parametrize(
    ("state", "value", "expected"),
    [
        (0, 36.4, {"status": "valid"}),
        (0, "Not a number", {"status": "no value"}),
        ("UNAVAILABLE", "Not a number", {"status": "unavailable"}),
        (0x8002, 20.0, {"status": "invalid", "in_alarm": True}),
        ("MSMT_ONGOING", 36.4, {"status": "valid", "measuring": True}),
        ("MSMT_STATE_AL_INHIBITED", 36.4, {"status": "valid", "alarm_off": True}),
    ],
)
def test_measurement_attributes(state: str | int, value: object, expected: dict) -> None:
    source = MonitorSource("udp", timeout=1.0)
    sample = source._numeric_sample(None, 33562, 0.0, _make_value("NOM_TEMP", state, value))
    flags = {"measuring": False, "in_alarm": False, "alarm_off": False}
    assert sample["attributes"] == {"object_number": 33562, "source": "NOM_TEMP"} | flags | expected


def test_bed_label_is_tidied(monkeypatch: pytest.MonkeyPatch) -> None:
    def complete(self: IntellivueClient) -> None:
        self.keep_alive_time = 130.0
        self.monitor = {"bed_label": "ICU  4\x00\x00"}

    monkeypatch.setattr(IntellivueClient, "_complete_association", complete)
    source = MonitorSource("udp", timeout=1.0)
    source._complete_association()
    assert source.monitor == {"bed_label": "ICU 4"}
