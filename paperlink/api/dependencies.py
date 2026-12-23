"""Resolve application services from the current FastAPI instance."""
from typing import Annotated

from fastapi import Depends, Request

from ..services import Services


def get_services(request: Request) -> Services:
    return request.app.state.services


AppServices = Annotated[Services, Depends(get_services)]
