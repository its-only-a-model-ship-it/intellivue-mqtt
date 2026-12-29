"""The long-running service: a worker thread for each monitor.

A worker has its own socket and its own connection to the broker, so a monitor
which is off, or fails, doesn't affect the others, and the Last Will of its
connection covers exactly its sensors.
"""

from __future__ import annotations

import logging
import threading
import time

from intellipy.client import AssociationError

from intellivue_mqtt.bridge import Bridge, device_slug
from intellivue_mqtt.config import Config, MonitorConfig
from intellivue_mqtt.discovery import availability_topic
from intellivue_mqtt.mqtt import MqttPublisher
from intellivue_mqtt.names import Names
from intellivue_mqtt.source import MonitorSource, StoppedError

log = logging.getLogger("intellivue_mqtt")

#: Longest wait for the workers to finish, inside the 10 s which Docker and the
#: Supervisor allow a container to stop.
STOP_TIMEOUT = 8.0


class MonitorWorker:
    """Keep one monitor connected and publish what it sends."""

    def __init__(self, cfg: Config, monitor: MonitorConfig, stop: threading.Event) -> None:
        self._cfg = cfg
        self._monitor = monitor
        self._stop = stop
        self._names = Names(cfg.names.language, cfg.names.file)
        self._slug: str | None = None
        self._publisher: MqttPublisher | None = None

    def run(self, duration: float | None = None) -> None:
        try:
            while not self._stop.is_set():
                self._run_session(duration)
                if duration is not None or self._stop.is_set():
                    break
                log.info("reconnecting to monitor in %.1f s", self._monitor.reconnect_delay)
                self._stop.wait(self._monitor.reconnect_delay)
        finally:
            if self._publisher is not None:
                self._publisher.close()

    def _run_session(self, duration: float | None) -> None:
        """Associate with the monitor and publish until the association ends."""
        monitor = self._monitor
        try:
            with MonitorSource(
                "udp",
                port_address=monitor.bind_host,
                port_number=monitor.local_port,
                timeout=monitor.timeout,
                stop=self._stop,
            ) as source:
                if monitor.host:
                    source.associate_direct(monitor.host, monitor.port)
                else:
                    source.associate()
                slug = device_slug(source.monitor)
                log.info(
                    "monitor associated (%s, %s); keep-alive timeout %.0f s",
                    (source.monitor or {}).get("model") or "unknown",
                    slug,
                    source.keep_alive_time,
                )
                if self._cfg.tags and slug not in self._cfg.tags:
                    log.warning("no tag for the monitor with the MAC address %s", slug)
                publisher = self._publisher_for(slug)
                bridge = Bridge(
                    publisher,
                    device_name=monitor.name,
                    tag=self._cfg.tags.get(slug),
                    names=self._names,
                    several_monitors=len(self._cfg.monitors) > 1,
                )
                publisher.set_available(True)
                try:
                    bridge.run(source, duration=duration)
                finally:
                    publisher.set_available(False)
        except StoppedError:
            pass
        except AssociationError as err:
            # The monitor refused or never answered the association handshake.
            # This is a normal, self-healing transient (e.g. the monitor still
            # holds a session from an unclean shutdown), so report it as a
            # single friendly line rather than an error with a traceback.
            log.warning("could not associate with the monitor: %s", err)
        except OSError as err:
            # Network trouble: no route, a name which doesn't resolve, port in use.
            log.warning("monitor connection failed: %s", err)
        except Exception:
            log.exception("monitor stream failed")

    def _publisher_for(self, slug: str) -> MqttPublisher:
        """The connection to the broker, which stays up between sessions.

        It starts when the monitor's id is known: the Last Will, fixed at the
        start of a connection, goes to a topic with that id.
        """
        if self._publisher is not None and self._slug == slug:
            return self._publisher
        if self._publisher is not None:  # another device at the same address
            self._publisher.close()
        mqtt = self._cfg.mqtt
        self._slug = slug
        self._publisher = MqttPublisher(
            mqtt.host,
            mqtt.port,
            username=mqtt.username,
            password=mqtt.password,
            discovery_prefix=mqtt.discovery_prefix,
            availability_topic=availability_topic(slug),
            tls=mqtt.tls,
            ca_cert=mqtt.ca_cert,
        )
        self._publisher.connect()
        return self._publisher


def serve(cfg: Config, duration: float | None = None) -> int:
    """Serve all monitors until interrupted, or each one for ``duration`` s."""
    stop = threading.Event()
    # Not Thread.join(): up to Python 3.12, a KeyboardInterrupt in it marks the
    # running thread as finished, and the program would exit without waiting.
    finished = [threading.Event() for _ in cfg.monitors]

    def work(monitor: MonitorConfig, done: threading.Event) -> None:
        try:
            MonitorWorker(cfg, monitor, stop).run(duration)
        finally:
            done.set()

    started: list[threading.Event] = []
    try:
        for monitor, done in zip(cfg.monitors, finished, strict=True):
            threading.Thread(
                target=work, args=(monitor, done), name=monitor.label, daemon=True
            ).start()
            started.append(done)
        for done in started:
            done.wait()
    except KeyboardInterrupt:
        log.info("interrupted")
        stop.set()
        deadline = time.monotonic() + STOP_TIMEOUT
        for done in started:
            done.wait(max(0.0, deadline - time.monotonic()))
    return 0
