"""OEPL payloads: check-ins, image announcements and block requests."""
import hashlib
import struct
from dataclasses import dataclass

from .constants import BLOCK_WAIT_MS, DataType


def checksum(payload: bytes) -> bytes:
    return bytes([sum(payload) & 0xFF]) + payload


def version(data: bytes) -> bytes:
    # MD5 is the protocol's content version identifier, not authentication.
    return hashlib.md5(data).digest()[:8]


@dataclass(frozen=True)
class CheckIn:
    temperature: int
    battery: int
    hardware: int
    firmware: int | None

    @classmethod
    def decode(cls, payload: bytes) -> "CheckIn | None":
        if len(payload) < 9:
            return None
        _, _, _, temperature, battery, hardware, _, _ = struct.unpack_from(
            "<BBbbHBBB", payload
        )
        firmware = struct.unpack_from("<H", payload, 9)[0] if len(payload) >= 11 else None
        return cls(temperature, battery, hardware, firmware)


@dataclass(frozen=True)
class BlockRequest:
    version: bytes
    block_id: int
    data_type: int
    mask: bytes

    @classmethod
    def decode(cls, payload: bytes) -> "BlockRequest | None":
        if len(payload) < 17 or sum(payload[1:17]) & 0xFF != payload[0]:
            return None
        return cls(payload[1:9], payload[9], payload[10], payload[11:17])


def availability(data: bytes = b"", kind: int = DataType.NO_UPDATE,
                 interval: int = 1) -> bytes:
    payload = struct.pack(
        "<8sIBBH", version(data) if data else b"\0" * 8, len(data), kind, 0, interval
    )
    return checksum(payload)


def block_ack() -> bytes:
    return checksum(struct.pack("<H", BLOCK_WAIT_MS))
