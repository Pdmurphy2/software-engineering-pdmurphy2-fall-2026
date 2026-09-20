"""POST /api/v1/auth/register, /login, /logout (docs/design.md §7.2, §10)."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth_schemas import LoginRequest, RegisterRequest, UserOut
from app.core.security import create_session_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_db

router = APIRouter()

# 7 days in seconds, matching security.py's token lifetime -- the cookie
# shouldn't outlive the token it carries
_SESSION_COOKIE_MAX_AGE = 7 * 24 * 60 * 60


@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(request: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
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
    db.flush()  # need user.id assigned before the token can be minted

    # registering logs you in immediately -- one less step for the demo,
    # and there's no separate "verify your account" flow in this project
    _set_session_cookie(response, user.id)
    return UserOut(id=user.id, email=user.email)


@router.post("/auth/login", response_model=UserOut)
def login(request: LoginRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
    user = db.scalar(select(User).where(User.email == request.email))
    # same error for "no such user" and "wrong password" -- don't reveal
    # which one it was (avoids leaking which emails have accounts)
    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail={"error": {"code": "INVALID_CREDENTIALS", "message": "incorrect email or password"}},
        )

    _set_session_cookie(response, user.id)
    return UserOut(id=user.id, email=user.email)


@router.post("/auth/logout", status_code=204)
def logout(response: Response) -> None:
    # deletion is matched by (name, path, domain), but browsers can refuse
    # to let a non-Secure Set-Cookie overwrite a Secure one -- pass the
    # same attributes the cookie was set with, not the defaults
    response.delete_cookie("session", httponly=True, secure=True, samesite="lax")


def _set_session_cookie(response: Response, user_id: uuid.UUID) -> None:
    token = create_session_token(user_id)
    # httponly: JS can't read it (XSS can't steal the session); secure:
    # HTTPS only (browsers also treat localhost as a secure context, so
    # this still works for local dev over plain http); samesite=lax: not
    # sent on cross-site requests, the first layer of CSRF defense per
    # design.md §10 (a CSRF token header is the second layer, added in the
    # next chunk alongside the first route that actually needs it)
    response.set_cookie(
        "session",
        token,
        max_age=_SESSION_COOKIE_MAX_AGE,
        httponly=True,
        secure=True,
        samesite="lax",
    )
