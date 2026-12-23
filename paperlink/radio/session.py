"""One in-flight radio transmission at a time; owned by the radio worker."""
import logging
import time
from dataclasses import dataclass

from ..config import Config
from ..oepl.constants import PacketType
from ..oepl.mac import frame
from .base import Radio, TxResult

log = logging.getLogger(__name__)
TX_TIMEOUT_SECONDS = 1.0


@dataclass(frozen=True)
class PendingTransmission:
    token: int
    started: float
    kind: int
    mac: str


class RadioSession:
    def __init__(self, radio: Radio, config: Config, sequence: int = 0):
        self.radio = radio
        self.config = config
        self.sequence = sequence
        self.pending: PendingTransmission | None = None

    @property
    def busy(self) -> bool:
        return self.pending is not None

    def send(self, mac: str, kind: int, payload: bytes = b"") -> bool:
        if self.busy:
            log.debug("TX busy: %02x to %s", kind, mac)
            return False
        self.sequence = (self.sequence + 1) % 256
        data = frame(mac, self.config.ap_mac, self.sequence, kind, payload)
        token = self.radio.transmit(data, self.config.channel)
        self.pending = PendingTransmission(token, time.monotonic(), kind, mac)
        return True

    def confirm(self, result: TxResult) -> None:
        pending = self.pending
        if not pending or pending.token != result.token:
            return
        if result.status:
            log.warning("TX failed: %s", result.status)
        elif pending.kind != PacketType.BLOCK_PART:
            elapsed = (time.monotonic() - pending.started) * 1000
            log.info("TX %02x to %s OK (%.1f ms)", pending.kind, pending.mac, elapsed)
        self.pending = None

    def expire(self) -> None:
        if self.pending and time.monotonic() - self.pending.started > TX_TIMEOUT_SECONDS:
            log.warning("TX timeout: %s", self.pending)
            self.pending = None
