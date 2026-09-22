"""Shared FastAPI dependencies for anything that needs to know who's
logged in, or guard a state-changing request (design.md §10). Split out of
auth.py because the first two consumers (`GET /auth/me`, `POST
/auth/logout`) already need it -- a real second usage, not speculation
ahead of one.
"""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import decode_session_token
from app.db.models import User
from app.db.session import get_db


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Resolve the signed-in user from the session cookie, or raise 401.

    Args:
        request: Incoming request, read for its "session" cookie.
        db: Database session used to load the user row.

    Returns:
        The signed-in User.

    Raises:
        HTTPException: 401 if there's no session cookie, it's invalid or
            expired, or it names an account that no longer exists.
    """
    token = request.cookies.get("session")
    user_id = decode_session_token(token) if token else None
    if user_id is None:
        raise _unauthenticated()

    # A valid token for an account that no longer exists is treated the
    # same as "no token at all" -- there's nothing else it could sensibly mean.
    user = db.get(User, user_id)
    if user is None:
        raise _unauthenticated()
    return user


def require_csrf(request: Request) -> None:
    """Raise 403 unless the CSRF header matches the CSRF cookie (double-submit pattern).

    The header can only be set by same-origin JS reading the (non-
    HttpOnly) csrf_token cookie -- a cross-site request carries the
    cookie automatically but can't read it to also set this header.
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
