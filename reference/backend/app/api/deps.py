"""Resolve the session user and check CSRF tokens for protected API requests."""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import decode_session_token
from app.db.models import User
from app.db.session import get_db


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Resolve the signed-in user from the session cookie, or raise 401.

    Handlers use this account rather than trusting a user ID in request data.
    Protected mutations also use the separate require_csrf dependency.

    Args:
        request: Incoming request, read for its "session" cookie.
        db: Database session used to load the user row.

    Returns:
        The signed-in User.

    Raises:
        HTTPException: 401 if there's no session cookie, it's invalid or
            expired, or it names an account that no longer exists.
    """
    # A request without a session cookie has no signed-in identity.
    session_token = request.cookies.get("session")
    if not session_token:
        raise _unauthenticated()

    # Verify the signature and expiry before using the user ID carried by the token.
    user_id = decode_session_token(session_token)
    if user_id is None:
        raise _unauthenticated()

    # The token must still identify an account in the database.
    user = db.get(User, user_id)
    if user is None:
        raise _unauthenticated()
    return user


def require_csrf(request: Request) -> None:
    """Require the readable CSRF cookie and request header to contain the same token.

    Args:
        request: Incoming request carrying csrf_token and X-CSRF-Token.

    Raises:
        HTTPException: 403 if either token is absent or the values differ.

    Browser context: CODE_NOTES.md#browser-authentication-boundaries.
    """
    cookie_token = request.cookies.get("csrf_token")
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token or cookie_token != header_token:
        raise HTTPException(
            status_code=403,
            detail={"error": {"code": "CSRF_FAILED", "message": "missing or mismatched CSRF token"}},
        )


def _unauthenticated() -> HTTPException:
    """Build the standard 401 for "not logged in"."""
    return HTTPException(
        status_code=401, detail={"error": {"code": "UNAUTHENTICATED", "message": "not logged in"}}
    )
