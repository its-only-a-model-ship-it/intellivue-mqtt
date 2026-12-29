"""Map ISO/IEEE 11073 ``SCADAType`` codes to friendly, stable names.

The Philips M3046A (IntelliVue M-series) does not emit ``NOM_ATTR_ID_LABEL``.
The physiological identity of each numeric value is carried in the ``SCADAType``
field of the ``NuObsValue`` instead, so the bridge derives sensor names from it.
"""

from __future__ import annotations

#: SCADAType nomenclature code -> snake_case name used as the sensor key,
#: the MQTT topic and the Home Assistant entity id suffix.
SCADA_LABELS: dict[str, str] = {
    "NOM_ECG_CARD_BEAT_RATE": "heart_rate",
    "NOM_RESP_RATE": "respiration_rate",
    "NOM_TEMP": "temperature",
    "NOM_PULS_RATE": "pulse_rate",
    "NOM_PLETH_PULS_RATE": "pulse_rate_pleth",
    "NOM_PULS_OXIM_SAT_O2": "spo2",
    "NOM_PULS_OXIM_PERF_REL": "perfusion_index",
    "NOM_PRESS_BLD_NONINV": "nbp",
    "NOM_PRESS_BLD_NONINV_SYS": "nbp_systolic",
    "NOM_PRESS_BLD_NONINV_DIA": "nbp_diastolic",
    "NOM_PRESS_BLD_NONINV_MEAN": "nbp_mean",
    "NOM_PRESS_BLD_NONINV_PULS_RATE": "nbp_pulse_rate",
    "NOM_PRESS_BLD_ART": "art",
    "NOM_PRESS_BLD_ART_SYS": "art_systolic",
    "NOM_PRESS_BLD_ART_DIA": "art_diastolic",
    "NOM_PRESS_BLD_ART_MEAN": "art_mean",
    "NOM_PRESS_BLD_ART_ABP": "abp",
    "NOM_PRESS_BLD_ART_ABP_SYS": "abp_systolic",
    "NOM_PRESS_BLD_ART_ABP_DIA": "abp_diastolic",
    "NOM_PRESS_BLD_ART_ABP_MEAN": "abp_mean",
    "NOM_AWAY_CO2_ET": "etco2",
    "NOM_AWAY_CO2_INSP_MIN": "insp_co2",
    "NOM_AWAY_RESP_RATE": "respiration_rate_co2",
}


def scada_label(scada_type: str | int | None) -> str:
    """Return a stable snake_case label for a ``SCADAType`` code.

    Known vital-sign codes map to friendly names; anything else falls back to
    the code with its ``NOM_`` prefix stripped (``NOM_FOO_BAR`` -> ``foo_bar``),
    so an unknown signal is never silently dropped. The codec leaves a code
    missing from its own table as an integer, which becomes ``scada_<hex>``.
    """
    if isinstance(scada_type, int):
        return f"scada_{scada_type:04x}"
    if not scada_type:
        return "unknown"
    if scada_type in SCADA_LABELS:
        return SCADA_LABELS[scada_type]
    name = scada_type.removeprefix("NOM_").lower()
    return name or "unknown"
