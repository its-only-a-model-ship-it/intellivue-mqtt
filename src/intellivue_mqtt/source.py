"""The monitor data source: intellipy's client, adapted for the M3046A."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any, Self

from intellipy.client import (
    MAX_MTU,
    POLL_PROFILE_WITH_ENUM,
    POLL_PROFILE_WITHOUT_ENUM,
    IntellivueClient,
)

from intellivue_mqtt.labels import scada_label

log = logging.getLogger("intellivue_mqtt")

#: Standard IntelliVue data port when connecting directly (no discovery).
DEFAULT_DATA_PORT = 24105


class _LivenessSocket:
    """Wrap intellipy's UDP socket to notice a monitor that stops sending data.

    ``last_data`` returns the time of the last *decoded sample*, not the last
    packet: a monitor whose network is still up can keep broadcasting its
    connect indication while producing no measurements, and only actual data
    proves it is still alive. intellipy's ``stream`` loop treats a non-timeout
    ``OSError`` as "stop streaming", handing control back to the reconnecting
    service loop.
    """

    def __init__(
        self,
        socket: Any,
        stale_after: Callable[[], float | None],
        last_data: Callable[[], float | None],
        on_gone: Callable[[float], None],
    ) -> None:
        self._socket = socket
        self._stale_after = stale_after
        self._last_data = last_data
        self._on_gone = on_gone
        self._enabled = True

    def receive(self) -> Any:
        try:
            return self._socket.receive()
        except TimeoutError:
            if self._enabled:
                stale_after = self._stale_after()
                last_data = self._last_data()
                if stale_after is not None and last_data is not None:
                    silent_for = time.monotonic() - last_data
                    if silent_for > stale_after:
                        self._on_gone(silent_for)
                        raise OSError("monitor stopped sending data") from None
            raise

    def disable(self) -> None:
        """Stop detecting silence while the association is being torn down."""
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
    ) -> None:
        super().__init__(
            transport=transport,
            portAddress=port_address,
            portNumber=port_number,
            timeout=timeout,
            device=device,
            request_enumerations=request_enumerations,
        )
        self._last_data: float | None = None
        self.socket = _LivenessSocket(
            self.socket, self._stale_after, self._last_data_time, self._on_monitor_gone
        )

    def __enter__(self) -> Self:
        return self

    def close(self) -> None:
        """Release the association without flagging the monitor as gone."""
        self.socket.disable()
        super().close()

    def _stale_after(self) -> float | None:
        """Seconds without data after which the monitor is considered gone.

        ``None`` before association (``keep_alive_time`` stays 0 until the
        monitor negotiates it). The monitor sends numerics about once a second,
        so 30 s of silence is decisive without tripping on a slow poll.
        """
        if self.keep_alive_time <= 0:
            return None
        return 30.0

    def _last_data_time(self) -> float | None:
        """When the monitor last sent a decoded sample, or ``None`` if never."""
        return self._last_data

    def _on_monitor_gone(self, silent_for: float) -> None:
        log.warning("monitor stopped sending data (%.0f s silent); reconnecting", silent_for)

    def _numeric_sample(
        self,
        label: Any,
        handle: Any,
        timestamp: float,
        value: dict[str, Any],
    ) -> dict[str, Any]:
        self._last_data = time.monotonic()
        sample: dict[str, Any] = super()._numeric_sample(label, handle, timestamp, value)
        scada = value.get("SCADAType")
        sample["label"] = scada_label(scada)
        sample["scada_type"] = scada
        return sample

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
