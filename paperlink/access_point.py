"""Dispatch incoming OEPL packets; respond before performing telemetry I/O."""
import logging

from .config import Config
from .image_queue import ImageQueue
from .oepl.constants import PacketType
from .oepl.mac import parse
from .oepl.packets import availability
from .radio.base import RadioFrame
from .radio.session import RadioSession
from .tags import TagRegistry
from .transfers import TransferManager

log = logging.getLogger(__name__)


class AccessPoint:
    def __init__(self, config: Config, tags: TagRegistry, jobs: ImageQueue,
                 transfers: TransferManager):
        self.config = config
        self.tags = tags
        self.jobs = jobs
        self.transfers = transfers

    def receive(self, frame: RadioFrame, session: RadioSession) -> None:
        packet = parse(frame)
        if packet is None or packet.mac == self.config.ap_mac:
            return

        if packet.kind == PacketType.PING:
            session.send(packet.mac, PacketType.PONG, bytes([self.config.channel]))
        elif packet.kind in (PacketType.AVAIL_DATA_REQ, PacketType.AVAIL_DATA_SHORTREQ):
            job = self.jobs.get(packet.mac)
            interval = self.tags.interval(packet.mac)
            payload = (
                availability(job.data, job.kind, interval) if job
                else availability(interval=interval)
            )
            sent = session.send(packet.mac, PacketType.AVAIL_DATA_INFO, payload)
            log.info("Check-in %s: %s (%s)", packet.mac,
                     "offering image" if job else "no update",
                     "sent" if sent else "radio busy")
            # This ordering matters: tags listen only briefly after a request.
            self.tags.record_check_in(packet)
        elif packet.kind in (PacketType.BLOCK_REQUEST, PacketType.BLOCK_PARTIAL_REQUEST):
            self.transfers.request_block(packet, session)
        elif packet.kind == PacketType.XFER_COMPLETE:
            self.transfers.complete(packet.mac, session)
