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
    token = request.cookies.get("session")
    user_id = decode_session_token(token) if token else None
    if user_id is None:
        raise _unauthenticated()

    # covers a valid token for an account that no longer exists the same
    # way as "no token at all" -- there's nothing else it could sensibly mean
    user = db.get(User, user_id)
    if user is None:
        raise _unauthenticated()
    return user


def require_csrf(request: Request) -> None:
    # the header can only be set by same-origin JS reading the (non-
    # HttpOnly) csrf_token cookie -- a cross-site request carries the
    # cookie automatically but can't read it to also set this header
    cookie_token = request.cookies.get("csrf_token")
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token or cookie_token != header_token:
        raise HTTPException(
            status_code=403,
            detail={"error": {"code": "CSRF_FAILED", "message": "missing or mismatched CSRF token"}},
        )


def _unauthenticated() -> HTTPException:
    return HTTPException(
        status_code=401, detail={"error": {"code": "UNAUTHENTICATED", "message": "not logged in"}}
    )
