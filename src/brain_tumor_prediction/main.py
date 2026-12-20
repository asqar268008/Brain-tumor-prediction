import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from . import __version__
from .config import PROJECT_ROOT, get_settings
from .database import dispose_engine, get_engine
from .inference import BrainTumorPredictor
from .routers.auth import router as auth_router
from .routers.predictions import router as prediction_router
from .security import is_https_request


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger(__name__)

REQUIRED_TABLES = ("users", "auth_sessions", "password_reset_tokens")
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = get_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            existing_tables = set(inspect(connection).get_table_names())
            missing_tables = [
                name for name in REQUIRED_TABLES if name not in existing_tables
            ]
            if missing_tables:
                raise RuntimeError(
                    "Database schema is incomplete "
                    f"(missing: {', '.join(missing_tables)}). "
                    "Run `alembic upgrade head` before startup."
                )
    except SQLAlchemyError as exc:
        logger.exception("Could not connect to the configured PostgreSQL database")
        raise RuntimeError(
            "PostgreSQL is unavailable or not configured correctly."
        ) from exc

    try:
        application.state.predictor = BrainTumorPredictor(
            settings.model_path,
            max_image_pixels=settings.max_image_pixels,
        )
        logger.info("Application startup checks passed (version=%s)", __version__)
        yield
    finally:
        dispose_engine()


app = FastAPI(
    title="NeuroScan AI - Brain Tumor Prediction API",
    description="Authenticated API for AI-assisted brain MRI image classification.",
    version=__version__,
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    trust_proxy = False
    try:
        trust_proxy = get_settings().trust_proxy_headers
    except RuntimeError:
        pass
    if is_https_request(request, trust_proxy):
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


@app.get("/health/live", tags=["Operations"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["Operations"])
def readiness(request: Request) -> dict[str, str]:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.exception("Readiness check could not reach PostgreSQL")
        raise HTTPException(status_code=503, detail="Database unavailable.") from exc

    if not hasattr(request.app.state, "predictor"):
        raise HTTPException(status_code=503, detail="Prediction model unavailable.")
    return {"status": "ready"}


app.include_router(auth_router)
app.include_router(prediction_router)

frontend_build_dir = PROJECT_ROOT / "frontend" / "dist"
frontend_index = frontend_build_dir / "index.html"
if frontend_index.is_file():
    @app.get("/report", include_in_schema=False)
    def report_page() -> FileResponse:
        return FileResponse(str(frontend_index))

    app.mount(
        "/",
        StaticFiles(directory=str(frontend_build_dir), html=True),
        name="frontend",
    )


def run() -> None:
    get_settings()
    uvicorn.run(
        "brain_tumor_prediction.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
        proxy_headers=get_settings().trust_proxy_headers,
    )
