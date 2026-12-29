"""The service against a minimal MQTT broker, with fake monitors."""

import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, ClassVar, Self

import pytest
from intellipy.client import AssociationError

from intellivue_mqtt import cli, service
from intellivue_mqtt.config import Config, MonitorConfig, MqttConfig
from intellivue_mqtt.mqtt import MqttPublisher


class Broker:
    """Accept MQTT 3.1.1 clients and record their publishes."""

    def __init__(self, tls: ssl.SSLContext | None = None) -> None:
        self.messages: list[tuple[str, str]] = []
        self.wills: list[str] = []
        self.clean_disconnects = 0
        self.connected = threading.Event()
        self._server = socket.create_server(("127.0.0.1", 0))
        if tls:
            self._server = tls.wrap_socket(self._server, server_side=True)
        self.port = self._server.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                conn = self._server.accept()[0]
            except OSError:  # a client which refused our certificate
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with conn, conn.makefile("rb") as stream:
            while head := stream.read(1):
                length = shift = 0
                while True:
                    byte = stream.read(1)[0]
                    length |= (byte & 0x7F) << shift
                    shift += 7
                    if not byte & 0x80:
                        break
                body = stream.read(length)
                kind, qos = head[0] >> 4, (head[0] >> 1) & 3
                if kind == 1:  # CONNECT: header, client id, topic of the will
                    fields = []
                    rest = body[10:]
                    while rest:
                        size = int.from_bytes(rest[:2], "big")
                        fields.append(rest[2 : 2 + size].decode())
                        rest = rest[2 + size :]
                    self.wills.append(fields[1])
                    conn.sendall(b"\x20\x02\x00\x00")
                elif kind == 3:  # PUBLISH
                    end = 2 + int.from_bytes(body[:2], "big")
                    topic = body[2:end].decode()
                    if qos:
                        conn.sendall(b"\x40\x02" + body[end : end + 2])
                        end += 2
                    self.messages.append((topic, body[end:].decode()))
                    self.connected.set()
                elif kind == 14:  # DISCONNECT
                    self.clean_disconnects += 1
                    return

    def payloads(self, topic: str) -> list[str]:
        return [payload for name, payload in self.messages if name == topic]


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


class FakeMonitor:
    """Monitors by host; a host which isn't listed doesn't answer."""

    ids: ClassVar[dict[str, str]] = {"one": "00:01", "two": "00:02"}
    sessions: ClassVar[dict[str, int]]
    closed: ClassVar[list[str]]
    broker: ClassVar[Broker]
    #: Called in each session: host, number of the session, and the stop event.
    script: ClassVar[Callable[[str, int, threading.Event], None]]
    keep_alive_time = 130.0

    def __init__(self, *args: Any, stop: threading.Event, **kwargs: Any) -> None:
        self.stop = stop
        self.host = ""
        self.monitor: dict[str, Any] = {}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.closed.append(self.host)

    def associate_direct(self, host: str, port: int) -> None:
        self.host = host
        if host not in self.ids:
            raise AssociationError("no answer")
        self.monitor = {"system_id": self.ids[host], "model": "M3046"}
        self.sessions[host] = self.sessions.get(host, 0) + 1

    def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
        status = f"intellivue/{self.ids[self.host].replace(':', '')}/status"
        wait_for(lambda: self.broker.payloads(status)[-1:] == ["online"])
        yield {
            "kind": "numeric",
            "label": "spo2",
            "handle": 7,
            "value": 97.0,
            "unit": "%",
            "valid": True,
        }
        type(self).script(self.host, self.sessions[self.host], self.stop)


@pytest.fixture
def broker(monkeypatch: pytest.MonkeyPatch) -> Iterator[Broker]:
    broker = Broker()
    FakeMonitor.broker = broker
    FakeMonitor.sessions = {}
    FakeMonitor.closed = []
    monkeypatch.setattr(service, "MonitorSource", FakeMonitor)
    previous = signal.signal(signal.SIGTERM, cli._terminate)
    yield broker
    signal.signal(signal.SIGTERM, previous)


def _config(broker: Broker, *hosts: str) -> Config:
    return Config(
        MqttConfig(host="127.0.0.1", port=broker.port),
        tuple(MonitorConfig(host=host, reconnect_delay=0.01) for host in hosts),
    )


def test_availability_follows_the_monitor(broker: Broker) -> None:
    def script(host: str, session: int, stop: threading.Event) -> None:
        if session == 2:
            os.kill(os.getpid(), signal.SIGTERM)
            assert stop.wait(5)

    FakeMonitor.script = script
    assert service.serve(_config(broker, "one")) == 0

    status = broker.payloads("intellivue/0001/status")
    # Between the sessions, and at the end.
    assert [s for i, s in enumerate(status) if i == 0 or s != status[i - 1]][-4:] == [
        "online",
        "offline",
        "online",
        "offline",
    ]
    assert broker.wills == ["intellivue/0001/status"]  # one connection for both sessions
    wait_for(lambda: broker.clean_disconnects == 1)
    assert "97.0" in broker.payloads("intellivue/0001/spo2_7")
    assert broker.payloads("homeassistant/sensor/intellivue_0001_spo2/config") == ["", ""]


def test_monitors_are_independent(broker: Broker) -> None:
    """One is off, one reconnects, and one streams on until SIGTERM."""

    def script(host: str, session: int, stop: threading.Event) -> None:
        if host == "one":
            assert stop.wait(5)  # streams through all sessions of the other
        elif session == 3:
            wait_for(lambda: broker.payloads("intellivue/0001/status")[-1:] == ["online"])
            os.kill(os.getpid(), signal.SIGTERM)
            assert stop.wait(5)

    FakeMonitor.script = script
    assert service.serve(_config(broker, "one", "off", "two")) == 0

    assert FakeMonitor.sessions["one"] == 1
    assert FakeMonitor.sessions["two"] == 3
    assert FakeMonitor.closed.count("off") >= 1
    # Each has its own Last Will, and is offline at the end.
    assert sorted(broker.wills) == ["intellivue/0001/status", "intellivue/0002/status"]
    assert broker.payloads("intellivue/0001/status")[-1] == "offline"
    assert broker.payloads("intellivue/0002/status")[-1] == "offline"
    wait_for(lambda: broker.clean_disconnects == 2)


def test_duration_ends_every_monitor(broker: Broker) -> None:
    FakeMonitor.script = lambda host, session, stop: None
    assert service.serve(_config(broker, "one", "two"), duration=1.0) == 0
    assert FakeMonitor.sessions == {"one": 1, "two": 1}


@pytest.mark.parametrize(
    ("hosts", "expected"), [(["one"], "Philips M3046A"), (["one", "two"], "Philips M3046A 0001")]
)
def test_device_name_has_the_address_only_among_several(
    broker: Broker, hosts: list[str], expected: str
) -> None:
    FakeMonitor.script = lambda host, session, stop: None
    assert service.serve(_config(broker, *hosts), duration=1.0) == 0
    topic = "homeassistant/sensor/intellivue_0001_spo2_7/config"
    wait_for(lambda: bool(broker.payloads(topic)))
    assert json.loads(broker.payloads(topic)[0])["device"]["name"] == expected


def test_stop_interrupts_a_silent_monitor() -> None:
    """The real source, waiting for an answer from an address without one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as silent:
        silent.bind(("127.0.0.1", 0))
        monitor = MonitorConfig(host="127.0.0.1", port=silent.getsockname()[1])
        stop = threading.Event()
        cfg = Config(MqttConfig(host="127.0.0.1"), (monitor,))
        worker = threading.Thread(target=service.MonitorWorker(cfg, monitor, stop).run)
        worker.start()
        assert silent.recvfrom(2048)[0]  # the association request
        start = time.monotonic()
        stop.set()
        worker.join(5)
        assert not worker.is_alive()
        assert time.monotonic() - start < 2


def test_invalid_configuration_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--mqtt-host", "broker", "--timeout", "0"]) == 2
    assert "monitor.timeout" in capsys.readouterr().err
    assert cli.main(["--config", "/nonexistent/config.toml"]) == 2
    assert cli.main(["--mqtt-host", "b", "--mqtt-tls", "--mqtt-ca-cert", "/nonexistent"]) == 2
    assert "mqtt.ca_cert" in capsys.readouterr().err


@pytest.fixture
def certificate(tmp_path: Path) -> Path:
    """A self-signed certificate for 127.0.0.1, with its key in one file."""
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    pem = tmp_path / "broker.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "2",
            "-subj",
            "/CN=test",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            "broker.pem",
            "-out",
            "ca.crt",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    with pem.open("a") as out:
        out.write((tmp_path / "ca.crt").read_text())
    return pem


def _tls_broker(certificate: Path) -> Broker:
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(certificate)
    return Broker(context)


def test_tls(certificate: Path) -> None:
    broker = _tls_broker(certificate)
    ca_cert = str(certificate.with_name("ca.crt"))
    publisher = MqttPublisher("127.0.0.1", broker.port, tls=True, ca_cert=ca_cert)
    publisher.connect()
    assert broker.connected.wait(5)
    publisher.close()
    assert broker.messages[0] == ("intellivue/status", "offline")


def test_tls_refuses_an_untrusted_broker(
    certificate: Path, caplog: pytest.LogCaptureFixture
) -> None:
    broker = _tls_broker(certificate)
    publisher = MqttPublisher("127.0.0.1", broker.port, username="u", password="p", tls=True)
    publisher.connect()
    deadline = time.monotonic() + 5
    while "unreachable" not in caplog.text and time.monotonic() < deadline:
        time.sleep(0.05)
    publisher.close()
    assert "certificate verify failed" in caplog.text
    assert not broker.connected.is_set()
