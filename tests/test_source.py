import time

import pytest
from intellipy.client import IntellivueClient

from intellivue_mqtt.source import MonitorSource, _LivenessSocket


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
