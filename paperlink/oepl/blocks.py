"""Fragment image data into the protocol's requested block parts."""
import struct
from collections.abc import Iterator

from .constants import BLOCK_SIZE, MAX_PARTS, PART_SIZE
from .packets import checksum


def parts(data: bytes, block: int, mask: bytes) -> Iterator[bytes]:
    chunk = data[block * BLOCK_SIZE:(block + 1) * BLOCK_SIZE]
    if not chunk:
        return
    header = struct.pack("<HH", len(chunk), sum(chunk) & 0xFFFF)
    padded = (header + chunk).ljust(MAX_PARTS * PART_SIZE, b"\0")
    for index in range(MAX_PARTS):
        if mask[index // 8] & (1 << (index % 8)):
            start = index * PART_SIZE
            yield checksum(bytes([block, index]) + padded[start:start + PART_SIZE])
