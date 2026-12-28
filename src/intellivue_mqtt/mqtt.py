"""MQTT publishing via paho-mqtt."""

from __future__ import annotations

import json
import logging
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion, MQTTErrorCode

log = logging.getLogger(__name__)


class MqttPublisher:
    """Publish monitor samples to a broker with Home Assistant discovery.

    State values are published with QoS 0 (ephemeral; dropped while the broker
    is unreachable). Discovery configs are published with QoS 1 + retain so they
    are delivered once the broker returns and survive restarts. A Last Will and
    Testament marks the bridge offline if it crashes; an ``on_connect`` callback
    marks it online again.
    """

    def __init__(
        self,
        host: str,
        port: int = 1883,
        *,
        username: str | None = None,
        password: str | None = None,
        discovery_prefix: str = "homeassistant",
        availability_topic: str = "intellivue/status",
    ) -> None:
        self._host = host
        self._port = port
        self._discovery_prefix = discovery_prefix
        self._availability_topic = availability_topic
        self._client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.will_set(availability_topic, payload="offline", qos=1, retain=True)
        self._client.on_connect = self._on_connect
        if username is not None:
            self._client.username_pw_set(username, password)

    def _on_connect(
        self,
        client: Any,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        if reason_code.is_failure:
            log.warning(
                "MQTT broker %s:%d refused the connection: %s (check username and password)",
                self._host,
                self._port,
                reason_code,
            )
            return
        log.info("connected to MQTT broker %s:%d", self._host, self._port)
        client.publish(self._availability_topic, "online", qos=1, retain=True)

    def connect(self) -> None:
        self._client.loop_start()
        try:
            rc = self._client.connect(self._host, self._port, keepalive=60)
        except OSError:
            rc = MQTTErrorCode.MQTT_ERR_NO_CONN
        if rc != MQTTErrorCode.MQTT_ERR_SUCCESS:
            log.warning(
                "MQTT broker %s:%d unreachable; retrying in the background",
                self._host,
                self._port,
            )

    def publish_state(self, topic: str, payload: str | float | None) -> None:
        data: str | float = "" if payload is None else payload
        self._client.publish(topic, data, qos=0)

    def publish_discovery(self, object_id: str, config: dict[str, Any]) -> None:
        topic = f"{self._discovery_prefix}/sensor/{object_id}/config"
        self._client.publish(topic, json.dumps(config), qos=1, retain=True)

    def close(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()
