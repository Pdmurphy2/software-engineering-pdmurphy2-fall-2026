import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Trail
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(db_session):
    # https:// base_url for the same reason as test_auth_api.py -- rating/
    # favoriting need a real session, which needs the Secure cookie to
    # actually round-trip through httpx's cookie jar (see that file's
    # fixture comment for the full explanation)
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()


@pytest.fixture
def blue_lakes_id(db_session):
    # migration 0004 seeds this for real -- not created by the test itself
    trail = db_session.scalar(select(Trail).where(Trail.name == "Blue Lakes Trail #201"))
    assert trail is not None
    return trail.id


def _register_and_get_csrf(client: TestClient) -> dict:
    response = client.post("/api/v1/auth/register", json={"email": "hiker@example.com", "password": "trailmix123"})
    assert response.status_code == 201
    return {"X-CSRF-Token": client.cookies["csrf_token"]}


def test_fr61_list_trails_returns_the_seeded_catalog(client):
    response = client.get("/api/v1/trails")

    assert response.status_code == 200
    names = {t["name"] for t in response.json()}
    assert "Blue Lakes Trail #201" in names
    assert len(names) >= 5


def test_fr61_search_is_a_case_insensitive_substring_match(client):
    response = client.get("/api/v1/trails", params={"q": "blue lakes"})

    assert response.status_code == 200
    names = {t["name"] for t in response.json()}
    assert names == {"Blue Lakes Trail #201"}


def test_fr61_search_with_no_matches_returns_an_empty_list(client):
    response = client.get("/api/v1/trails", params={"q": "zzznonexistenttrail"})

    assert response.status_code == 200
    assert response.json() == []


def test_fr62_trail_detail_includes_distance_and_elevation(client, blue_lakes_id):
    response = client.get(f"/api/v1/trails/{blue_lakes_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["distance_m"] > 0
    assert body["elevation_gain_m"] > 0
    assert body["trailhead"]["lat"] == pytest.approx(38.0339793)


def test_trail_detail_404s_for_an_unknown_id(client):
    response = client.get("/api/v1/trails/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json()["detail"]["error"]["code"] == "NOT_FOUND"


def test_a_trail_with_no_ratings_shows_none_not_zero(client, blue_lakes_id):
    response = client.get(f"/api/v1/trails/{blue_lakes_id}")

    body = response.json()
    assert body["average_rating"] is None  # unrated, not "rated 0 stars" (FR-65)
    assert body["rating_count"] == 0


def test_fr64_rating_a_trail_updates_the_average(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 4}, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["average_rating"] == pytest.approx(4.0)
    assert body["rating_count"] == 1


def test_fr64_rerating_replaces_rather_than_duplicating(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)
    client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 2}, headers=headers)

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 5}, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["average_rating"] == pytest.approx(5.0)
    assert body["rating_count"] == 1


def test_rating_requires_a_real_session(client, blue_lakes_id):
    response = client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 3})

    assert response.status_code == 401


def test_rating_requires_a_matching_csrf_header(client, blue_lakes_id):
    client.post("/api/v1/auth/register", json={"email": "hiker@example.com", "password": "trailmix123"})

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 3})

    assert response.status_code == 403


def test_fr64_rejects_a_star_value_above_the_range(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 6}, headers=headers)

    assert response.status_code == 422


def test_fr64_rejects_a_star_value_below_the_range(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 0}, headers=headers)

    assert response.status_code == 422


def test_rating_an_unknown_trail_is_404(client):
    headers = _register_and_get_csrf(client)

    response = client.post(
        "/api/v1/trails/00000000-0000-0000-0000-000000000000/rating", json={"stars": 3}, headers=headers
    )

    assert response.status_code == 404


def test_deleting_a_rating_removes_it(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)
    client.post(f"/api/v1/trails/{blue_lakes_id}/rating", json={"stars": 3}, headers=headers)

    response = client.delete(f"/api/v1/trails/{blue_lakes_id}/rating", headers=headers)

    assert response.status_code == 204
    detail = client.get(f"/api/v1/trails/{blue_lakes_id}").json()
    assert detail["rating_count"] == 0


def test_fr66_favoriting_makes_it_appear_in_me_favorites(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/favorite", headers=headers)

    assert response.status_code == 204
    favorites = client.get("/api/v1/me/favorites").json()
    assert any(t["id"] == str(blue_lakes_id) for t in favorites)


def test_fr66_unfavoriting_removes_it(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)
    client.post(f"/api/v1/trails/{blue_lakes_id}/favorite", headers=headers)

    response = client.delete(f"/api/v1/trails/{blue_lakes_id}/favorite", headers=headers)

    assert response.status_code == 204
    favorites = client.get("/api/v1/me/favorites").json()
    assert not any(t["id"] == str(blue_lakes_id) for t in favorites)


def test_favoriting_twice_does_not_duplicate(client, blue_lakes_id):
    headers = _register_and_get_csrf(client)
    client.post(f"/api/v1/trails/{blue_lakes_id}/favorite", headers=headers)

    response = client.post(f"/api/v1/trails/{blue_lakes_id}/favorite", headers=headers)

    assert response.status_code == 204
    favorites = client.get("/api/v1/me/favorites").json()
    assert len(favorites) == 1


def test_favorite_requires_a_real_session(client, blue_lakes_id):
    response = client.post(f"/api/v1/trails/{blue_lakes_id}/favorite")

    assert response.status_code == 401


def test_me_favorites_requires_a_real_session(client):
    response = client.get("/api/v1/me/favorites")

    assert response.status_code == 401


def test_favoriting_an_unknown_trail_is_404(client):
    headers = _register_and_get_csrf(client)

    response = client.post("/api/v1/trails/00000000-0000-0000-0000-000000000000/favorite", headers=headers)

    assert response.status_code == 404
