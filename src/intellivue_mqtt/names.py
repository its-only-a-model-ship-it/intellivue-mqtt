"""Display names of the sensors, by language.

Only what people read is translated. Topics, ids and states stay the same in
every language, so that automations don't depend on it.
"""

from __future__ import annotations

import tomllib
from importlib import resources
from pathlib import Path
from typing import Any

DEFAULT_LANGUAGE = "en"

_LOCALES = resources.files("intellivue_mqtt") / "locales"


def languages() -> list[str]:
    """The languages which come with the bridge."""
    return sorted(
        entry.name.removesuffix(".toml")
        for entry in _LOCALES.iterdir()
        if entry.name.endswith(".toml")
    )


class Names:
    """Sensor names: English, overlaid by a language and by the user's file.

    Raises :class:`ValueError` or :class:`OSError` if they can't be loaded.
    """

    def __init__(self, language: str = DEFAULT_LANGUAGE, file: str | Path | None = None) -> None:
        if language not in languages():
            raise ValueError(f"unknown language {language!r}, not one of {', '.join(languages())}")
        self._names: dict[str, str] = {}
        for code in (DEFAULT_LANGUAGE, language):
            self._add((_LOCALES / f"{code}.toml").read_text(encoding="utf-8"), code)
        if file is not None:
            self._add(Path(file).read_text(encoding="utf-8"), str(file))

    def _add(self, text: str, origin: str) -> None:
        try:
            sensors: Any = tomllib.loads(text).get("sensors", {})
        except tomllib.TOMLDecodeError as err:
            raise ValueError(f"{origin}: {err}") from err
        if not isinstance(sensors, dict):
            raise ValueError(f"{origin}: [sensors] must be a table")
        for label, name in sensors.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{origin}: the name of {label} must be a text")
            self._names[label] = name.strip()

    def sensor(self, label: str, number: int | None = None, *, several: bool = False) -> str:
        """Name of a sensor; ``number`` is the monitor's object number.

        A name given to exactly this sensor (``temperature_33562``) is used as
        it is. Otherwise the number is appended if the monitor has ``several``
        sensors of this kind.
        """
        if number is not None and (own := self._names.get(f"{label}_{number}")):
            return own
        name = self._names.get(label) or label.replace("_", " ").capitalize()
        return f"{name} {number}" if several and number is not None else name
