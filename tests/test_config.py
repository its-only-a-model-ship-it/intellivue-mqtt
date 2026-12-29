from pathlib import Path

import pytest

from intellivue_mqtt.config import load_config, validate


def test_defaults() -> None:
    cfg = load_config()
    assert cfg.mqtt.host == ""
    assert cfg.mqtt.port == 1883
    assert cfg.mqtt.discovery_prefix == "homeassistant"
    assert cfg.mqtt.availability_topic == "intellivue/status"
    assert cfg.monitor.host is None
    assert cfg.monitor.port == 24105


def test_load_toml(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[mqtt]\nhost = "broker.lan"\nport = 1884\n'
        '[monitor]\nhost = "192.168.60.20"\nreconnect_delay = 7.5\n'
    )
    cfg = load_config(path)
    assert cfg.mqtt.host == "broker.lan"
    assert cfg.mqtt.port == 1884
    assert cfg.monitor.host == "192.168.60.20"
    assert cfg.monitor.reconnect_delay == 7.5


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
