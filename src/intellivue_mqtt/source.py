"""The monitor data source: intellipy's client, adapted for the M3046A."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any, Self

from intellipy.client import (
    MAX_MTU,
    POLL_PROFILE_WITH_ENUM,
    POLL_PROFILE_WITHOUT_ENUM,
    IntellivueClient,
)

from intellivue_mqtt.labels import scada_label

log = logging.getLogger("intellivue_mqtt")

#: Longest wait, in seconds, for the monitor to confirm the release. Well inside
#: the 10 s Docker and the Supervisor allow a container to stop.
RELEASE_TIMEOUT = 3.0

#: First bytes of the broadcast with which a monitor announces itself.
CONNECT_INDICATION = b"\x00\x00\x01\x00"

#: Standard IntelliVue data port when connecting directly (no discovery).
DEFAULT_DATA_PORT = 24105


#: ``AlertState`` bits, the most important one first.
ALARM_STATES = (
    ("AL_INHIBITED", 0x8000, "inhibited"),
    ("AL_SUSPENDED", 0x4000, "suspended"),
    ("AL_SILENCED_RESET", 0x1000, "silenced"),
    ("AL_LATCHED", 0x2000, "latched"),
)

#: ``MeasurementState`` bits which make a value invalid, most telling one first.
MEASUREMENT_PROBLEMS = (
    (0x2000, "unavailable"),
    (0x8000, "invalid"),
    (0x4000, "questionable"),
    (0x1000, "calibrating"),
    (0x0800, "test data"),
    (0x0400, "demo data"),
)
MEASUREMENT_ONGOING = 0x0020
MEASUREMENT_IN_ALARM = 0x0002
MEASUREMENT_ALARM_OFF = 0x0001

#: The monitor's own character for the asterisks marking an alarm's priority.
ALARM_ASTERISK = "\ue40d"


def alarm_state(value: str | int | None) -> str:
    """Name an ``AlertState``, of the monitor or of one alarm: the codec gives a flag's name or the bits."""
    for flag, bit, name in ALARM_STATES:
        if value == flag or (isinstance(value, int) and value & bit):
            return name
    return "on"


def alarm_priority(alert_type: str | int | None) -> str:
    """Priority from an ``AlertType`` such as ``MED_PRI_P_AL``."""
    names = {"LOW": "low", "MED": "medium", "HI": "high"}
    return names.get(str(alert_type).partition("_")[0], "unknown")


def measurement_attributes(sample: dict[str, Any]) -> dict[str, Any]:
    """What the monitor says about a value besides the value itself."""
    bits = sample["measurement_state"]
    problem = next((name for bit, name in MEASUREMENT_PROBLEMS if bits & bit), None)
    return {
        "object_number": sample["handle"],
        "source": sample["scada_type"],
        "status": problem or ("valid" if sample["valid"] else "no value"),
        "measuring": bool(bits & MEASUREMENT_ONGOING),
        "in_alarm": bool(bits & MEASUREMENT_IN_ALARM),
        "alarm_off": bool(bits & MEASUREMENT_ALARM_OFF),
    }


def tidy_text(text: str) -> str:
    """Tidy a text of the monitor: plain asterisks, no padding or private characters."""
    text = text.replace(ALARM_ASTERISK, "*")
    return " ".join(re.sub(r"[\x00-\x1f\ue000-\uf8ff]", " ", text).split())


#: Longest single wait for a packet, so that a stop is noticed soon.
RECEIVE_SLICE = 0.5


class StoppedError(OSError):
    """The bridge shuts down. An OSError ends intellipy's ``stream``."""


class _LivenessSocket:
    """Wrap intellipy's UDP socket to notice a monitor that has gone silent.

    The bridge answers the monitor's keep-alive polls well inside the
    negotiated association timeout, so hearing nothing for that long means the
    monitor is unreachable. :meth:`receive` then raises :class:`OSError`, which
    intellipy's ``stream`` loop treats as "stop streaming", handing control back
    to the reconnecting service loop.

    A connect indication doesn't count as a sign of life: a monitor which was
    switched off and on broadcasts it, but no longer knows the association.
    """

    def __init__(
        self,
        socket: Any,
        stale_after: Callable[[], float | None],
        on_gone: Callable[[float], None],
        *,
        timeout: float = 0.0,
        stop: threading.Event | None = None,
    ) -> None:
        self._socket = socket
        self._stale_after = stale_after
        self._on_gone = on_gone
        self._timeout = timeout
        self._stop = stop
        self._enabled = True
        self._last_seen = time.monotonic()

    @property
    def timeout(self) -> float:
        return self._timeout

    def set_timeout(self, timeout: float) -> None:
        self._timeout = timeout

    def receive(self) -> Any:
        try:
            data = self._receive()
        except TimeoutError:
            self._check_silence()
            raise
        if data.startswith(CONNECT_INDICATION):
            self._check_silence()
        else:
            self._last_seen = time.monotonic()
        return data

    def _receive(self) -> Any:
        """Wait up to the timeout, in slices to notice a stop."""
        deadline = time.monotonic() + self._timeout
        while True:
            if self._enabled and self._stop is not None and self._stop.is_set():
                raise StoppedError("the bridge shuts down")
            remaining = deadline - time.monotonic()
            if remaining > 0:
                self._socket.set_timeout(min(remaining, RECEIVE_SLICE))
            try:
                return self._socket.receive()
            except TimeoutError:
                if time.monotonic() >= deadline:
                    raise

    def _check_silence(self) -> None:
        if not self._enabled:
            return
        stale_after = self._stale_after()
        silent_for = time.monotonic() - self._last_seen
        if stale_after is not None and silent_for > stale_after:
            self._on_gone(silent_for)
            raise OSError("monitor stopped sending data") from None

    def disable(self) -> None:
        """Ignore silence and stop while the association is being torn down."""
        self._enabled = False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._socket, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._socket, name, value)


class MonitorSource(IntellivueClient):
    """An :class:`IntellivueClient` that labels numerics by their ``SCADAType``.

    The M3046A does not emit ``NOM_ATTR_ID_LABEL``; intellipy therefore labels
    every numeric ``None`` on this device. We relabel from the ``SCADAType``
    field and expose the raw code alongside.
    """

    def __init__(
        self,
        transport: str = "udp",
        port_address: str | None = None,
        port_number: int = 24005,
        timeout: float = 5.0,
        device: str | None = None,
        request_enumerations: bool = True,
        stop: threading.Event | None = None,
    ) -> None:
        super().__init__(
            transport=transport,
            portAddress=port_address,
            portNumber=port_number,
            timeout=timeout,
            device=device,
            request_enumerations=request_enumerations,
        )
        self._last_alarms: dict[Any, Any] = {}
        self.socket = _LivenessSocket(
            self.socket,
            self._stale_after,
            self._on_monitor_gone,
            timeout=timeout,
            stop=stop,
        )

    def __enter__(self) -> Self:
        return self

    def close(self) -> None:
        """Release the association without flagging the monitor as gone."""
        self.socket.disable()
        if self.associated:
            self.timeout = min(self.timeout, RELEASE_TIMEOUT)
            self.socket.set_timeout(self.timeout)
        super().close()

    def _complete_association(self) -> None:
        super()._complete_association()
        if self.monitor and self.monitor.get("bed_label"):
            self.monitor["bed_label"] = tidy_text(self.monitor["bed_label"]) or None
        # stream() sends keep-alives only between reads, so a read must not
        # block past the time the next one is due.
        self.socket.set_timeout(min(self.timeout, self.keep_alive_time / 3))

    def _stale_after(self) -> float | None:
        """Seconds of silence after which the monitor is considered gone.

        ``None`` before association (``keep_alive_time`` stays 0 until the
        monitor negotiates it). Afterwards the monitor's own association
        timeout: it aborts after that long without keep-alives, so silence that
        long means it is unreachable. The M3046A negotiates a slow poll period,
        which makes this 130 s.
        """
        if self.keep_alive_time <= 0:
            return None
        return self.keep_alive_time

    def _on_monitor_gone(self, silent_for: float) -> None:
        log.warning("monitor stopped sending data (%.0f s silent); reconnecting", silent_for)

    def _numeric_sample(
        self,
        label: Any,
        handle: Any,
        timestamp: float,
        value: dict[str, Any],
    ) -> dict[str, Any]:
        sample: dict[str, Any] = super()._numeric_sample(label, handle, timestamp, value)
        scada = value.get("SCADAType")
        sample["label"] = scada_label(scada)
        sample["scada_type"] = scada
        sample["attributes"] = measurement_attributes(sample)
        return sample

    def _parse_alarms(
        self, observation: dict[str, Any], timestamp: float
    ) -> Iterator[dict[str, Any]]:
        """Yield one ``alarms`` sample with everything the record says.

        intellipy yields a sample per active alarm, so the end of an alarm goes
        unnoticed. The record always lists all of them, and is sent about once
        a second. ``patient`` and ``technical`` list the alarms, or are None if
        the record doesn't have that list; ``state`` is the monitor's.
        """
        handle = observation.get("Handle")
        attributes = observation.get("AttributeList")
        if handle not in self._last_alarms or self._last_alarms[handle] != attributes:
            self._last_alarms[handle] = attributes
            log.debug("alarm record %s: %s", handle, attributes)

        present = (attributes or {}).get("AVAType", {})
        active: dict[str, list[dict[str, Any]]] = {"patient": [], "technical": []}
        for alarm in super()._parse_alarms(observation, timestamp):
            kind = alarm["label"].partition("_")[0]
            text = tidy_text(str(alarm["text"] or ""))
            state = alarm_state(alarm["state"])
            active[kind].append(
                {
                    "text": text or f"{alarm['source']} {alarm['code']}",
                    "source": alarm["source"],
                    "code": alarm["code"],
                    "priority": alarm_priority(alarm["alarm_type"]),
                    "state": "active" if state == "on" else state,
                }
            )

        condition = (
            present.get("NOM_ATTR_DEV_AL_COND", {})
            .get("AttributeValue", {})
            .get("DeviceAlertCondition")
        )
        yield {
            "kind": "alarms",
            "patient": active["patient"] if "NOM_ATTR_AL_MON_P_AL_LIST" in present else None,
            "technical": active["technical"] if "NOM_ATTR_AL_MON_T_AL_LIST" in present else None,
            "state": alarm_state(condition["device_alert_state"].get("AlertState"))
            if condition
            else None,
        }

    def associate_direct(self, host: str, port: int = DEFAULT_DATA_PORT) -> bool:
        """Associate with a monitor at a known address, without discovery.

        Broadcast discovery (:meth:`associate`) only works on the monitor's own
        L2 segment. When the bridge runs on another network it must connect
        directly to the monitor's data port instead.
        """
        self.socket.bind()
        self.socket.portAddress = host
        self.socket.portNumber = port

        mtu = MAX_MTU[self.transport]
        self.socket.send(
            self.codec.writeData(
                "AssociationRequest",
                {
                    "PollProfileExtOptions": (
                        POLL_PROFILE_WITH_ENUM
                        if self.request_enumerations
                        else POLL_PROFILE_WITHOUT_ENUM
                    ),
                    "max_mtu_rx": mtu,
                    "max_mtu_tx": mtu,
                },
            )
        )
        self._complete_association()
        self.associated = True
        return True
