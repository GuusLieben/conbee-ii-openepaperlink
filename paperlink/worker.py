"""Radio worker lifecycle and reconnect loop."""
import logging
from threading import Event, Thread

from .access_point import AccessPoint
from .config import Config
from .radio import create_radio, selected_profile
from .radio.base import Radio, RadioFrame, TxResult
from .radio.session import RadioSession

log = logging.getLogger(__name__)
RECONNECT_SECONDS = 2


class RadioWorker:
    def __init__(self, config: Config, access_point: AccessPoint):
        self.config = config
        self.access_point = access_point
        self.status = "starting"
        self.radio: Radio | None = None
        self._stop = Event()
        self._sequence = 0
        self._thread: Thread | None = None

    @property
    def radio_info(self) -> dict:
        return getattr(self.radio, "info", {})

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("Radio worker already running")
        self._stop.clear()
        self._thread = Thread(target=self.run, name="paperlink-radio", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(5)
            if self._thread.is_alive():
                log.warning("Radio worker did not stop within 5 seconds")

    def run(self) -> None:
        while not self._stop.is_set():
            session = None
            try:
                self.radio = create_radio(self.config.port, profile=selected_profile(self.config.radio_profile))
                self.status = self.radio.start(self.config.channel)
                log.info("%s", self.status)
                session = RadioSession(self.radio, self.config, self._sequence)
                while not self._stop.is_set():
                    event = self.radio.receive()
                    if isinstance(event, RadioFrame):
                        self.access_point.receive(event, session)
                    elif isinstance(event, TxResult):
                        session.confirm(event)
                    session.expire()
                    self.access_point.transfers.tick(session)
            except Exception as exc:
                self.status = str(exc)
                log.exception("Radio failure")
            finally:
                if session:
                    self._sequence = session.sequence
                if self.radio:
                    try:
                        self.radio.close()
                    except Exception:
                        log.exception("Radio close failure")
                    self.radio = None
                self.access_point.transfers.reset()
            if not self._stop.is_set():
                self._stop.wait(RECONNECT_SECONDS)
