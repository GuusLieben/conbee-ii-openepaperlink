"""Transport defaults, deliberately not inferred from generic UART bridges."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    name: str
    baudrate: int
    dialect: str
    rtscts: bool = False
    xonxoff: bool = False


PROFILES = {
    "conbee-ii": Profile("conbee-ii", 115200, "phoscon"),
    "sonoff-zbdongle-e": Profile("sonoff-zbdongle-e", 460800, "openthread"),
    "openthread": Profile("openthread", 460800, "openthread"),
}


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    if value.lower() in ("1", "true", "yes", "on"):
        return True
    if value.lower() in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"{name} must be true or false")


def selected_profile(name: str | None = None) -> Profile:
    name = name or os.getenv("OEPL_RADIO_PROFILE", "conbee-ii")
    if name not in PROFILES:
        raise ValueError(f"Unknown radio profile {name!r}; choose {', '.join(PROFILES)}")
    profile = PROFILES[name]
    return Profile(
        name=profile.name,
        baudrate=int(os.getenv("OEPL_BAUDRATE") or profile.baudrate),
        dialect=profile.dialect,
        rtscts=env_bool("OEPL_RTSCTS", profile.rtscts),
        xonxoff=env_bool("OEPL_XONXOFF", profile.xonxoff),
    )
