import logging

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from core.config import get_settings
from core.errors import AppError

log = logging.getLogger("api")


def build_app(routers: list[APIRouter]) -> FastAPI:
    app = FastAPI(title="VyaparSarthii Enterprise API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().allowed_origins,
        allow_credentials=False,  # auth is a bearer header, no cookies
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type", "X-Shop-ID"],
    )

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, exc: IntegrityError):
        log.warning("integrity error: %s", exc.orig)
        return JSONResponse({"detail": "This conflicts with an existing record"}, status_code=409)

    for router in routers:
        app.include_router(router, prefix="/v1")

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app
