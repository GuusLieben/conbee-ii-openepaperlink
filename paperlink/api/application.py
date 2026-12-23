"""FastAPI application factory and startup/shutdown wiring."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..config import Config
from ..services import Services
from . import legacy, tags, websocket

WEB_DIRECTORY = Path(__file__).resolve().parents[1] / "web"


def create_app(config: Config | None = None, *, start_radio: bool = True) -> FastAPI:
    services = Services(config or Config.from_env())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services.initialize()
        if start_radio:
            services.worker.start()
        try:
            yield
        finally:
            if start_radio:
                services.worker.close()

    app = FastAPI(lifespan=lifespan)
    app.state.services = services
    app.include_router(tags.router)
    app.include_router(legacy.router)
    app.include_router(websocket.router)
    app.mount("/static", StaticFiles(directory=WEB_DIRECTORY), name="static")

    @app.get("/")
    def index():
        return FileResponse(WEB_DIRECTORY / "index.html", media_type="text/html")

    return app
