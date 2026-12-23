"""Radio events are independent of the serial protocol."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RadioFrame:
    data: bytes  # MAC frame without FCS
    channel: int
    rssi: int
    lqi: int


@dataclass(frozen=True)
class TxResult:
    token: int
    status: int  # zero on success, driver-specific otherwise


class Radio(Protocol):
    def start(self, channel: int) -> str: ...
    def receive(self) -> RadioFrame | TxResult | None: ...
    def transmit(self, frame: bytes, channel: int) -> int: ...
    def close(self) -> None: ...
