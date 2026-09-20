import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import User
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(db_session):
    # same rollback-based isolation as test_trips_api.py's client fixture
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client: TestClient, email: str = "hiker@example.com", password: str = "trailmix123"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password})


def test_fr38_register_creates_account_and_sets_session_cookie(client):
    response = _register(client)

    assert response.status_code == 201
    assert response.json()["email"] == "hiker@example.com"
    assert "session" in response.cookies


def test_fr38_register_stores_a_hash_not_the_raw_password(client, db_session):
    _register(client, password="trailmix123")

    user = db_session.scalar(select(User).where(User.email == "hiker@example.com"))
    assert user is not None
    assert user.password_hash != "trailmix123"
    assert user.password_hash.startswith("$argon2")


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

    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 204
    # response.cookies only reflects Set-Cookie headers on *this* response,
    # so it can't tell "deleted" from "never set" -- check the client's
    # jar (which does track deletion) and the Max-Age=0 that causes it
    assert "session" not in client.cookies
    assert "max-age=0" in response.headers["set-cookie"].lower()
