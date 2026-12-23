"""SQLite persistence. The schema remains compatible with PaperLink v0.3."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from collections.abc import Iterator

from .models import ImageJob, TagSettings
from .oepl.mac import Packet
from .oepl.packets import CheckIn, version

SCHEMA = """
CREATE TABLE IF NOT EXISTS tags (
    mac TEXT PRIMARY KEY, hw INTEGER, battery INTEGER, temperature INTEGER,
    firmware INTEGER, rssi INTEGER, lqi INTEGER, last_seen REAL
);
CREATE TABLE IF NOT EXISTS jobs (
    mac TEXT PRIMARY KEY, data BLOB, kind INTEGER, state TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    mac TEXT PRIMARY KEY, alias TEXT DEFAULT '', interval INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS previews (
    mac TEXT PRIMARY KEY, current BLOB, pending BLOB
);
"""


class Repository:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            # Commit or roll back the transaction, then close the connection.
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(SCHEMA)

    def list_tags(self) -> list[dict]:
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT tags.*, jobs.state AS image_state,
                    coalesce(settings.alias, '') AS alias,
                    coalesce(settings.interval, 1) AS interval
                FROM tags
                LEFT JOIN jobs USING(mac)
                LEFT JOIN settings USING(mac)
                ORDER BY mac
            """)
            return [dict(row) for row in rows]

    def get_tag(self, mac: str) -> dict | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM tags WHERE mac=?", (mac,)).fetchone()
            return dict(row) if row else None

    def record_check_in(self, packet: Packet, observed_at: float,
                        telemetry: CheckIn | None) -> None:
        with self.connect() as connection:
            connection.execute("""
                INSERT INTO tags(mac, rssi, lqi, last_seen) VALUES(?, ?, ?, ?)
                ON CONFLICT(mac) DO UPDATE SET
                    rssi=excluded.rssi, lqi=excluded.lqi, last_seen=excluded.last_seen
            """, (packet.mac, packet.rssi, packet.lqi, observed_at))
            if telemetry:
                connection.execute("""
                    UPDATE tags SET hw=?, battery=?, temperature=?, firmware=?
                    WHERE mac=?
                """, (telemetry.hardware, telemetry.battery, telemetry.temperature,
                      telemetry.firmware, packet.mac))

    def load_settings(self) -> dict[str, TagSettings]:
        with self.connect() as connection:
            rows = connection.execute("SELECT mac, alias, interval FROM settings")
            return {row["mac"]: TagSettings(row["alias"], row["interval"]) for row in rows}

    def save_settings(self, mac: str, settings: TagSettings) -> None:
        with self.connect() as connection:
            connection.execute("""
                INSERT INTO settings(mac, alias, interval) VALUES(?, ?, ?)
                ON CONFLICT(mac) DO UPDATE SET
                    alias=excluded.alias, interval=excluded.interval
            """, (mac, settings.alias, settings.interval))

    def pending_jobs(self) -> dict[str, ImageJob]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM jobs WHERE state='pending'")
            return {row["mac"]: ImageJob(row["data"], row["kind"]) for row in rows}

    def save_image(self, mac: str, job: ImageJob, preview: bytes) -> None:
        with self.connect() as connection:
            connection.execute("""
                INSERT INTO previews(mac, pending) VALUES(?, ?)
                ON CONFLICT(mac) DO UPDATE SET pending=excluded.pending
            """, (mac, preview))
            connection.execute("""
                INSERT INTO jobs(mac, data, kind, state) VALUES(?, ?, ?, 'pending')
                ON CONFLICT(mac) DO UPDATE SET
                    data=excluded.data, kind=excluded.kind, state='pending'
            """, (mac, job.data, job.kind))

    def complete_image(self, mac: str, expected_version: bytes) -> bool:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT data FROM jobs WHERE mac=? AND state='pending'", (mac,)
            ).fetchone()
            if not row or version(row["data"]) != expected_version:
                return False
            connection.execute("UPDATE jobs SET state='complete' WHERE mac=?", (mac,))
            connection.execute(
                "UPDATE previews SET current=pending, pending=NULL WHERE mac=?", (mac,)
            )
            return True

    def get_preview(self, mac: str, state: str) -> bytes | None:
        queries = {
            "current": "SELECT current FROM previews WHERE mac=?",
            "pending": "SELECT pending FROM previews WHERE mac=?",
        }
        if state not in queries:
            return None
        with self.connect() as connection:
            row = connection.execute(queries[state], (mac,)).fetchone()
            return row[0] if row else None

    def completed_image(self, mac: str) -> bytes | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT data FROM jobs WHERE mac=? AND state='complete'", (mac,)
            ).fetchone()
            return row[0] if row else None
