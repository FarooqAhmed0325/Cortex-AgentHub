"""Password hashing, JWT access tokens, refresh-token helpers, secret encryption and log redaction."""

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError, unauthorized

_hasher = PasswordHasher()
_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: str) -> tuple[str, int]:
    s = get_settings()
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=s.access_token_minutes)
    payload = {"sub": user_id, "type": "access", "iat": now, "exp": expires, "jti": uuid.uuid4().hex}
    return jwt.encode(payload, s.secret_key, algorithm=_ALGORITHM), s.access_token_minutes * 60


def decode_access_token(token: str) -> str:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise unauthorized("Access token expired") from None
    except jwt.InvalidTokenError:
        raise unauthorized("Invalid access token") from None
    if payload.get("type") != "access" or not payload.get("sub"):
        raise unauthorized("Invalid access token")
    return str(payload["sub"])


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---- secret encryption (Fernet) -------------------------------------------------------------


def _fernet() -> Fernet:
    key = get_settings().fernet_key
    if not key:
        raise AppError(500, "config_error", "FERNET_KEY is not configured on the server")
    try:
        return Fernet(key.encode())
    except ValueError as exc:
        raise AppError(500, "config_error", "FERNET_KEY is invalid") from exc


def encrypt_secret(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise AppError(500, "decrypt_failed", "Stored secret cannot be decrypted (wrong FERNET_KEY?)") from exc


def secret_hint(secret: str) -> str:
    """Masked display value; never reveals more than the last 4 characters."""
    return "••••" + secret[-4:] if len(secret) >= 12 else "••••"


# ---- log / audit redaction -------------------------------------------------------------------

_SENSITIVE = re.compile(r"(password|secret|token|api[_-]?key|authorization|cookie)", re.I)


def redact(value: Any) -> Any:
    """Recursively mask values whose key looks sensitive."""
    if isinstance(value, dict):
        return {k: ("***" if _SENSITIVE.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value
