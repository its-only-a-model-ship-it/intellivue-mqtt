"""The service loop against a minimal MQTT broker, with a fake monitor."""

import shutil
import socket
import ssl
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Self

import pytest

from intellivue_mqtt import cli
from intellivue_mqtt.config import Config, MonitorConfig, MqttConfig
from intellivue_mqtt.mqtt import MqttPublisher


class Broker:
    """Accept one MQTT 3.1.1 client and record its publishes."""

    def __init__(self, tls: ssl.SSLContext | None = None) -> None:
        self.messages: list[tuple[str, str]] = []
        self.clean_disconnect = False
        self.connected = threading.Event()
        self._server = socket.create_server(("127.0.0.1", 0))
        if tls:
            self._server = tls.wrap_socket(self._server, server_side=True)
        self._server.settimeout(10)
        self.port = self._server.getsockname()[1]
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        with self._server, self._server.accept()[0] as conn, conn.makefile("rb") as stream:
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
                if kind == 1:  # CONNECT
                    conn.sendall(b"\x20\x02\x00\x00")
                elif kind == 3:  # PUBLISH
                    end = 2 + int.from_bytes(body[:2], "big")
                    topic = body[2:end].decode()
                    if qos:
                        conn.sendall(b"\x40\x02" + body[end : end + 2])
                        end += 2
                    self.messages.append((topic, body[end:].decode()))
                    # Now the client has seen the CONNACK.
                    self.connected.set()
                elif kind == 14:  # DISCONNECT
                    self.clean_disconnect = True
                    return


def test_availability_follows_the_monitor(monkeypatch: pytest.MonkeyPatch) -> None:
    broker = Broker()
    sessions: list[str] = []

    class FakeMonitor:
        monitor = {"system_id": "00:01", "model": "M3046"}  # noqa: RUF012
        keep_alive_time = 130.0

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            assert broker.connected.wait(5)

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> None:
            sessions.append("closed")

        def associate_direct(self, host: str, port: int) -> None:
            pass

        def stream(self, duration: float | None = None) -> Iterator[dict[str, Any]]:
            yield {
                "kind": "numeric",
                "label": "spo2",
                "handle": 7,
                "value": 97.0,
                "unit": "%",
                "valid": True,
            }
            if sessions:  # second session: SIGTERM arrives
                cli._terminate(15, None)

    monkeypatch.setattr(cli, "MonitorSource", FakeMonitor)
    cfg = Config(
        MqttConfig(host="127.0.0.1", port=broker.port),
        MonitorConfig(host="monitor", reconnect_delay=0.0),
    )
    assert cli.serve(cfg, None) == 0
    broker.thread.join(5)

    assert sessions == ["closed", "closed"]
    assert broker.clean_disconnect
    status = [payload for topic, payload in broker.messages if topic == "intellivue/status"]
    # On connect, two sessions, close.
    assert status == ["offline", "online", "offline", "online", "offline", "offline"]
    assert ("intellivue/0001/spo2_7", "97.0") in broker.messages
    assert ("homeassistant/sensor/intellivue_0001_spo2/config", "") in broker.messages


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


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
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
