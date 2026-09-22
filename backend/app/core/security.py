"""Password hashing and session tokens (design.md §10: Argon2id + JWT)."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

# A single hasher instance is fine to reuse across requests -- it's
# stateless, just holds the (default, already-strong) Argon2id parameters.
_hasher = PasswordHasher()

_SESSION_LIFETIME = timedelta(days=7)  # design §10.


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a plaintext password against a stored Argon2id hash."""
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_session_token(user_id: uuid.UUID) -> str:
    """Create a signed, 7-day session JWT for the given user."""
    # "sub" (subject) is the JWT-standard claim name for whose token this
    # is; "exp" is checked automatically by jwt.decode below.
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + _SESSION_LIFETIME,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_session_token(token: str) -> uuid.UUID | None:
    """Decode a session JWT, or None if it's missing, expired, or invalid.

    Every decode failure (bad signature, expired, malformed) is treated
    the same -- "not logged in" -- since no route needs to explain *why*
    authentication failed.
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def create_csrf_token() -> str:
    """Generate a random CSRF token for the double-submit cookie pattern (design §10).

    Not tied to the session token at all -- just a random value the
    frontend echoes back as a header. A cross-site attacker can trigger a
    request that carries the cookie automatically, but can't read it to
    also set a matching header.
    """
    return secrets.token_urlsafe(32)
