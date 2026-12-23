"""Physical display geometry, independent of the radio profile."""
from dataclasses import dataclass


@dataclass(frozen=True)
class TagProfile:
    name: str
    width: int
    height: int
    rotation: int = 270

    @property
    def framebuffer_size(self) -> tuple[int, int]:
        if self.rotation in (90, 270):
            return self.height, self.width
        return self.width, self.height

    def validate(self) -> None:
        if (
            not all(0 < size <= 1024 for size in (self.width, self.height))
            or self.rotation not in (0, 90, 180, 270)
            or self.framebuffer_size[0] % 8
        ):
            raise ValueError("Invalid dimensions or rotation")


TAG_PROFILES = {
    0x03: TagProfile("ST-GR22080", 212, 104),
    0x04: TagProfile("ST-GR26080", 296, 152),
}
