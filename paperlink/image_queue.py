"""Persistent image jobs with a fast, thread-safe in-memory lookup cache."""
from threading import Lock

from .images import EncodedImage
from .models import ImageJob
from .storage import Repository


class ImageQueue:
    def __init__(self, repository: Repository):
        self.repository = repository
        self._jobs: dict[str, ImageJob] = {}
        self._cache_lock = Lock()
        # Serialize DB/cache mutations, without holding the cache lock over I/O.
        self._write_lock = Lock()

    def load(self) -> None:
        with self._write_lock:
            jobs = self.repository.pending_jobs()
            with self._cache_lock:
                self._jobs = jobs

    def get(self, mac: str) -> ImageJob | None:
        with self._cache_lock:
            return self._jobs.get(mac)

    def enqueue(self, mac: str, image: EncodedImage) -> ImageJob:
        job = ImageJob(image.data, image.kind)
        with self._write_lock:
            self.repository.save_image(mac, job, image.preview)
            with self._cache_lock:
                self._jobs[mac] = job
        return job

    def complete(self, mac: str, expected_version: bytes) -> bool:
        # A completion for an older transfer must not remove a newer upload.
        with self._write_lock:
            if not self.repository.complete_image(mac, expected_version):
                return False
            with self._cache_lock:
                job = self._jobs.get(mac)
                if job and job.version == expected_version:
                    self._jobs.pop(mac, None)
            return True
