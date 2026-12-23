"""Radio driver: capability discovery, initialization and normalized events."""
import logging
import time

from ..base import RadioFrame, TxResult
from ..profiles import Profile, selected_profile
from .constants import (
    RESET, SET, LAST_STATUS, PROTOCOL_VERSION, NCP_VERSION, CAPS, HWADDR,
    PHY_ENABLED, PHY_CHAN, PHY_CHAN_SUPPORTED, MAC_RAW_STREAM_ENABLED,
    MAC_PROMISCUOUS_MODE, PHOSCON_RX_ON_WHEN_IDLE, STREAM_RAW,
    CAP_CONFIG_RADIO, CAP_MAC_RAW, RESET_STATUS_RANGE, PROPERTY_TIMEOUT_SECONDS,
)
from .integers import pack, unpack, packed_list
from .raw_frames import tx_payload, decode_raw
from .transport import SpinelTransport

log = logging.getLogger(__name__)


def find_port(profile: Profile) -> str:
    if profile.name != "conbee-ii":
        raise RuntimeError("Set OEPL_PORT explicitly for this radio profile")
    from serial.tools import list_ports

    for port in list_ports.comports():
        if (port.vid, port.pid) == (0x1CF1, 0x0030):
            return port.device
    raise RuntimeError("ConBee II not found; specify OEPL_PORT")


class SpinelRadio:
    def __init__(self, port: str | None = None, *, profile: Profile | None = None,
                 serial_factory=None, trace: bool = False):
        self.profile = profile or selected_profile()
        self.trace = trace
        self.port = port or find_port(self.profile)
        if serial_factory is None:
            import serial
            serial_factory = serial.Serial
        self.transport = SpinelTransport(self.port, self.profile, serial_factory, trace)
        self.info: dict = {}
        self.channel = 25
        log.info(
            "Radio profile %s: %s @ %d baud, RTS/CTS=%s, XON/XOFF=%s",
            self.profile.name, self.port, self.profile.baudrate,
            self.profile.rtscts, self.profile.xonxoff,
        )

    def get(self, prop: int) -> bytes:
        return self.transport.get(prop)

    def set(self, prop: int, value: bytes) -> bytes:
        return self.transport.set(prop, value)

    def reset(self) -> int:
        # Phoscon uses the proven stack reset; OpenThread uses platform reset.
        mode = b"\x02" if self.profile.dialect == "phoscon" else b"\x01"
        self.transport.send(RESET, mode)
        deadline = time.monotonic() + PROPERTY_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            reply = self.transport.receive_message()
            if reply and reply.tid == 0 and reply.property == LAST_STATUS:
                status, _ = unpack(reply.data)
                if status in RESET_STATUS_RANGE:
                    log.info("RCP reset status %d", status)
                    return status
        raise TimeoutError("Radio reset not acknowledged")

    def _firmware(self) -> str:
        return self.get(NCP_VERSION).rstrip(b"\0").decode(errors="replace")

    def _identity(self, firmware: str) -> dict:
        return {
            "firmware": firmware, "profile": self.profile.name,
            "port": self.port, "baudrate": self.profile.baudrate,
        }

    def probe(self, strict: bool = False) -> dict:
        """Read firmware and capability properties; no RF transmission."""
        info = self._identity(self._firmware())
        properties = (
            ("protocol_version", PROTOCOL_VERSION, packed_list),
            ("capabilities", CAPS, packed_list),
            ("hardware_address", HWADDR, bytes.hex),
            ("channels", PHY_CHAN_SUPPORTED, list),
        )
        for name, prop, decoder in properties:
            try:
                info[name] = decoder(self.get(prop))
            except (TimeoutError, RuntimeError, ValueError, IndexError) as exc:
                info[name + "_error"] = str(exc)
        self.info = info
        capabilities = set(info.get("capabilities", []))
        if strict and not ({CAP_MAC_RAW, CAP_CONFIG_RADIO} & capabilities):
            raise RuntimeError(f"RCP capability discovery did not report raw-radio support: {info}")
        return info

    def start(self, channel: int) -> str:
        if not 11 <= channel <= 26:
            raise ValueError("Channel must be within 11–26")
        self.channel = channel
        phoscon = self.profile.dialect == "phoscon"
        if phoscon:
            # Keep the proven startup sequence unchanged.
            firmware = self._firmware()
            self.reset()
            self.info = self._identity(firmware)
        else:
            self.reset()
            info = self.probe(strict=True)
            firmware = info["firmware"]
            if info.get("channels") and channel not in info["channels"]:
                raise RuntimeError(f"Channel {channel} not supported: {info['channels']}")
            log.info("OpenThread RCP capabilities: %s", info)

        sequence = [(PHY_ENABLED, 1), (PHY_CHAN, channel), (MAC_PROMISCUOUS_MODE, 2)]
        if phoscon:
            sequence.append((PHOSCON_RX_ON_WHEN_IDLE, 1))
        sequence.append((MAC_RAW_STREAM_ENABLED, 1))
        for prop, value in sequence:
            self.set(prop, bytes([value]))
        return firmware

    def receive(self) -> RadioFrame | TxResult | None:
        message = self.transport.receive_message()
        if not message:
            return None
        if message.tid == 0 and message.property == STREAM_RAW:
            frame = decode_raw(message.data, self.profile.dialect)
            if frame is None and self.trace:
                log.debug("Rejected raw frame: %s", message.data.hex(" "))
            return frame
        if message.property == LAST_STATUS:
            try:
                status, _ = unpack(message.data)
            except (IndexError, ValueError):
                return None
            if message.tid:
                return TxResult(message.tid, status)
            if status in RESET_STATUS_RANGE:
                raise RuntimeError(f"Unexpected RCP reset: {status}")
        return None

    def transmit(self, frame: bytes, channel: int) -> int:
        payload = tx_payload(frame, channel, self.profile.dialect)
        return self.transport.send(SET, pack(STREAM_RAW) + payload)

    def close(self) -> None:
        self.transport.close()
