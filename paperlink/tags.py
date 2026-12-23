"""Tag registry and cached check-in settings."""
import threading
import time

from .models import TagSettings
from .oepl.constants import PacketType
from .oepl.mac import Packet
from .oepl.packets import CheckIn
from .storage import Repository


class TagRegistry:
    def __init__(self, repository: Repository):
        self.repository = repository
        self._settings: dict[str, TagSettings] = {}
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()

    def load(self) -> None:
        with self._write_lock:
            settings = self.repository.load_settings()
            with self._lock:
                self._settings = settings

    def interval(self, mac: str) -> int:
        with self._lock:
            return self._settings.get(mac, TagSettings()).interval

    def get(self, mac: str) -> dict | None:
        return self.repository.get_tag(mac)

    def list(self) -> list[dict]:
        return self.repository.list_tags()

    def record_check_in(self, packet: Packet) -> None:
        telemetry = (
            CheckIn.decode(packet.payload)
            if packet.kind == PacketType.AVAIL_DATA_REQ else None
        )
        self.repository.record_check_in(packet, time.time(), telemetry)

    def update_settings(self, mac: str, alias: str, interval: int) -> TagSettings:
        if not 1 <= interval <= 1440 or len(alias) > 80:
            raise ValueError("Invalid settings")
        if not self.get(mac):
            raise KeyError(mac)
        settings = TagSettings(alias, interval)
        with self._write_lock:
            self.repository.save_settings(mac, settings)
            with self._lock:
                self._settings[mac] = settings
        return settings
