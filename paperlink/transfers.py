"""Schedule OEPL block transfers and handle completion acknowledgments."""
import logging
import time
from collections import deque
from dataclasses import dataclass
from threading import Lock

from .image_queue import ImageQueue
from .models import TransferProgress
from .oepl.blocks import parts
from .oepl.constants import BLOCK_SIZE, BLOCK_WAIT_MS, PacketType
from .oepl.mac import Packet
from .oepl.packets import BlockRequest, block_ack
from .radio.session import RadioSession

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ActiveTransfer:
    mac: str
    version: bytes


class TransferManager:
    def __init__(self, jobs: ImageQueue):
        self.jobs = jobs
        # The radio thread is the sole owner of the transfer queue and active state.
        self._parts: deque[bytes] = deque()
        self._active: ActiveTransfer | None = None
        self._ready_at = 0.0
        self._progress: dict[str, TransferProgress] = {}
        self._progress_lock = Lock()

    def progress(self, mac: str) -> TransferProgress | None:
        with self._progress_lock:
            return self._progress.get(mac)

    def request_block(self, packet: Packet, session: RadioSession) -> None:
        request = BlockRequest.decode(packet.payload)
        if request is None:
            return
        job = self.jobs.get(packet.mac)
        if (
            not job or job.version != request.version
            or job.kind != request.data_type or session.busy
        ):
            log.warning("Block request ignored: %s block=%s job=%s busy=%s",
                        packet.mac, request.block_id, bool(job), session.busy)
            return
        if self._parts and self._active and self._active.mac != packet.mac:
            return

        requested_parts = list(parts(job.data, request.block_id, request.mask))
        if not session.send(packet.mac, PacketType.BLOCK_REQUEST_ACK, block_ack()):
            return

        with self._progress_lock:
            if self._active and self._active.mac != packet.mac:
                self._progress.pop(self._active.mac, None)
            self._progress[packet.mac] = TransferProgress(
                request.block_id + 1, (len(job.data) + BLOCK_SIZE - 1) // BLOCK_SIZE
            )
        self._parts = deque(requested_parts)
        self._active = ActiveTransfer(packet.mac, request.version)
        self._ready_at = time.monotonic() + BLOCK_WAIT_MS / 1000
        log.info("Block %s %s: %s parts", packet.mac, request.block_id, len(requested_parts))

    def complete(self, mac: str, session: RadioSession) -> None:
        if not session.send(mac, PacketType.XFER_COMPLETE_ACK):
            return
        active = self._active
        if not active or active.mac != mac:
            return
        self._parts.clear()
        if self.jobs.complete(mac, active.version):
            log.info("Transfer complete: %s", mac)
        with self._progress_lock:
            self._progress.pop(mac, None)
        self._active = None

    def tick(self, session: RadioSession) -> None:
        if session.busy or not self._parts or time.monotonic() < self._ready_at:
            return
        if self._active:
            part = self._parts[0]
            if session.send(self._active.mac, PacketType.BLOCK_PART, part):
                self._parts.popleft()

    def reset(self) -> None:
        # Persistent jobs remain pending and can be requested again after reconnect.
        self._parts.clear()
        self._active = None
        self._ready_at = 0
        with self._progress_lock:
            self._progress.clear()
