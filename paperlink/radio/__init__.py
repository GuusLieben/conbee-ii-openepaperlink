"""Radio driver factory."""
from .base import Radio, RadioFrame, TxResult
from .profiles import selected_profile
from .spinel import SpinelRadio


def create_radio(port: str | None = None, **kwargs) -> SpinelRadio:
    return SpinelRadio(port, **kwargs)


__all__ = ["Radio", "RadioFrame", "TxResult", "create_radio", "selected_profile"]
