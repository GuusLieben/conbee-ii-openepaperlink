"""Serial HDLC transport and synchronous Spinel property transactions."""
import logging
import time
from collections import deque
from dataclasses import dataclass

from ..profiles import Profile
from .constants import GET, SET, IS, LAST_STATUS, PROPERTY_TIMEOUT_SECONDS
from .hdlc import HdlcDecoder, hdlc
from .integers import pack, unpack

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Message:
    tid: int
    property: int
    data: bytes


class SpinelTransport:
    def __init__(self, port: str, profile: Profile, serial_factory, trace: bool = False):
        self.trace = trace
        self.serial = serial_factory(
            port, profile.baudrate, timeout=0.002,
            rtscts=profile.rtscts, xonxoff=profile.xonxoff
        )
        self._tid = 0
        self._decoder = HdlcDecoder()
        self._frames: deque[bytes] = deque()
        try:
            self.serial.reset_input_buffer()
            self.serial.write(b"\x7e")
        except Exception:
            self.serial.close()
            raise

    def send(self, command: int, payload: bytes = b"") -> int:
        self._tid = self._tid % 15 + 1
        data = bytes([0x80 | self._tid]) + pack(command) + payload
        if self.trace:
            log.debug("Spinel TX %s", data.hex(" "))
        self.serial.write(hdlc(data))
        return self._tid

    def receive_message(self) -> Message | None:
        if not self._frames:
            data = self.serial.read(self.serial.in_waiting or 1)
            self._frames.extend(self._decoder.feed(data))
        while self._frames:
            data = self._frames.popleft()
            if self.trace:
                log.debug("Spinel RX %s", data.hex(" "))
            try:
                if data[0] & 0xF0 != 0x80:
                    continue
                command, offset = unpack(data, 1)
                prop, offset = unpack(data, offset)
                if command == IS:
                    return Message(data[0] & 15, prop, data[offset:])
            except (ValueError, IndexError):
                continue
        return None

    def request(self, command: int, prop: int, value: bytes = b"") -> bytes:
        tid = self.send(command, pack(prop) + value)
        deadline = time.monotonic() + PROPERTY_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            reply = self.receive_message()
            if not reply or reply.tid != tid:
                continue
            if reply.property == prop:
                return reply.data
            if reply.property == LAST_STATUS:
                status, _ = unpack(reply.data)
                if status == 0 and command == SET:
                    return b""
                raise RuntimeError(f"Property {prop:#x}: Spinel status {status}")
        raise TimeoutError(
            f"Property {prop:#x}: no response (check firmware, UART and flow control)"
        )

    def get(self, prop: int) -> bytes:
        return self.request(GET, prop)

    def set(self, prop: int, value: bytes) -> bytes:
        return self.request(SET, prop, value)

    def close(self) -> None:
        self.serial.close()
