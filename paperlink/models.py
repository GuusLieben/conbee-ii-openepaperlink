"""Application records shared by persistence and transfer scheduling."""
from dataclasses import dataclass, field

from .oepl.packets import version


@dataclass(frozen=True)
class ImageJob:
    data: bytes
    kind: int
    version: bytes = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "version", version(self.data))


@dataclass(frozen=True)
class TagSettings:
    alias: str = ""
    interval: int = 1


@dataclass(frozen=True)
class TransferProgress:
    block: int
    total: int
