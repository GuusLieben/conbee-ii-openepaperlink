"""OpenEPaperLink packet and image type identifiers."""
from enum import IntEnum

PAN_ID = 0x4447
BLOCK_SIZE = 4096
PART_SIZE = 99
MAX_PARTS = 42
BLOCK_WAIT_MS = 100


class PacketType(IntEnum):
    AVAIL_DATA_SHORTREQ = 0xE3
    BLOCK_REQUEST = 0xE4
    AVAIL_DATA_REQ = 0xE5
    AVAIL_DATA_INFO = 0xE6
    BLOCK_PARTIAL_REQUEST = 0xE7
    BLOCK_PART = 0xE8
    BLOCK_REQUEST_ACK = 0xE9
    XFER_COMPLETE = 0xEA
    XFER_COMPLETE_ACK = 0xEB
    PING = 0xED
    PONG = 0xEE


class DataType(IntEnum):
    NO_UPDATE = 0
    IMAGE_MONO = 0x20
    IMAGE_COLOR = 0x21
