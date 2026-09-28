"""Password hashing (argon2id) and the cookie-borne JWT access token (docs/API.md).

Nothing in this module logs. Tokens and passwords must never reach a log line.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response

from app.core.config import Settings

JWT_ALGORITHM = "HS256"

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """True when `password` matches `password_hash`. Never raises for bad input."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


@cache
def dummy_password_hash() -> str:
    """A real argon2id hash verified against when the email is unknown, so that login timing is
    comparable for unknown and known emails."""
    return hash_password("dummy-password-never-accepted-" + uuid.uuid4().hex)


@dataclass(frozen=True)
class TokenPayload:
    user_id: uuid.UUID
    token_version: int
    issued_at: datetime
    expires_at: datetime


def create_access_token(
    user_id: uuid.UUID,
    token_version: int,
    settings: Settings,
    now: datetime | None = None,
) -> str:
    issued = now if now is not None else datetime.now(UTC)
    expires = issued + timedelta(minutes=settings.jwt_expire_minutes)
    claims = {
        "sub": str(user_id),
        "tv": token_version,
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> TokenPayload | None:
    """Return the verified claims, or None for any malformed, tampered or expired token."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "tv", "iat", "exp"]},
        )
    except jwt.PyJWTError:
        return None
    try:
        user_id = uuid.UUID(str(claims["sub"]))
        token_version = claims["tv"]
        if isinstance(token_version, bool) or not isinstance(token_version, int):
            return None
        issued_at = datetime.fromtimestamp(int(claims["iat"]), tz=UTC)
        expires_at = datetime.fromtimestamp(int(claims["exp"]), tz=UTC)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return TokenPayload(
        user_id=user_id, token_version=token_version, issued_at=issued_at, expires_at=expires_at
    )


def set_auth_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_auth_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
