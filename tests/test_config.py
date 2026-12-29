from pathlib import Path

import pytest

from intellivue_mqtt.cli import _apply_cli_overrides, build_parser
from intellivue_mqtt.config import MonitorConfig, load_config, validate


def test_defaults() -> None:
    cfg = load_config()
    assert cfg.mqtt.host == ""
    assert cfg.mqtt.port == 1883
    assert cfg.mqtt.discovery_prefix == "homeassistant"
    assert cfg.monitors[0].host is None
    assert cfg.monitors[0].port == 24105


def test_load_toml(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[mqtt]\nhost = "broker.lan"\nport = 1884\n'
        '[monitor]\nhost = "192.168.60.20"\nreconnect_delay = 7.5\n'
    )
    cfg = load_config(path)
    assert cfg.mqtt.host == "broker.lan"
    assert cfg.mqtt.port == 1884
    assert cfg.monitors[0].host == "192.168.60.20"
    assert cfg.monitors[0].reconnect_delay == 7.5


def test_env_overrides_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('[mqtt]\nhost = "file-host"\n')
    monkeypatch.setenv("INTELLIVUE_MQTT_HOST", "env-host")
    monkeypatch.setenv("INTELLIVUE_MQTT_PORT", "1234")
    cfg = load_config(path)
    assert cfg.mqtt.host == "env-host"
    assert cfg.mqtt.port == 1234


@pytest.mark.parametrize(
    "text",
    [
        "[mqtt]\nport = 0",
        "[monitor]\nport = 65536",
        "[mqtt]\ntls = 'maybe'",
        "[mqtt]\nca_cert = '/etc/ssl/ca.crt'",
        "[monitor]\ntimeout = 0",
        "[monitor]\ntimeout = nan",
        "[monitor]\nreconnect_delay = -1",
    ],
)
def test_validate_rejects(tmp_path: Path, text: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(text)
    with pytest.raises(ValueError):
        validate(load_config(path))


def test_validate_accepts_defaults() -> None:
    validate(load_config())


def test_tls_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    assert load_config().mqtt.tls is False
    monkeypatch.setenv("INTELLIVUE_MQTT_TLS", "true")
    assert load_config().mqtt.tls is True


MONITORS = """
[monitor]
timeout = 12.5
[[monitors]]
name = "Bed 1"
host = "192.0.2.1"
[[monitors]]
host = "192.0.2.2"
port = 24106
timeout = 5
"""


def test_several_monitors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "config.toml"
    path.write_text(MONITORS)
    cfg = load_config(path)
    validate(cfg)
    first, second = cfg.monitors
    # [monitor] has the defaults of all.
    assert (first.name, first.host, first.port, first.timeout) == (
        "Bed 1",
        "192.0.2.1",
        24105,
        12.5,
    )
    assert (second.name, second.host, second.port, second.timeout) == (
        None,
        "192.0.2.2",
        24106,
        5.0,
    )
    assert (first.label, second.label) == ("Bed 1", "192.0.2.2")

    monkeypatch.setenv("INTELLIVUE_MONITOR_HOST", "192.0.2.3")
    assert [monitor.host for monitor in load_config(path).monitors] == ["192.0.2.3"]
    monkeypatch.setenv("INTELLIVUE_MONITORS", '[{"host": "192.0.2.4", "name": ""}]')
    monitors = load_config(path).monitors
    assert [(monitor.host, monitor.name) for monitor in monitors] == [("192.0.2.4", None)]
    monkeypatch.setenv("INTELLIVUE_MONITORS", "[]")
    assert [monitor.host for monitor in load_config().monitors] == ["192.0.2.3"]


@pytest.mark.parametrize(
    ("monitors", "error"),
    [
        ('[{"host": "a"}, {"name": "b"}]', "needs a host"),
        ('[{"host": "a"}, {"host": "a"}]', "same host"),
        ('[{"host": "a", "name": "x"}, {"host": "b", "name": "x"}]', "same name"),
        ('[{"host": "a", "bind_port": 1}, {"host": "b", "bind_port": 1}]', "same bind_port"),
        ('[{"host": "a", "hots": "b"}]', "unknown setting of a monitor: hots"),
        ('[{"host": "a", "port": 0}]', "monitor.port"),
        ('["a"]', "must be a table"),
        ("{}", "must be a list"),
        ("[", "Expecting value"),
    ],
)
def test_invalid_monitors(monkeypatch: pytest.MonkeyPatch, monitors: str, error: str) -> None:
    monkeypatch.setenv("INTELLIVUE_MONITORS", monitors)
    with pytest.raises(ValueError, match=error):
        validate(load_config())


def test_local_port() -> None:
    assert MonitorConfig().local_port == 24005  # where monitors announce themselves
    assert MonitorConfig(host="a").local_port == 0  # any free one
    assert MonitorConfig(host="a", bind_port=24005).local_port == 24005


def test_monitors_from_the_command_line() -> None:
    args = build_parser().parse_args(
        ["--monitor-host", "a", "--monitor-host", "b", "--timeout", "3"]
    )
    monitors = _apply_cli_overrides(load_config(), args).monitors
    assert [(monitor.host, monitor.timeout) for monitor in monitors] == [("a", 3.0), ("b", 3.0)]


def test_tags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert load_config().tags == {}
    path = tmp_path / "config.toml"
    path.write_text('[tags]\n"00:09:FB:0D:34:8A" = "M3-07"\n"0009fb0d348b" = "M3-08"\n')
    expected = {"0009fb0d348a": "M3-07", "0009fb0d348b": "M3-08"}
    assert load_config(path).tags == expected
    # The options of the CLI leave them alone.
    assert _apply_cli_overrides(load_config(path), build_parser().parse_args([])).tags == expected
    # The add-on's list.
    monkeypatch.setenv("INTELLIVUE_TAGS", '[{"mac": "00-09-fb-0d-34-8a", "tag": "M3-09"}]')
    assert load_config(path).tags == {"0009fb0d348a": "M3-09"}


@pytest.mark.parametrize(
    ("tags", "error"),
    [
        ('{"00:09": "a"}', "not a MAC address"),
        ('{"0009fb0d348a": "a", "00:09:fb:0d:34:8a": "b"}', "listed twice"),
        ('{"0009fb0d348a": "a", "0009fb0d348b": "a"}', "a is given to two monitors"),
        ('{"0009fb0d348a": " "}', "has no tag"),
        ('[{"mac": "0009fb0d348a"}]', "must be a table"),
    ],
)
def test_invalid_tags(monkeypatch: pytest.MonkeyPatch, tags: str, error: str) -> None:
    monkeypatch.setenv("INTELLIVUE_TAGS", tags)
    with pytest.raises(ValueError, match=error):
        load_config()
