"""Shared multipart upload handling and HTTP error mapping."""
import asyncio

from fastapi import HTTPException
from starlette.datastructures import UploadFile

from ..images import MAX_UPLOAD_SIZE
from ..services import Services


async def queue_upload(services: Services, mac: str, file: UploadFile, *,
                       color: bool = False, width: int | None = None,
                       height: int | None = None, rotation: int = 270) -> dict:
    raw = await file.read(MAX_UPLOAD_SIZE + 1)
    try:
        # Pillow's image processing and SQLite writes should not block the HTTP event loop.
        return await asyncio.to_thread(
            services.queue_image, mac, raw, color=color,
            width=width, height=height, rotation=rotation
        )
    except KeyError as exc:
        raise HTTPException(404, "Unknown tag") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
