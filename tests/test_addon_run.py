"""addon/run.sh: options and the Supervisor's MQTT service to environment."""

import json
import os
import re
import shutil
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from intellivue_mqtt.config import load_config, validate
from intellivue_mqtt.names import languages

RUN_SH = Path(__file__).parent.parent / "addon" / "run.sh"

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("bash", "curl", "jq")),
    reason="needs bash, curl and jq",
)


class Supervisor(HTTPServer):
    service: dict[str, Any] | None = None
    requests: list[tuple[str, str | None]]


class Handler(BaseHTTPRequestHandler):
    server: Supervisor

    def do_GET(self) -> None:
        self.server.requests.append((self.path, self.headers.get("Authorization")))
        service = self.server.service
        body = json.dumps(
            {"result": "ok", "data": service} if service else {"result": "error"}
        ).encode()
        self.send_response(200 if service else 400)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def supervisor() -> Iterator[Supervisor]:
    server = Supervisor(("127.0.0.1", 0), Handler)
    server.requests = []
    server.service = {
        "addon": "core_mosquitto",
        "host": "core-mosquitto",
        "port": 1883,
        "ssl": False,
        "username": "addons",
        "password": 'pa$$ "word',
    }
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def run(tmp_path: Path, supervisor: Supervisor, **options: Any) -> tuple[dict[str, str], str]:
    """Run run.sh with a stub bridge; return the bridge's environment and the log."""
    (tmp_path / "options.json").write_text(json.dumps(options))
    stub = tmp_path / "intellivue-mqtt"
    stub.write_text(f"#!/bin/sh\nenv -0 > {tmp_path}/env\n")
    stub.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("INTELLIVUE_")}
    env.update(
        PATH=f"{tmp_path}:{env['PATH']}",
        OPTIONS=str(tmp_path / "options.json"),
        SUPERVISOR_URL=f"http://127.0.0.1:{supervisor.server_port}",
        SUPERVISOR_TOKEN="token",
        no_proxy="127.0.0.1",
    )
    result = subprocess.run(
        ["bash", str(RUN_SH)], env=env, check=True, capture_output=True, text=True
    )
    pairs = (tmp_path / "env").read_text().split("\0")
    seen = dict(pair.split("=", 1) for pair in pairs if pair)
    return seen, result.stdout + result.stderr


@pytest.mark.parametrize("host", [None, "", "localhost", "127.0.0.1", "core-mosquitto"])
def test_login_from_supervisor(tmp_path: Path, supervisor: Supervisor, host: str | None) -> None:
    options = {} if host is None else {"mqtt_host": host}
    env, log = run(tmp_path, supervisor, **options)
    assert supervisor.requests == [("/services/mqtt", "Bearer token")]
    assert env["INTELLIVUE_MQTT_HOST"] == "localhost"
    assert env["INTELLIVUE_MQTT_PORT"] == "1883"
    assert env["INTELLIVUE_MQTT_USERNAME"] == "addons"
    assert env["INTELLIVUE_MQTT_PASSWORD"] == 'pa$$ "word'
    assert "word" not in log


def test_changed_host_port_is_kept(tmp_path: Path, supervisor: Supervisor) -> None:
    env, _ = run(tmp_path, supervisor, mqtt_port=1884)
    assert env["INTELLIVUE_MQTT_PORT"] == "1884"


def test_other_provider(tmp_path: Path, supervisor: Supervisor) -> None:
    supervisor.service = {"host": "192.0.2.5", "port": 1885, "username": "u", "password": "p"}
    env, _ = run(tmp_path, supervisor)
    assert env["INTELLIVUE_MQTT_HOST"] == "192.0.2.5"
    assert env["INTELLIVUE_MQTT_PORT"] == "1885"


def test_external_broker_never_gets_the_login(tmp_path: Path, supervisor: Supervisor) -> None:
    env, _ = run(tmp_path, supervisor, mqtt_host="broker.example")
    assert supervisor.requests == []
    assert env["INTELLIVUE_MQTT_HOST"] == "broker.example"
    assert env["INTELLIVUE_MQTT_USERNAME"] == ""


def test_own_login_wins(tmp_path: Path, supervisor: Supervisor) -> None:
    env, _ = run(
        tmp_path, supervisor, mqtt_host="localhost", mqtt_username="me", mqtt_password="mine"
    )
    assert supervisor.requests == []
    assert env["INTELLIVUE_MQTT_USERNAME"] == "me"
    assert env["INTELLIVUE_MQTT_PASSWORD"] == "mine"


def test_no_service(tmp_path: Path, supervisor: Supervisor) -> None:
    supervisor.service = None
    env, log = run(tmp_path, supervisor, mqtt_host="localhost")
    assert env["INTELLIVUE_MQTT_HOST"] == "localhost"
    assert env["INTELLIVUE_MQTT_USERNAME"] == ""
    assert "no MQTT service from the Supervisor" in log


def test_tls_is_off_by_default(tmp_path: Path, supervisor: Supervisor) -> None:
    env, _ = run(tmp_path, supervisor)
    assert env["INTELLIVUE_MQTT_TLS"] == "false"
    assert env["INTELLIVUE_MQTT_CA_CERT"] == ""


@pytest.mark.parametrize(
    ("name", "path"), [("ca.crt", "/ssl/ca.crt"), ("/ssl/my/ca.crt", "/ssl/my/ca.crt"), ("", "")]
)
def test_tls_options(tmp_path: Path, supervisor: Supervisor, name: str, path: str) -> None:
    env, _ = run(tmp_path, supervisor, mqtt_host="broker.example", mqtt_tls=True, mqtt_ca_cert=name)
    assert env["INTELLIVUE_MQTT_TLS"] == "true"
    assert env["INTELLIVUE_MQTT_CA_CERT"] == path


def test_tls_from_supervisor(tmp_path: Path, supervisor: Supervisor) -> None:
    supervisor.service = {"host": "broker.example", "port": 8883, "ssl": True}
    env, _ = run(tmp_path, supervisor)
    assert env["INTELLIVUE_MQTT_TLS"] == "true"


def test_names(tmp_path: Path, supervisor: Supervisor) -> None:
    env, _ = run(tmp_path, supervisor)
    assert (env["INTELLIVUE_NAMES_LANGUAGE"], env["INTELLIVUE_NAMES_FILE"]) == ("en", "")
    env, _ = run(tmp_path, supervisor, language="de", names_file="names.toml")
    assert env["INTELLIVUE_NAMES_LANGUAGE"] == "de"
    assert env["INTELLIVUE_NAMES_FILE"] == "/config/names.toml"


def test_languages_of_the_addon() -> None:
    """The add-on offers exactly the languages which come with the bridge."""
    config = (RUN_SH.parent / "config.yaml").read_text()
    match = re.search(r"language: list\((.*)\)", config)
    assert match is not None
    assert sorted(match[1].split("|")) == languages()


def test_monitors(tmp_path: Path, supervisor: Supervisor, monkeypatch: pytest.MonkeyPatch) -> None:
    def hosts(**options: Any) -> list[tuple[str | None, str | None]]:
        env, _ = run(tmp_path, supervisor, **options)
        for key, value in env.items():
            if key.startswith("INTELLIVUE_"):
                monkeypatch.setenv(key, value)
        cfg = load_config()
        validate(cfg)
        return [(monitor.name, monitor.host) for monitor in cfg.monitors]

    monitors = [{"host": "192.0.2.1", "name": 'Bett "1"'}, {"host": "192.0.2.2", "port": 24106}]
    assert hosts(monitors=monitors) == [('Bett "1"', "192.0.2.1"), (None, "192.0.2.2")]
    # The options of 0.1.5, saved by Home Assistant, go on working.
    assert hosts(monitor_host="192.0.2.3", monitor_port=24105) == [(None, "192.0.2.3")]
    assert hosts(monitors=[], monitor_host="") == [(None, None)]  # discovery


def test_tags(tmp_path: Path, supervisor: Supervisor) -> None:
    env, _ = run(tmp_path, supervisor)
    assert env["INTELLIVUE_TAGS"] == "[]"
    tags = [{"mac": "00:09:fb:0d:34:8a", "tag": "M3-07"}]
    env, _ = run(tmp_path, supervisor, tags=tags)
    assert json.loads(env["INTELLIVUE_TAGS"]) == tags
