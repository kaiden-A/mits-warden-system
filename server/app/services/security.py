import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Response

from app.config import Settings

OAUTH_COOKIE = "logtugas_oauth"
OAUTH_COOKIE_MAX_AGE = 600  # ten minutes to finish signing in


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_matches(raw: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_token(raw), expected_hash)


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_payload(payload: dict[str, Any], secret: str) -> str:
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    signature = _b64e(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


def unsign_payload(value: str | None, secret: str, *, max_age: int) -> dict[str, Any] | None:
    if not value or "." not in value:
        return None
    body, _, signature = value.partition(".")
    expected = _b64e(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_b64d(body))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    issued = payload.get("iat")
    if not isinstance(issued, int) or time.time() - issued > max_age:
        return None
    return payload


def create_pkce_pair() -> tuple[str, str]:
    """Returns (code_verifier, code_challenge) per RFC 7636 S256."""
    verifier = secrets.token_urlsafe(64)
    challenge = _b64e(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def new_state_nonce() -> tuple[str, str]:
    return secrets.token_urlsafe(32), secrets.token_urlsafe(32)


def _fernet(secret: str, purpose: str) -> Fernet:
    digest = hashlib.sha256(f"logtugas-{purpose}:{secret}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str, secret: str, purpose: str = "idp") -> str:
    return _fernet(secret, purpose).encrypt(value.encode()).decode()


def decrypt_secret(value: str | None, secret: str, purpose: str = "idp") -> str | None:
    if not value:
        return None
    try:
        return _fernet(secret, purpose).decrypt(value.encode()).decode()
    except InvalidToken:
        return None


def local_path(value: str | None, default: str = "/") -> str:
    """Only allow same-site paths in a post-login redirect."""
    if not value:
        return default
    if not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return default
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return default
    if parts.path == "/login" or parts.path.startswith("/login/"):
        return default
    result = parts.path or default
    if parts.query:
        result += f"?{parts.query}"
    if parts.fragment:
        result += f"#{parts.fragment}"
    return result


def set_cookie(
    response: Response,
    name: str,
    value: str,
    *,
    settings: Settings,
    max_age: int,
    http_only: bool = True,
    same_site: Literal["lax", "strict", "none"] = "lax",
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path="/",
        httponly=http_only,
        secure=settings.COOKIE_SECURE,
        samesite=same_site,
    )


def clear_cookie(response: Response, name: str, *, settings: Settings) -> None:
    response.delete_cookie(
        name,
        path="/",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
    )
