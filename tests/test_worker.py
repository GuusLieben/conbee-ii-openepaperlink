"""Exercise the application path with normalized events and a fake radio."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paperlink.config import Config
from paperlink.images import EncodedImage
from paperlink.oepl.constants import PacketType
from paperlink.oepl.mac import frame
from paperlink.oepl.packets import availability, checksum, version
from paperlink.radio.base import RadioFrame, TxResult
from paperlink.radio.session import RadioSession
from paperlink.services import Services

MAC = "0000033506733E1B"
DATA = bytes(range(100))
KIND = 0x20


class FakeRadio:
    def __init__(self):
        self.sent = []

    def transmit(self, data, channel):
        self.sent.append((data, channel))
        return len(self.sent)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = Config(database=Path(folder.name) / "test.db")
        self.services = Services(self.config)
        self.services.initialize()
        self.radio = FakeRadio()
        self.session = RadioSession(self.radio, self.config)

    def incoming(self, kind, payload=b""):
        data = frame(self.config.ap_mac, MAC, 1, kind, payload)
        self.services.access_point.receive(
            RadioFrame(data, self.config.channel, -37, 255), self.session
        )

    def confirm(self):
        self.session.confirm(TxResult(self.session.pending.token, 0))

    def test_checkin_block_and_completion(self):
        self.services.jobs.enqueue(MAC, EncodedImage(DATA, KIND, b"preview"))
        self.incoming(PacketType.AVAIL_DATA_SHORTREQ)
        self.assertTrue(
            self.radio.sent[-1][0].endswith(b"\xe6" + availability(DATA, KIND))
        )
        self.confirm()
        request = checksum(version(DATA) + bytes([0, KIND]) + b"\x03\0\0\0\0\0")
        self.incoming(PacketType.BLOCK_REQUEST, request)
        self.assertEqual(self.radio.sent[-1][0][-4], PacketType.BLOCK_REQUEST_ACK)
        self.confirm()

        # Advance the scheduler's monotonic clock past the block preparation delay.
        with patch("paperlink.transfers.time.monotonic",
                   return_value=self.services.transfers._ready_at + 1):
            for _ in range(2):
                self.services.transfers.tick(self.session)
                self.assertEqual(self.radio.sent[-1][0][21], PacketType.BLOCK_PART)
                self.confirm()
        self.incoming(PacketType.XFER_COMPLETE)
        self.assertEqual(self.radio.sent[-1][0][-1], PacketType.XFER_COMPLETE_ACK)
        self.assertEqual(self.services.repository.completed_image(MAC), DATA)
        self.assertEqual(self.services.repository.get_preview(MAC, "current"), b"preview")
        self.assertIsNone(self.services.jobs.get(MAC))

    def test_response_precedes_database_write(self):
        self.services.jobs.enqueue(MAC, EncodedImage(DATA, KIND, b"preview"))

        def check_order(packet):
            self.assertTrue(self.radio.sent)
            self.assertEqual(self.radio.sent[-1][0][21], PacketType.AVAIL_DATA_INFO)

        with patch.object(self.services.tags, "record_check_in", side_effect=check_order):
            self.incoming(PacketType.AVAIL_DATA_REQ)

    def test_replacing_pending_job_does_not_complete_new_job(self):
        job = self.services.jobs.enqueue(MAC, EncodedImage(DATA, KIND, b"first"))
        self.services.jobs.enqueue(MAC, EncodedImage(b"new image", KIND, b"second"))
        self.assertFalse(self.services.jobs.complete(MAC, job.version))
        self.assertEqual(self.services.jobs.get(MAC).data, b"new image")
        self.assertEqual(self.services.repository.get_preview(MAC, "pending"), b"second")

    def test_reset_clears_progress_without_discarding_jobs(self):
        self.services.jobs.enqueue(MAC, EncodedImage(DATA, KIND, b"preview"))
        request = checksum(version(DATA) + bytes([0, KIND]) + b"\x03\0\0\0\0\0")
        self.incoming(PacketType.BLOCK_REQUEST, request)
        self.assertIsNotNone(self.services.transfers.progress(MAC))
        self.services.transfers.reset()
        self.assertIsNone(self.services.transfers.progress(MAC))
        self.assertIsNotNone(self.services.jobs.get(MAC))


if __name__ == "__main__":
    unittest.main()
