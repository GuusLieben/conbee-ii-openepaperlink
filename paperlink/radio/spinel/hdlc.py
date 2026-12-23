"""Incremental HDLC framing and CRC validation."""
import struct
from collections.abc import Iterator

FLAG = 0x7E
ESCAPE = 0x7D
ESCAPED_BYTES = (FLAG, ESCAPE, 0x11, 0x13, 0xF8)
MAX_FRAME_SIZE = 1024
CRC_RESIDUE = 0xF0B8


def crc(data: bytes | bytearray) -> int:
    value = 0xFFFF
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0x8408 if value & 1 else 0)
    return value


def hdlc(data: bytes) -> bytes:
    data += struct.pack("<H", crc(data) ^ 0xFFFF)
    encoded = bytearray([FLAG])
    for byte in data:
        if byte in ESCAPED_BYTES:
            encoded.extend((ESCAPE, byte ^ 0x20))
        else:
            encoded.append(byte)
    encoded.append(FLAG)
    return bytes(encoded)


class HdlcDecoder:
    def __init__(self):
        self._buffer = bytearray()
        self._escaped = False
        self._in_frame = False

    def feed(self, data: bytes) -> Iterator[bytes]:
        for byte in data:
            if byte == FLAG:
                if (
                    self._in_frame
                    and not self._escaped
                    and len(self._buffer) >= 3
                    and crc(self._buffer) == CRC_RESIDUE
                ):
                    yield bytes(self._buffer[:-2])
                self._buffer.clear()
                self._escaped = False
                self._in_frame = True
            elif self._in_frame:
                if self._escaped:
                    self._buffer.append(byte ^ 0x20)
                    self._escaped = False
                elif byte == ESCAPE:
                    self._escaped = True
                else:
                    self._buffer.append(byte)
                if len(self._buffer) > MAX_FRAME_SIZE:
                    self._buffer.clear()
                    self._in_frame = False
