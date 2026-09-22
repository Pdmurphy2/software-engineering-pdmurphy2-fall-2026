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
    """Create an account and set session/CSRF cookies on the response.

    Args:
        request: Validated email and password; email has already been lowercased.
        response: Outgoing response that receives the authentication cookies.
        db: Request session; the insert is flushed here and committed by get_db.

    Returns:
        The new account's public id and email.

    Raises:
        HTTPException: 409 when the email lookup finds an existing account.
    """
    # Reject a previously registered email before creating the account.
    existing = db.scalar(select(User).where(User.email == request.email))
    if existing is not None:
        raise HTTPException(
            status_code=409, detail={"error": {"code": "EMAIL_TAKEN", "message": "email already registered"}}
        )

    # Hash the password and persist the account within the request transaction.
    user = User(
        id=uuid.uuid4(),
        email=request.email,
        password_hash=hash_password(request.password),
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()  # Send the insert to the database before issuing session cookies.

    # Registration also starts a session; no separate verification step is required.
    _start_session(response, user.id)
    return UserOut(id=user.id, email=user.email)


@router.post("/auth/login", response_model=UserOut)
def login(request: LoginRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
    """Check credentials and set session/CSRF cookies on success.

    Args:
        request: Lowercased email and password to verify.
        response: Outgoing response that receives the authentication cookies.
        db: Request session used to find the account.

    Returns:
        The authenticated account's public id and email.

    Raises:
        HTTPException: 401 for either an unknown email or a mismatched password.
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
    """Clear the browser's session and CSRF cookies.

    Dependencies require a valid account (401 otherwise) and matching CSRF
    tokens (403 otherwise). This does not revoke an already issued JWT.
    """
    response.delete_cookie("session", httponly=True, secure=True, samesite="lax")
    response.delete_cookie("csrf_token", secure=True, samesite="lax")


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    """Report the session user; the authentication dependency returns 401 if signed out."""
    return UserOut(id=user.id, email=user.email)


def _start_session(response: Response, user_id: uuid.UUID) -> None:
    """Set the session and CSRF cookies for a newly authenticated user."""
    token = create_session_token(user_id)
    # The session cookie is HttpOnly, Secure, and SameSite=Lax.
    # Attribute details: CODE_NOTES.md#browser-authentication-boundaries.
    response.set_cookie(
        "session", token, max_age=_SESSION_COOKIE_MAX_AGE, httponly=True, secure=True, samesite="lax"
    )

    # JavaScript must be able to read the CSRF cookie and echo it in a request header.
    csrf_token = create_csrf_token()
    response.set_cookie(
        "csrf_token", csrf_token, max_age=_SESSION_COOKIE_MAX_AGE, httponly=False, secure=True, samesite="lax"
    )
