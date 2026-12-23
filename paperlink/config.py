"""Application configuration from the existing OEPL environment variables."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    database: Path = Path("oepl.db")
    channel: int = 25
    ap_mac: str = "0200000000000001"
    port: str | None = None
    radio_profile: str = "conbee-ii"

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            database=Path(os.getenv("OEPL_DB", "oepl.db")),
            channel=int(os.getenv("OEPL_CHANNEL", "25")),
            ap_mac=os.getenv("OEPL_MAC", "0200000000000001").upper(),
            port=os.getenv("OEPL_PORT"),
            radio_profile=os.getenv("OEPL_RADIO_PROFILE", "conbee-ii"),
        )

    def __post_init__(self):
        if not 11 <= self.channel <= 26:
            raise ValueError("OEPL_CHANNEL must be between 11 and 26")
        if len(self.ap_mac) != 16 or len(bytes.fromhex(self.ap_mac)) != 8:
            raise ValueError("OEPL_MAC must be a 16-character hexadecimal address")
