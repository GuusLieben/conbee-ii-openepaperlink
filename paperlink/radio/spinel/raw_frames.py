"""Phoscon and OpenThread raw radio metadata codecs."""
import struct

from ..base import RadioFrame
from .integers import unpack

# Bit flags: radio transmitted the frame, or received a bad FCS.
REJECTED_FLAGS = 0x0001 | 0x0004


def tx_payload(frame: bytes, channel: int, dialect: str) -> bytes:
    if not 11 <= channel <= 26 or not 1 <= len(frame) <= 125:
        raise ValueError("Invalid IEEE 802.15.4 channel or frame length")
    psdu = frame + b"\0\0"  # Radio computes the FCS.
    # Channel, zero CSMA backoffs, zero retries, CSMA enabled.
    result = struct.pack("<H", len(psdu)) + psdu + bytes([channel, 0, 0, 1])
    if dialect == "openthread":
        # No header mutation, retransmission, security offload or scheduled TX.
        result += struct.pack("<BBB I I B", 0, 0, 0, 0, 0, channel)
    elif dialect != "phoscon":
        raise ValueError(f"Unknown Spinel dialect: {dialect}")
    return result


def _decode_phoscon(data: bytes, metadata: bytes) -> RadioFrame | None:
    # Preserve the exact metadata checks used in the working version.
    if len(metadata) < 26:
        return None
    flags = int.from_bytes(metadata[2:4], "little")
    if flags & REJECTED_FLAGS or metadata[18]:
        return None
    rssi = struct.unpack_from("<b", metadata)[0]
    return RadioFrame(data, metadata[6], rssi, metadata[7])


def _decode_openthread(data: bytes, metadata: bytes) -> RadioFrame | None:
    if len(metadata) < 6:
        return None
    rssi, _, flags, phy_len = struct.unpack_from("<bbHH", metadata)
    if flags & REJECTED_FLAGS or phy_len < 2 or len(metadata) < 6 + phy_len + 2:
        return None
    channel, lqi = metadata[6:8]
    vendor_offset = 6 + phy_len
    vendor_len = int.from_bytes(metadata[vendor_offset:vendor_offset + 2], "little")
    start = vendor_offset + 2
    if vendor_len < 1 or len(metadata) < start + vendor_len:
        return None
    try:
        error, _ = unpack(metadata[start:start + vendor_len])
    except (ValueError, IndexError):
        return None
    if error or not 11 <= channel <= 26:
        return None
    return RadioFrame(data, channel, rssi, lqi)


def decode_raw(value: bytes, dialect: str) -> RadioFrame | None:
    """Strip the FCS and reject failed or malformed receptions."""
    if len(value) < 2:
        return None
    length = int.from_bytes(value[:2], "little")
    if not 5 <= length <= 127 or len(value) < 2 + length:
        return None
    data = value[2:2 + length - 2]
    metadata = value[2 + length:]
    if dialect == "phoscon":
        return _decode_phoscon(data, metadata)
    if dialect == "openthread":
        return _decode_openthread(data, metadata)
    raise ValueError(f"Unknown Spinel dialect: {dialect}")
