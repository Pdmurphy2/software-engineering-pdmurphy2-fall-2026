"""Password hashing and session tokens (design.md §10: Argon2id + JWT)."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

# Reuse the Argon2id hasher and its default parameters across requests.
_hasher = PasswordHasher()

_SESSION_LIFETIME = timedelta(days=7)  # design §10.


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against a stored Argon2id hash.

    Returns:
        True for a match, False for a password mismatch.

    Raises:
        argon2.exceptions.InvalidHashError: The stored hash is malformed.
        argon2.exceptions.VerificationError: Verification fails for a reason
            other than a password mismatch.
    """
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
    """Read the user UUID from a signed session token.

    Args:
        token: Encoded JWT from the session cookie.

    Returns:
        The subject UUID, or None for JWT validation failures, a missing subject,
        or a subject string that cannot be parsed as a UUID.
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def create_csrf_token() -> str:
    """Generate an independent random token for the CSRF cookie/header pair.

    Browser and cookie background: CODE_NOTES.md#browser-authentication-boundaries.
    """
    return secrets.token_urlsafe(32)
