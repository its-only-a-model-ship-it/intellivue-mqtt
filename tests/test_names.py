import tomllib
from pathlib import Path

import pytest

from intellivue_mqtt.config import load_config, validate
from intellivue_mqtt.labels import SCADA_LABELS
from intellivue_mqtt.names import _LOCALES, Names, languages

LABELS = {*SCADA_LABELS.values(), "alarm_state", "patient_alarms", "technical_alarms"}


@pytest.mark.parametrize("language", languages())
def test_language_is_complete(language: str) -> None:
    names = tomllib.loads((_LOCALES / f"{language}.toml").read_text(encoding="utf-8"))
    assert set(names["sensors"]) == LABELS


def test_names() -> None:
    assert Names().sensor("nbp_systolic", 33382) == "NBP systolic"
    assert Names().sensor("nbp_systolic", 33382, several=True) == "NBP systolic 33382"
    assert Names("de").sensor("temperature", 33562) == "Temperatur"
    assert Names("de").sensor("patient_alarms") == "Physiologische Alarme"
    assert Names("de").sensor("scada_fedc", 7) == "Scada fedc"  # in no file


def test_own_names(tmp_path: Path) -> None:
    file = tmp_path / "names.toml"
    file.write_text('[sensors]\ntemperature_33562 = "Hauttemperatur"\nheart_rate = "Puls"\n')
    names = Names("de", file)
    assert names.sensor("temperature", 33562) == "Hauttemperatur"
    assert names.sensor("temperature", 33562, several=True) == "Hauttemperatur"
    assert names.sensor("temperature", 33570, several=True) == "Temperatur 33570"
    assert names.sensor("heart_rate", 33423) == "Puls"
    assert names.sensor("spo2", 1) == "SpO₂"


@pytest.mark.parametrize("text", ["[sensors", "sensors = 1", "[sensors]\nspo2 = 2"])
def test_invalid_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    file = tmp_path / "names.toml"
    file.write_text(text)
    monkeypatch.setenv("INTELLIVUE_NAMES_FILE", str(file))
    with pytest.raises(ValueError, match=r"names\.toml"):
        validate(load_config())


def test_unknown_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTELLIVUE_NAMES_LANGUAGE", "../en")
    with pytest.raises(ValueError, match="unknown language"):
        validate(load_config())
