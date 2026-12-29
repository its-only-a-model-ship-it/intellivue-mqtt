import pytest

from intellivue_mqtt.labels import scada_label


@pytest.mark.parametrize(
    ("scada", "expected"),
    [
        ("NOM_ECG_CARD_BEAT_RATE", "heart_rate"),
        ("NOM_RESP_RATE", "respiration_rate"),
        ("NOM_TEMP", "temperature"),
        ("NOM_PULS_RATE", "pulse_rate"),
        ("NOM_PULS_OXIM_SAT_O2", "spo2"),
        ("NOM_PRESS_BLD_NONINV_SYS", "nbp_systolic"),
        ("NOM_PRESS_BLD_NONINV_DIA", "nbp_diastolic"),
        ("NOM_PRESS_BLD_NONINV_MEAN", "nbp_mean"),
    ],
)
def test_known_scada_codes(scada: str, expected: str) -> None:
    assert scada_label(scada) == expected


def test_unknown_scada_falls_back_to_slug() -> None:
    assert scada_label("NOM_FOO_BAR") == "foo_bar"


def test_none_scada_is_unknown() -> None:
    assert scada_label(None) == "unknown"


def test_code_unknown_to_the_codec() -> None:
    assert scada_label(0xFEDC) == "scada_fedc"
