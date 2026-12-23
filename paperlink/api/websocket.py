"""Legacy tag and system update stream."""
import asyncio
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .legacy_models import legacy_tag

router = APIRouter()
POLL_SECONDS = 2


@router.websocket("/ws")
async def websocket(ws: WebSocket):
    services = ws.app.state.services
    await ws.accept()
    previous = {}
    try:
        while True:
            for tag in await asyncio.to_thread(services.list_tags):
                item = legacy_tag(tag)
                mac = item["mac"]
                if previous.get(mac) != item:
                    await ws.send_json({"tags": [item]})
                    previous[mac] = item
            await ws.send_json({"sys": {
                "recordcount": len(previous),
                "currtime": int(time.time()),
                "channel": services.config.channel,
            }})
            try:
                message = await asyncio.wait_for(ws.receive(), timeout=POLL_SECONDS)
                if message["type"] == "websocket.disconnect":
                    break
            except asyncio.TimeoutError:
                pass
    except WebSocketDisconnect:
        pass
