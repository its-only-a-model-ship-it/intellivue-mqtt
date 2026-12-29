"""MQTT publishing via paho-mqtt."""

from __future__ import annotations

import contextlib
import json
import logging
import ssl
import sys
import threading
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

log = logging.getLogger(__name__)


class MqttPublisher:
    """Publish monitor samples to a broker with Home Assistant discovery.

    State values are published with QoS 0 (ephemeral; dropped while the broker
    is unreachable). Discovery configs are published with QoS 1 + retain so they
    are delivered once the broker returns and survive restarts.

    The availability topic says whether live data is flowing: "online" only
    while the monitor is associated (:meth:`set_available`). A Last Will and
    Testament covers a crash; ``on_connect`` restores the current state after
    a reconnect to the broker.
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
        tls: bool = False,
        ca_cert: str | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._discovery_prefix = discovery_prefix
        self._availability_topic = availability_topic
        self._client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.will_set(availability_topic, payload="offline", qos=1, retain=True)
        self._client.on_connect = self._on_connect
        self._client.on_connect_fail = self._on_connect_fail
        self._client.on_disconnect = self._on_disconnect
        # Set by the service loop, read by paho's network thread.
        self._lock = threading.Lock()
        self._available = False
        self._unreachable_logged = False
        if username is not None:
            self._client.username_pw_set(username, password)
        if tls:
            # Verifies the broker's certificate and host name.
            self._client.tls_set_context(ssl.create_default_context(cafile=ca_cert))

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
        self._unreachable_logged = False
        with self._lock:
            self._publish_availability(client)

    def _on_connect_fail(self, client: Any, userdata: Any) -> None:
        # Called for every attempt; one line per outage is enough.
        if not self._unreachable_logged:
            self._unreachable_logged = True
            log.warning(
                "MQTT broker %s:%d unreachable (%s); retrying in the background",
                self._host,
                self._port,
                sys.exc_info()[1],  # paho calls this from its except clause
            )

    def _on_disconnect(
        self,
        client: Any,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        if reason_code.is_failure:
            log.warning("lost the connection to the MQTT broker: %s", reason_code)

    def _publish_availability(self, client: Any) -> Any:
        payload = "online" if self._available else "offline"
        return client.publish(self._availability_topic, payload, qos=1, retain=True)

    def set_available(self, available: bool) -> None:
        """Tell Home Assistant whether live data from the monitor is flowing."""
        with self._lock:
            self._available = available
            # Otherwise on_connect publishes it; queued messages could arrive
            # after it, out of date.
            if self._client.is_connected():
                self._publish_availability(self._client)

    def connect(self) -> None:
        """Connect in the background; paho retries until the broker answers."""
        self._client.connect_async(self._host, self._port, keepalive=60)
        self._client.loop_start()

    def publish_state(self, topic: str, payload: str | float | None) -> None:
        data: str | float = "" if payload is None else payload
        self._client.publish(topic, data, qos=0)

    def publish_discovery(self, object_id: str, config: dict[str, Any]) -> None:
        topic = f"{self._discovery_prefix}/sensor/{object_id}/config"
        self._client.publish(topic, json.dumps(config), qos=1, retain=True)

    def remove_discovery(self, object_id: str) -> None:
        """Make Home Assistant drop a sensor: clear its retained config."""
        topic = f"{self._discovery_prefix}/sensor/{object_id}/config"
        self._client.publish(topic, "", qos=1, retain=True)

    def close(self) -> None:
        """Mark the sensors unavailable and disconnect.

        A clean disconnect discards the Last Will, so "offline" must be
        published explicitly.
        """
        with self._lock:
            self._available = False
            info = self._publish_availability(self._client) if self._client.is_connected() else None
        if info is not None:
            # The connection may be lost meanwhile: then the Last Will applies.
            with contextlib.suppress(RuntimeError, ValueError):
                info.wait_for_publish(timeout=2.0)
        self._client.disconnect()
        self._client.loop_stop()
