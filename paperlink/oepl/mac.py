"""Encode and decode the unsecured IEEE 802.15.4 MAC frames used by OEPL."""
import struct
from dataclasses import dataclass

from ..radio.base import RadioFrame
from .constants import PAN_ID


@dataclass(frozen=True)
class Packet:
    mac: str
    kind: int
    payload: bytes
    rssi: int
    lqi: int


def parse(frame: RadioFrame) -> Packet | None:
    data = frame.data
    if len(data) < 5:
        return None

    control = struct.unpack_from("<H", data)[0]
    destination_mode = (control >> 10) & 3
    source_mode = (control >> 14) & 3
    version = (control >> 12) & 3
    if (
        control & 7 != 1
        or control & 8
        or version > 1
        or destination_mode not in (2, 3)
        or source_mode != 3
    ):
        return None

    destination_pan = struct.unpack_from("<H", data, 3)[0]
    offset = 5 + (2 if destination_mode == 2 else 8)
    if len(data) < offset + 9:
        return None

    source_pan = destination_pan
    if not control & 0x40:
        source_pan = struct.unpack_from("<H", data, offset)[0]
        offset += 2
    if PAN_ID not in (destination_pan, source_pan) or len(data) < offset + 9:
        return None

    return Packet(
        mac=data[offset:offset + 8][::-1].hex().upper(),
        kind=data[offset + 8],
        payload=data[offset + 9:],
        rssi=frame.rssi,
        lqi=frame.lqi,
    )


def frame(destination: str, source: str, sequence: int, kind: int,
          payload: bytes = b"") -> bytes:
    # Compressed PAN, extended destination/source addresses, no MAC ACK.
    header = struct.pack("<HBH", 0xCC41, sequence, PAN_ID)
    return (
        header + bytes.fromhex(destination)[::-1]
        + bytes.fromhex(source)[::-1] + bytes([kind]) + payload
    )
