import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import deque

from fastapi import HTTPException, Request, Response


SESSION_COOKIE = "neuroscan_session"
SESSION_TTL_SECONDS = 12 * 60 * 60
RESET_TTL_SECONDS = 30 * 60
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(normalized):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    return normalized


def is_https_request(request: Request, trust_proxy_headers: bool = False) -> bool:
    if request.url.scheme == "https":
        return True
    if trust_proxy_headers:
        forwarded_proto = request.headers.get("x-forwarded-proto", "")
        first_proto = forwarded_proto.split(",", 1)[0].strip().lower()
        return first_proto == "https"
    return False


def get_client_ip(request: Request, trust_proxy_headers: bool = False) -> str:
    if trust_proxy_headers:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        first_ip = forwarded_for.split(",", 1)[0].strip()
        if first_ip:
            return first_ip
    return request.client.host if request.client else "unknown"


def validate_request_origin(
    request: Request,
    expected_origin: str | None = None,
    trust_proxy_headers: bool = False,
) -> None:
    origin = request.headers.get("origin")
    if origin is None:
        fetch_site = request.headers.get("sec-fetch-site", "").strip().lower()
        if fetch_site == "cross-site":
            raise HTTPException(
                status_code=403, detail="Cross-origin requests are not allowed."
            )
        return

    allowed_origins: set[str] = set()
    request_scheme = (
        "https" if is_https_request(request, trust_proxy_headers) else request.url.scheme
    )
    request_host = request.url.netloc
    if trust_proxy_headers:
        forwarded_host = request.headers.get("x-forwarded-host", "")
        first_host = forwarded_host.split(",", 1)[0].strip()
        if first_host:
            request_host = first_host
    allowed_origins.add(f"{request_scheme}://{request_host}")
    if expected_origin:
        allowed_origins.add(expected_origin.rstrip("/"))

    if origin.rstrip("/") not in allowed_origins:
        raise HTTPException(
            status_code=403, detail="Cross-origin requests are not allowed."
        )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=64
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


_DUMMY_PASSWORD_HASH = hash_password("neuroscan-timing-equalization-placeholder")


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, salt_hex, expected_hex = encoded_hash.split("$", 2)
        if algorithm != "scrypt":
            return False
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=2**14,
            r=8,
            p=1,
            dklen=64,
        )
        return hmac.compare_digest(actual.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def equalize_password_timing(password: str) -> None:
    """Run constant-cost verification when an account does not exist."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_token() -> str:
    return secrets.token_urlsafe(32)


def set_session_cookie(
    response: Response,
    token: str,
    request: Request,
    secure_by_default: bool,
    trust_proxy_headers: bool = False,
) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=secure_by_default or is_https_request(request, trust_proxy_headers),
        samesite="lax",
        path="/",
    )


def clear_session_cookie(
    response: Response,
    request: Request,
    secure_by_default: bool,
    trust_proxy_headers: bool = False,
) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE,
        httponly=True,
        secure=secure_by_default or is_https_request(request, trust_proxy_headers),
        samesite="lax",
        path="/",
    )


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter with bounded memory.

    For multi-worker or multi-instance production deployments, also enforce
    rate limits at the reverse proxy or with a shared store such as Redis.
    """

    def __init__(self, max_requests: int, window_seconds: int, max_keys: int = 10_000) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._last_prune = time.monotonic()

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        expired_keys = [
            key
            for key, timestamps in self._buckets.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for key in expired_keys:
            del self._buckets[key]
        if len(self._buckets) > self.max_keys:
            # Drop oldest active buckets to keep memory strictly bounded.
            overflow = len(self._buckets) - self.max_keys
            for key in list(self._buckets.keys())[:overflow]:
                del self._buckets[key]
        self._last_prune = now

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if now - self._last_prune >= self.window_seconds or len(self._buckets) > self.max_keys:
                self._prune(now)

            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment and try again.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
