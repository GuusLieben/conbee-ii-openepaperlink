"""Probe a dedicated radio and optionally listen for OEPL frames.

Run as python -m tools.spinel_probe from the project directory.
"""
import argparse
import json
import logging
import os
import time

from paperlink.oepl.constants import PacketType
from paperlink.oepl.mac import parse
from paperlink.radio import RadioFrame, create_radio
from paperlink.radio.profiles import PROFILES, selected_profile
from paperlink.radio.spinel.constants import MAC_RAW_STREAM_ENABLED, PHY_ENABLED
from paperlink.radio.spinel.driver import SpinelRadio

PACKETS = {
    PacketType.PING, PacketType.AVAIL_DATA_SHORTREQ, PacketType.AVAIL_DATA_REQ,
    PacketType.BLOCK_REQUEST, PacketType.BLOCK_PARTIAL_REQUEST, PacketType.XFER_COMPLETE,
}


def listen(radio: SpinelRadio, channel: int, duration: float) -> None:
    print(f"Listening on channel {channel}; power-cycle a tag if needed.", flush=True)
    deadline = time.monotonic() + duration
    received = 0
    seen = set()
    while time.monotonic() < deadline:
        event = radio.receive()
        if not isinstance(event, RadioFrame):
            continue
        received += 1
        packet = parse(event)
        if packet and packet.kind in PACKETS:
            seen.add(packet.mac)
            print(
                f"{packet.mac} CH {event.channel} {packet.rssi} dBm "
                f"LQI {packet.lqi} {PacketType(packet.kind).name}",
                flush=True,
            )
    print(f"Received {received} radio frames; {len(seen)} unique OEPL tag(s).")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, help="Override OEPL_RADIO_PROFILE")
    parser.add_argument("--port", help="Override OEPL_PORT")
    parser.add_argument("--baudrate", type=int, help="Override OEPL_BAUDRATE")
    parser.add_argument(
        "--channel", type=int, choices=range(11, 27),
        default=int(os.getenv("OEPL_CHANNEL", "25")),
    )
    parser.add_argument("--listen", type=float, metavar="SECONDS",
                        help="After probing, initialize RX and listen passively")
    parser.add_argument("--verbose", action="store_true", help="Log raw Spinel messages")
    args = parser.parse_args()
    if args.listen is not None and args.listen <= 0:
        parser.error("--listen requires a positive duration")
    if args.baudrate:
        os.environ["OEPL_BAUDRATE"] = str(args.baudrate)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO)
    radio = None
    listening = False
    try:
        radio = create_radio(
            args.port or os.getenv("OEPL_PORT"),
            profile=selected_profile(args.profile), trace=args.verbose,
        )
        print(json.dumps(radio.probe(), indent=2), flush=True)
        if args.listen is not None:
            radio.start(args.channel)
            listening = True
            listen(radio, args.channel, args.listen)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        logging.error("%s", exc)
        return 1
    finally:
        if radio:
            if listening:
                for prop in (MAC_RAW_STREAM_ENABLED, PHY_ENABLED):
                    try:
                        radio.set(prop, b"\x00")
                    except Exception:
                        logging.warning("Could not disable property %#x", prop)
            radio.close()


if __name__ == "__main__":
    raise SystemExit(main())
