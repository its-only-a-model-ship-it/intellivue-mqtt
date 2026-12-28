"""The monitor data source: intellipy's client, adapted for the M3046A."""

from __future__ import annotations

from typing import Any, Self

from intellipy.client import (
    MAX_MTU,
    POLL_PROFILE_WITH_ENUM,
    POLL_PROFILE_WITHOUT_ENUM,
    IntellivueClient,
)

from intellivue_mqtt.labels import scada_label

#: Standard IntelliVue data port when connecting directly (no discovery).
DEFAULT_DATA_PORT = 24105


class MonitorSource(IntellivueClient):
    """An :class:`IntellivueClient` that labels numerics by their ``SCADAType``.

    The M3046A does not emit ``NOM_ATTR_ID_LABEL``; intellipy therefore labels
    every numeric ``None`` on this device. We relabel from the ``SCADAType``
    field and expose the raw code alongside.
    """

    def __enter__(self) -> Self:
        return self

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
