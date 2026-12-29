import logging

import pytest
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode

from intellivue_mqtt.mqtt import MqttPublisher


class FakeClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, str]] = []

    def publish(self, topic: str, payload: str, **kwargs: object) -> None:
        self.published.append((topic, payload))


def test_rejected_login_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    client = FakeClient()
    reason = ReasonCode(PacketTypes.CONNACK, "Not authorized")
    MqttPublisher("broker")._on_connect(client, None, None, reason, None)
    assert client.published == []
    assert "refused the connection: Not authorized" in caplog.text


def test_connected(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    client = FakeClient()
    reason = ReasonCode(PacketTypes.CONNACK, "Success")
    publisher = MqttPublisher("broker")
    publisher._on_connect(client, None, None, reason, None)
    # Online only once the monitor is associated, and again after a reconnect.
    publisher.set_available(True)
    publisher._on_connect(client, None, None, reason, None)
    assert client.published == [("intellivue/status", "offline"), ("intellivue/status", "online")]
    assert "connected to MQTT broker broker:1883" in caplog.text
