"""Password hashing and session tokens (design.md §10: Argon2id + JWT)."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

# a single hasher instance is fine to reuse across requests -- it's
# stateless, just holds the (default, already-strong) Argon2id parameters
_hasher = PasswordHasher()

# design.md §10: 7-day session expiry
_SESSION_LIFETIME = timedelta(days=7)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_session_token(user_id: uuid.UUID) -> str:
    # "sub" (subject) is the JWT-standard claim name for whose token this
    # is; "exp" is checked automatically by jwt.decode below
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + _SESSION_LIFETIME,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_session_token(token: str) -> uuid.UUID | None:
    # any decode failure (bad signature, expired, malformed) just means
    # "not logged in" to the caller -- not worth distinguishing yet since
    # there's no route that needs to explain *why* auth failed
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def create_csrf_token() -> str:
    # double-submit cookie pattern (design.md §10): not tied to the session
    # token at all, just a random value the frontend echoes back as a
    # header -- a cross-site attacker can trigger a request that carries
    # the cookie, but can't read it to also set a matching header
    return secrets.token_urlsafe(32)
