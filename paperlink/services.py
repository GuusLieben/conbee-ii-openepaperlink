"""Application services shared by the standalone API and legacy OEPL API."""
import logging
from dataclasses import asdict

from .access_point import AccessPoint
from .config import Config
from .image_queue import ImageQueue
from .images import prepare_upload
from .storage import Repository
from .tag_profiles import TAG_PROFILES, TagProfile
from .tags import TagRegistry
from .transfers import TransferManager
from .worker import RadioWorker

log = logging.getLogger(__name__)


class Services:
    """Compose the application and provide shared operations to the API."""
    def __init__(self, config: Config):
        self.config = config
        self.repository = Repository(config.database)
        self.tags = TagRegistry(self.repository)
        self.jobs = ImageQueue(self.repository)
        self.transfers = TransferManager(self.jobs)
        self.access_point = AccessPoint(config, self.tags, self.jobs, self.transfers)
        self.worker = RadioWorker(config, self.access_point)

    def initialize(self) -> None:
        self.repository.initialize()
        self.tags.load()
        self.jobs.load()

    def status(self) -> dict:
        return {
            "radio": self.worker.status,
            "channel": self.config.channel,
            "mac": self.config.ap_mac,
            "profile": self.config.radio_profile,
            "radio_info": self.worker.radio_info,
        }

    def list_tags(self) -> list[dict]:
        tags = self.tags.list()
        for tag in tags:
            progress = self.transfers.progress(tag["mac"])
            tag["progress"] = asdict(progress) if progress else None
        return tags

    def queue_image(self, mac: str, raw: bytes, *, color: bool = False,
                    width: int | None = None, height: int | None = None,
                    rotation: int = 270) -> dict:
        mac = mac.upper()
        tag = self.tags.get(mac)
        if not tag:
            raise KeyError(mac)
        profile = TAG_PROFILES.get(tag["hw"])
        if width and height:
            profile = TagProfile("Custom", width, height, rotation)
        if profile is None:
            raise ValueError("Unknown hardware: supply width, height and rotation")
        try:
            encoded = prepare_upload(raw, profile, color)
        except Exception as exc:
            # Convert image decoding/geometry errors, but not persistence errors.
            raise ValueError(str(exc)) from exc

        job = self.jobs.enqueue(mac, encoded)
        log.info("Queued image for %s: %s bytes, version=%s",
                 mac, len(job.data), job.version.hex())
        return {"state": "pending", "bytes": len(job.data), "version": job.version.hex()}
