"""POST /api/v1/auth/register, /login, /logout, GET /me (docs/design.md §7.2, §10)."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth_schemas import LoginRequest, RegisterRequest, UserOut
from app.api.deps import get_current_user, require_csrf
from app.core.security import create_csrf_token, create_session_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_db

router = APIRouter()

# 7 days in seconds, matching security.py's token lifetime -- the cookie
# shouldn't outlive the token it carries.
_SESSION_COOKIE_MAX_AGE = 7 * 24 * 60 * 60


@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(request: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
    """Create an account and immediately sign the caller in.

    Raises:
        HTTPException: 409 if the email is already registered.
    """
    existing = db.scalar(select(User).where(User.email == request.email))
    if existing is not None:
        raise HTTPException(
            status_code=409, detail={"error": {"code": "EMAIL_TAKEN", "message": "email already registered"}}
        )

    user = User(
        id=uuid.uuid4(),
        email=request.email,
        password_hash=hash_password(request.password),
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()  # Need user.id assigned before the token can be minted.

    # Registering logs you in immediately -- one less step for the demo,
    # and there's no separate "verify your account" flow in this project.
    _start_session(response, user.id)
    return UserOut(id=user.id, email=user.email)


@router.post("/auth/login", response_model=UserOut)
def login(request: LoginRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
    """Sign in with email and password.

    Raises:
        HTTPException: 401 for either an unknown email or a wrong
            password -- the same error either way, so a failed attempt
            doesn't reveal which emails have accounts.
    """
    user = db.scalar(select(User).where(User.email == request.email))
    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail={"error": {"code": "INVALID_CREDENTIALS", "message": "incorrect email or password"}},
        )

    _start_session(response, user.id)
    return UserOut(id=user.id, email=user.email)


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    user: User = Depends(get_current_user),  # noqa: ARG001 -- presence is the check, not the value
    _csrf: None = Depends(require_csrf),
) -> None:
    """Sign out by clearing the session and CSRF cookies.

    Requires an actual session (can't log out of nothing) plus a matching
    CSRF header -- design §10's full model (SameSite *and* a CSRF token),
    not just the cookie attribute alone.
    """
    response.delete_cookie("session", httponly=True, secure=True, samesite="lax")
    response.delete_cookie("csrf_token", secure=True, samesite="lax")


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    """Report the current session's user, if any.

    Lets the frontend ask "is there already a valid session?" on page
    load -- the JWT itself lives in an HttpOnly cookie, so client JS has
    no other way to know.
    """
    return UserOut(id=user.id, email=user.email)


def _start_session(response: Response, user_id: uuid.UUID) -> None:
    """Set the session and CSRF cookies for a newly authenticated user."""
    token = create_session_token(user_id)
    # httponly: JS can't read it (XSS can't steal the session). secure:
    # HTTPS only (browsers also treat localhost as a secure context, so
    # this still works for local dev over plain http). samesite=lax: not
    # sent on cross-site requests -- the first layer of CSRF defense.
    response.set_cookie(
        "session", token, max_age=_SESSION_COOKIE_MAX_AGE, httponly=True, secure=True, samesite="lax"
    )

    # NOT httponly -- the frontend has to read this one itself to echo it
    # back as a header; that's the whole double-submit mechanism (see
    # deps.py::require_csrf). A cross-site attacker still can't read it:
    # that's the browser's same-origin policy on document.cookie, a
    # separate protection from HttpOnly.
    csrf_token = create_csrf_token()
    response.set_cookie(
        "csrf_token", csrf_token, max_age=_SESSION_COOKIE_MAX_AGE, httponly=False, secure=True, samesite="lax"
    )
