"""Native PaperLink REST API."""
from dataclasses import asdict

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from .dependencies import AppServices
from .uploads import queue_upload

router = APIRouter(prefix="/api")


@router.get("/status")
def status(services: AppServices):
    return services.status()


@router.get("/tags")
def tags(services: AppServices):
    return services.list_tags()


@router.post("/tags/{mac}/image")
async def upload(mac: str, services: AppServices, file: UploadFile = File(...),
                 color: bool = False, width: int | None = None,
                 height: int | None = None, rotation: int = 270):
    return await queue_upload(
        services, mac, file, color=color, width=width, height=height, rotation=rotation
    )


@router.post("/tags/{mac}/settings")
def settings(mac: str, services: AppServices, alias: str = Form(""),
             interval: int = Form(1)):
    try:
        return asdict(services.tags.update_settings(mac.upper(), alias, interval))
    except KeyError as exc:
        raise HTTPException(404, "Unknown tag") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/tags/{mac}/preview/{state}")
def preview(mac: str, state: str, services: AppServices):
    data = services.repository.get_preview(mac.upper(), state)
    if not data:
        raise HTTPException(404)
    return Response(data, media_type="image/png", headers={"Cache-Control": "no-store"})
