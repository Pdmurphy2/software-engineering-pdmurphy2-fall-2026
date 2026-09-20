import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import User
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(db_session):
    # same rollback-based isolation as test_trips_api.py's client fixture.
    # base_url is https:// here specifically (unlike that fixture) --
    # TestClient's default http://testserver host means httpx's cookie jar
    # never resends a Secure cookie (real browsers/curl special-case
    # "localhost" as a trustworthy origin for this; httpx doesn't), which
    # would make every auth test past the first request see no session at
    # all. Confirmed this is a test-harness artifact, not a real bug, by
    # checking curl against the actual running server first -- it resends
    # the cookie correctly over plain http://localhost.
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

    # a real session cookie is present (and would be sent automatically by
    # a browser on a cross-site request too) -- only the header is missing,
    # which is exactly the case CSRF protection exists for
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
