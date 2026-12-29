"""Type stubs for `intellipy.client`, restricted to what this project uses."""

from collections.abc import Iterator
from typing import Any

MAX_MTU: dict[str, int]
POLL_PROFILE_WITH_ENUM: str
POLL_PROFILE_WITHOUT_ENUM: str

class AssociationError(RuntimeError): ...

class IntellivueClient:
    transport: str
    timeout: float
    request_enumerations: bool
    associated: bool
    keep_alive_time: float
    monitor: dict[str, Any] | None
    socket: Any
    codec: Any

    def __init__(
        self,
        transport: str = "udp",
        portAddress: str | None = None,
        portNumber: int = 24005,
        timeout: float = 5.0,
        device: str | None = None,
        request_enumerations: bool = True,
    ) -> None: ...
    def associate(self) -> bool: ...
    def stream(
        self, duration: float | None = None, classes: Any = None
    ) -> Iterator[dict[str, Any]]: ...
    def close(self) -> None: ...
    def _numeric_sample(
        self, label: Any, handle: Any, timestamp: float, value: dict[str, Any]
    ) -> dict[str, Any]: ...
    def _parse_alarms(
        self, observation: dict[str, Any], timestamp: float
    ) -> Iterator[dict[str, Any]]: ...
    def _complete_association(self) -> None: ...
    def __enter__(self) -> IntellivueClient: ...
    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> bool: ...
    @property
    def demo_mode(self) -> bool | None: ...
