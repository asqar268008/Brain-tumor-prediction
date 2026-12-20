import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a valid integer.") from exc


@dataclass(frozen=True)
class Settings:
    database_url: str
    model_path: Path
    app_base_url: str
    app_origin: str
    smtp_host: str | None
    smtp_port: int
    smtp_username: str | None
    smtp_password: str | None
    smtp_from: str | None
    smtp_starttls: bool
    smtp_use_ssl: bool
    session_cookie_secure: bool
    trust_proxy_headers: bool
    rate_limit_enabled: bool
    max_image_pixels: int
    database_pool_size: int
    database_max_overflow: int

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.getenv("DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError(
                "DATABASE_URL is required. Configure a PostgreSQL connection URL."
            )
        if database_url.startswith("postgres://"):
            database_url = "postgresql+psycopg://" + database_url[len("postgres://") :]
        elif database_url.startswith("postgresql://"):
            database_url = "postgresql+psycopg://" + database_url[len("postgresql://") :]
        elif not database_url.startswith("postgresql+psycopg://"):
            raise RuntimeError(
                "DATABASE_URL must use PostgreSQL with the psycopg driver."
            )

        app_base_url = os.getenv("APP_BASE_URL", "http://127.0.0.1:8000").strip().rstrip("/")
        parsed_url = urlparse(app_base_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise RuntimeError("APP_BASE_URL must be a valid http:// or https:// URL.")
        app_origin = f"{parsed_url.scheme}://{parsed_url.netloc}"

        smtp_port = _as_int("SMTP_PORT", 587)
        pool_size = _as_int("DATABASE_POOL_SIZE", 10)
        max_overflow = _as_int("DATABASE_MAX_OVERFLOW", 20)
        max_image_pixels = _as_int("MAX_IMAGE_PIXELS", 25_000_000)

        if not 1 <= smtp_port <= 65535:
            raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
        if pool_size < 1:
            raise RuntimeError("DATABASE_POOL_SIZE must be at least 1.")
        if max_overflow < 0:
            raise RuntimeError("DATABASE_MAX_OVERFLOW must be 0 or greater.")
        if max_image_pixels < 10_000:
            raise RuntimeError("MAX_IMAGE_PIXELS must be at least 10000.")

        smtp_host = os.getenv("SMTP_HOST") or None
        smtp_username = os.getenv("SMTP_USERNAME") or None
        smtp_password = os.getenv("SMTP_PASSWORD") or None
        smtp_from = os.getenv("SMTP_FROM") or None
        if smtp_host and smtp_username and smtp_password is None:
            raise RuntimeError(
                "SMTP_PASSWORD must be set when SMTP_USERNAME is configured."
            )

        return cls(
            database_url=database_url,
            model_path=Path(os.getenv("MODEL_PATH", str(PROJECT_ROOT / "model.pth"))),
            app_base_url=app_base_url,
            app_origin=app_origin,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_username=smtp_username,
            smtp_password=smtp_password,
            smtp_from=smtp_from,
            smtp_starttls=_as_bool(os.getenv("SMTP_STARTTLS"), default=True),
            smtp_use_ssl=_as_bool(os.getenv("SMTP_USE_SSL")),
            session_cookie_secure=_as_bool(os.getenv("SESSION_COOKIE_SECURE")),
            trust_proxy_headers=_as_bool(os.getenv("TRUST_PROXY_HEADERS")),
            rate_limit_enabled=_as_bool(os.getenv("RATE_LIMIT_ENABLED"), default=True),
            max_image_pixels=max_image_pixels,
            database_pool_size=pool_size,
            database_max_overflow=max_overflow,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_environment()
