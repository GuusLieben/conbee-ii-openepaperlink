"""Spinel packed unsigned integers."""


def pack(value: int) -> bytes:
    if not 0 <= value < 2**32:
        raise ValueError("Invalid packed integer")
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    return bytes(result) + bytes([value])


def unpack(data: bytes, offset: int = 0) -> tuple[int, int]:
    value = 0
    for shift in range(0, 35, 7):
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            if value >= 2**32:
                break
            return value, offset
    raise ValueError("Invalid packed integer")


def packed_list(data: bytes) -> list[int]:
    result = []
    offset = 0
    while offset < len(data):
        value, offset = unpack(data, offset)
        result.append(value)
    return result
