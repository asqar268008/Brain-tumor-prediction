import unittest

from fastapi import HTTPException
from starlette.requests import Request

from brain_tumor_prediction.security import (
    SlidingWindowRateLimiter,
    hash_password,
    hash_token,
    is_https_request,
    normalize_email,
    validate_request_origin,
    verify_password,
)


def _make_request(
    scheme: str = "http",
    host: str = "127.0.0.1:8000",
    headers: dict[str, str] | None = None,
) -> Request:
    raw_headers = [(b"host", host.encode("latin-1"))]
    for key, value in (headers or {}).items():
        raw_headers.append((key.lower().encode("latin-1"), value.encode("latin-1")))
    scope = {
        "type": "http",
        "method": "POST",
        "scheme": scheme,
        "path": "/predict",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
    }
    return Request(scope)


class SecurityTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verifiable(self) -> None:
        password = "a long, unique passphrase"
        first_hash = hash_password(password)
        second_hash = hash_password(password)

        self.assertNotEqual(first_hash, second_hash)
        self.assertTrue(verify_password(password, first_hash))
        self.assertFalse(verify_password("incorrect passphrase", first_hash))

    def test_email_is_normalized_and_rejects_invalid_values(self) -> None:
        self.assertEqual(normalize_email(" Reviewer@Example.Test "), "reviewer@example.test")
        with self.assertRaises(HTTPException):
            normalize_email("not-an-email")

    def test_token_hash_does_not_store_the_raw_token(self) -> None:
        token = "random-session-token"

        self.assertEqual(len(hash_token(token)), 64)
        self.assertNotEqual(hash_token(token), token)
        self.assertEqual(hash_token(token), hash_token(token))

    def test_origin_validation_handles_same_cross_and_proxy(self) -> None:
        validate_request_origin(
            _make_request(headers={"origin": "http://127.0.0.1:8000"})
        )
        with self.assertRaises(HTTPException):
            validate_request_origin(
                _make_request(headers={"origin": "https://evil.example"})
            )
        with self.assertRaises(HTTPException):
            validate_request_origin(
                _make_request(headers={"sec-fetch-site": "cross-site"})
            )
        # Proxy HTTPS origin allowed when trust_proxy_headers=True
        proxied = _make_request(
            scheme="http",
            host="internal:8000",
            headers={
                "origin": "https://neuroscan.example.com",
                "x-forwarded-proto": "https",
                "x-forwarded-host": "neuroscan.example.com",
            },
        )
        validate_request_origin(proxied, trust_proxy_headers=True)
        self.assertTrue(is_https_request(proxied, trust_proxy_headers=True))
        self.assertFalse(is_https_request(proxied, trust_proxy_headers=False))

    def test_rate_limiter_blocks_excess_requests(self) -> None:
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        limiter.check("k1")
        limiter.check("k1")
        with self.assertRaises(HTTPException) as ctx:
            limiter.check("k1")
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertIn("Retry-After", ctx.exception.headers or {})
        limiter.reset()
        limiter.check("k1")


if __name__ == "__main__":
    unittest.main()
