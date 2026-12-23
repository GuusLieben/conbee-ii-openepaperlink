"""Radio profile, framing, metadata and driver tests without physical hardware."""
import os
import struct
import unittest
from unittest.mock import patch

from paperlink.oepl.mac import Packet, frame, parse
from paperlink.radio.base import RadioFrame, TxResult
from paperlink.radio.profiles import PROFILES, selected_profile
from paperlink.radio.spinel import SpinelRadio
from paperlink.radio.spinel.constants import STREAM_RAW
from paperlink.radio.spinel.hdlc import HdlcDecoder, hdlc
from paperlink.radio.spinel.integers import pack, unpack
from paperlink.radio.spinel.raw_frames import decode_raw, tx_payload

MAC = "0000033506733E1B"
AP = "0200000000000001"
PING = frame(AP, MAC, 1, 0xED)


def raw(metadata):
    psdu = PING + b"\0\0"
    return struct.pack("<H", len(psdu)) + psdu + metadata


def metadata(error=0, flags=0, tail=b""):
    phy = struct.pack("<BBQ", 25, 255, 12345)
    vendor = pack(error)
    return (
        struct.pack("<bbH", -37, -128, flags)
        + struct.pack("<H", len(phy)) + phy
        + struct.pack("<H", len(vendor)) + vendor + tail
    )


class FakeSerial:
    """Respond to framed commands using the same structure as an RCP."""
    def __init__(self, *args, **kwargs):
        self.input = bytearray()
        self.decoder = HdlcDecoder()
        self.commands = []
        self.closed = False
        self.options = kwargs
        self.args = args

    @property
    def in_waiting(self):
        return len(self.input)

    def reset_input_buffer(self):
        self.input.clear()

    def read(self, length):
        result = bytes(self.input[:length])
        del self.input[:length]
        return result

    def emit(self, tid, prop, value):
        self.input.extend(hdlc(bytes([0x80 | tid, 6]) + pack(prop) + value))

    def write(self, data):
        for message in self.decoder.feed(data):
            tid = message[0] & 15
            command, offset = unpack(message, 1)
            if command == 1:
                self.commands.append((command, None, message[offset:]))
                self.emit(0, 0, pack(113))
                continue

            key, offset = unpack(message, offset)
            value = message[offset:]
            self.commands.append((command, key, value))
            if command == 2:
                properties = {
                    1: b"\x04\x03",
                    2: b"test RCP\0",
                    5: pack(34) + pack(513),
                    8: b"\0" * 8,
                    0x22: bytes(range(11, 27)),
                }
                self.emit(tid, key, properties[key])
            elif key == STREAM_RAW:
                self.emit(tid, 0, b"\0\0\0")  # Status and extra TX fields.
            else:
                self.emit(tid, key, value)

    def close(self):
        self.closed = True


class RadioTests(unittest.TestCase):
    def test_profile_defaults(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(selected_profile().name, "conbee-ii")
            self.assertEqual(selected_profile().baudrate, 115200)
        environment = {
            "OEPL_RADIO_PROFILE": "sonoff-zbdongle-e",
            "OEPL_BAUDRATE": "",
            "OEPL_RTSCTS": "true",
        }
        with patch.dict(os.environ, environment, clear=True):
            self.assertEqual(selected_profile().baudrate, 460800)
            self.assertTrue(selected_profile().rtscts)

    def test_hdlc_split_escaped_and_bad_crc(self):
        data = bytes([0x81, 6, 0x71, 0x7D, 0x7E, 0x11, 0xF8])
        wire = hdlc(data)
        decoder = HdlcDecoder()
        decoded = []
        for byte in wire:
            decoded.extend(decoder.feed(bytes([byte])))
        self.assertEqual(decoded, [data])
        corrupted = bytearray(wire)
        corrupted[1] ^= 1
        self.assertEqual(list(HdlcDecoder().feed(corrupted)), [])

    def test_wire_tx(self):
        base = struct.pack("<H", len(PING) + 2) + PING + b"\0\0\x19\0\0\x01"
        self.assertEqual(tx_payload(PING, 25, "phoscon"), base)
        self.assertEqual(tx_payload(PING, 25, "openthread"), base + b"\0" * 11 + b"\x19")
        self.assertEqual(len(tx_payload(b"x" * 125, 25, "openthread")), 145)

    def test_metadata(self):
        phoscon = metadata(tail=b"\0" * 7)
        expected = RadioFrame(PING, 25, -37, 255)
        self.assertEqual(decode_raw(raw(phoscon), "phoscon"), expected)
        self.assertEqual(decode_raw(raw(metadata()), "openthread"), expected)
        self.assertEqual(parse(expected), Packet(MAC, 0xED, b"", -37, 255))
        self.assertIsNone(decode_raw(raw(metadata(flags=4)), "openthread"))
        self.assertIsNone(decode_raw(raw(metadata(error=7)), "openthread"))
        self.assertIsNone(decode_raw(raw(metadata()[:-1]), "openthread"))
        self.assertIsNone(decode_raw(raw(metadata()), "phoscon"))

    def test_startup_and_tx_events(self):
        for name in ("conbee-ii", "sonoff-zbdongle-e"):
            with self.subTest(name=name):
                radio = SpinelRadio("fake", profile=PROFILES[name], serial_factory=FakeSerial)
                serial = radio.transport.serial
                self.assertEqual(radio.start(25), "test RCP")
                actual = [key for command, key, value in serial.commands if command == 3]
                expected = (
                    [0x20, 0x21, 0x38, 0x3B, 0x37] if name == "conbee-ii"
                    else [0x20, 0x21, 0x38, 0x37]
                )
                self.assertEqual(actual, expected)
                self.assertEqual(serial.args[1], PROFILES[name].baudrate)
                token = radio.transmit(PING, 25)
                self.assertEqual(radio.receive(), TxResult(token, 0))
                tail = b"\0" * 7 if name == "conbee-ii" else b""
                serial.emit(0, STREAM_RAW, raw(metadata(tail=tail)))
                self.assertEqual(radio.receive(), RadioFrame(PING, 25, -37, 255))
                radio.close()
                self.assertTrue(serial.closed)


if __name__ == "__main__":
    unittest.main()
