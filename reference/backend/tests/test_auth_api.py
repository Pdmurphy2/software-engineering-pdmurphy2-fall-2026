import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_session_token
from app.db.models import User
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(db_session):
    # Use rollback isolation and HTTPS so the test cookie jar resends Secure cookies.
    # Background: CODE_NOTES.md#why-the-auth-test-client-uses-an-https-base-url.
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()


def _register(client: TestClient, email: str = "hiker@example.com", password: str = "trailmix123"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password})


def _csrf_header(client: TestClient) -> dict:
    # mirrors what real frontend JS does: read the (non-HttpOnly) cookie
    # the server just set and echo it back as a header
    return {"X-CSRF-Token": client.cookies["csrf_token"]}


def test_fr38_register_creates_account_and_sets_session_cookie(client):
    response = _register(client)

    assert response.status_code == 201
    assert response.json()["email"] == "hiker@example.com"
    assert "session" in response.cookies
    assert "csrf_token" in response.cookies


def test_fr38_register_stores_a_hash_not_the_raw_password(client, db_session):
    _register(client, password="trailmix123")

    user = db_session.scalar(select(User).where(User.email == "hiker@example.com"))
    assert user is not None
    assert user.password_hash != "trailmix123"
    assert user.password_hash.startswith("$argon2")


def test_fr38_register_rejects_a_too_short_password(client):
    response = _register(client, password="short")

    assert response.status_code == 422  # Pydantic validation, not a stored weak-password account


def test_fr38_register_rejects_a_duplicate_email(client):
    _register(client)

    response = _register(client)

    assert response.status_code == 409
    assert response.json()["detail"]["error"]["code"] == "EMAIL_TAKEN"


def test_fr38_login_sets_session_cookie_for_correct_credentials(client):
    _register(client, password="trailmix123")

    response = client.post("/api/v1/auth/login", json={"email": "hiker@example.com", "password": "trailmix123"})

    assert response.status_code == 200
    assert "session" in response.cookies


def test_fr38_login_rejects_wrong_password(client):
    _register(client, password="trailmix123")

    response = client.post("/api/v1/auth/login", json={"email": "hiker@example.com", "password": "wrong"})

    assert response.status_code == 401
    assert response.json()["detail"]["error"]["code"] == "INVALID_CREDENTIALS"


def test_fr38_login_rejects_an_unknown_email(client):
    response = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "whatever"})

    assert response.status_code == 401
    assert response.json()["detail"]["error"]["code"] == "INVALID_CREDENTIALS"


def test_fr38_logout_clears_the_session_cookie(client):
    _register(client)
    assert "session" in client.cookies  # sanity: register really set it

    response = client.post("/api/v1/auth/logout", headers=_csrf_header(client))

    assert response.status_code == 204
    # response.cookies only reflects Set-Cookie headers on *this* response,
    # so it can't tell "deleted" from "never set" -- check the client's
    # jar (which does track deletion) and the Max-Age=0 that causes it
    assert "session" not in client.cookies
    assert "csrf_token" not in client.cookies
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_logout_without_a_session_is_unauthenticated(client):
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 401
    assert response.json()["detail"]["error"]["code"] == "UNAUTHENTICATED"


def test_logout_without_a_csrf_header_is_rejected(client):
    _register(client)

    # The session cookie alone is insufficient; this request omits the CSRF header.
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 403
    assert response.json()["detail"]["error"]["code"] == "CSRF_FAILED"


def test_logout_with_a_mismatched_csrf_header_is_rejected(client):
    _register(client)

    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "not-the-real-token"})

    assert response.status_code == 403
    assert response.json()["detail"]["error"]["code"] == "CSRF_FAILED"


def test_auth_me_returns_the_current_user_when_logged_in(client):
    _register(client, email="hiker@example.com")

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "hiker@example.com"


def test_auth_me_is_unauthenticated_with_no_session(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"]["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("session_problem", ["invalid_signature", "expired"])
def test_fr38_auth_me_rejects_invalid_or_expired_sessions(client, session_problem):
    # Use an existing account so rejection must come from token validation.
    registration = _register(client)
    assert registration.status_code == 201
    payload = {
        "sub": registration.json()["id"],
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    signing_secret = settings.jwt_secret
    if session_problem == "expired":
        payload["exp"] = datetime.now(UTC) - timedelta(minutes=1)
    else:
        signing_secret += "-incorrect-test-key"
    session_token = jwt.encode(payload, signing_secret, algorithm="HS256")

    response = client.get("/api/v1/auth/me", headers={"Cookie": f"session={session_token}"})

    assert response.status_code == 401
    assert response.json()["detail"]["error"]["code"] == "UNAUTHENTICATED"


def test_fr38_auth_me_rejects_a_signed_token_for_a_nonexistent_account(client, db_session):
    unknown_user_id = uuid.uuid4()
    assert db_session.get(User, unknown_user_id) is None
    session_token = create_session_token(unknown_user_id)

    response = client.get("/api/v1/auth/me", headers={"Cookie": f"session={session_token}"})

    assert response.status_code == 401
    assert response.json()["detail"]["error"]["code"] == "UNAUTHENTICATED"
