"""OpenEPaperLink-compatible HTTP endpoints used by Home Assistant."""
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from starlette.datastructures import UploadFile

from ..tag_profiles import TAG_PROFILES
from .dependencies import AppServices
from .legacy_models import legacy_tag
from .uploads import queue_upload

log = logging.getLogger(__name__)
router = APIRouter()


@router.get("/get_db")
def get_db(services: AppServices, mac: str | None = None):
    return {"tags": [
        legacy_tag(tag) for tag in services.list_tags()
        if not mac or mac.upper() == tag["mac"]
    ]}


@router.get("/sysinfo")
def sysinfo(services: AppServices):
    return {
        "env": "conbee",  # Retain the identity expected by existing HA installations.
        "buildversion": "0.4.0",
        "mac": services.config.ap_mac[-12:],
        "channel": services.config.channel,
    }


@router.get("/get_ap_config")
def ap_config(services: AppServices):
    return {
        "alias": "PaperLink RCP",
        "channel": services.config.channel,
        "shorten": 0,
        "env": "conbee",
    }


@router.get("/tagtypes/{filename}")
def tagtype(filename: str):
    try:
        profile = TAG_PROFILES[int(filename.removesuffix(".json"), 16)]
    except (ValueError, KeyError) as exc:
        raise HTTPException(404) from exc
    return {
        "name": profile.name, "width": profile.width, "height": profile.height,
        "rotatebuffer": 1, "bpp": 2,
        "colortable": [[255, 255, 255], [0, 0, 0], [255, 0, 0]],
    }


@router.get("/get_wifi_config")
def get_wifi_config(services: AppServices):
    # Preserve the default HA identity and the custom-address behavior.
    ap = services.config.ap_mac
    suffix = ap[-12:]
    mac = ":".join(suffix[i:i + 2] for i in range(0, 12, 2))
    if ap == "0200000000000001":
        mac = "02:00:00:00:00:01"
    return {
        "ssid": "", "pw": "", "ip": "", "mask": "", "gw": "", "dns": "",
        "appw": "", "apfallback": 0, "mac": mac, "ethernet": True,
        "eip": "", "emask": "", "egw": "", "edns": "",
    }


@router.post("/imgupload")
async def legacy_upload(request: Request, services: AppServices):
    async with request.form() as form:
        mac = form.get("mac")
        if not isinstance(mac, str) or not mac:
            raise HTTPException(400, "Missing MAC address")
        file = next((value for value in form.values() if isinstance(value, UploadFile)), None)
        if file is None:
            raise HTTPException(400, "No image provided")
        log.info("OEPL upload fields: %s", list(form.keys()))
        await queue_upload(services, mac, file, color=True)
        return Response("OK", media_type="text/plain")


@router.get("/current/{mac}.raw")
def legacy_raw(mac: str, services: AppServices):
    data = services.repository.completed_image(mac.upper())
    if not data:
        raise HTTPException(404)
    return Response(data, media_type="application/octet-stream")
