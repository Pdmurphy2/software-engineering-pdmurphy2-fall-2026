"""Check place search without a real key or requests to an outside service"""

import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app


class GeocodingTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        key_patch = patch.dict("os.environ", {"ORS_API_KEY": "test-only-key"})
        key_patch.start()
        self.addCleanup(key_patch.stop)
        provider_patch = patch("httpx.get")
        self.provider = provider_patch.start()
        self.addCleanup(provider_patch.stop)
        self.place = {
            "geometry": {"type": "Point", "coordinates": [-107.669401, 38.021273]},
            "properties": {"label": "Ouray, CO, USA"},
        }

    def test_search_returns_named_coordinates_and_uses_the_existing_backend_key(self):
        self.provider.return_value = httpx.Response(200, json={"features": [self.place]})

        response = self.client.get("/api/places/search", params={"q": "  Ouray, CO  "})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"label": "Ouray, CO, USA", "lat": 38.021273, "lon": -107.669401},
        ])
        self.provider.assert_called_once_with(
            "https://api.heigit.org/pelias/v1/search",
            params={"api_key": "test-only-key", "text": "Ouray, CO", "boundary.country": "USA", "size": 5},
            timeout=10.0,
        )
        self.assertNotIn("test-only-key", response.text)

    def test_no_matches_is_a_successful_empty_list(self):
        self.provider.return_value = httpx.Response(200, json={"features": []})
        response = self.client.get("/api/places/search", params={"q": "Unmatched place"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_missing_short_blank_or_oversized_search_is_rejected_before_calling_provider(self):
        for params in ({}, {"q": "a"}, {"q": "   "}, {"q": " a "}, {"q": "x" * 201}):
            with self.subTest(params=params):
                response = self.client.get("/api/places/search", params=params)
                self.assertEqual(response.status_code, 422)
        self.provider.assert_not_called()

    def test_missing_key_returns_readable_error_without_a_provider_request(self):
        with patch.dict("os.environ", {"ORS_API_KEY": ""}):
            response = self.client.get("/api/places/search", params={"q": "Ouray"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.json()["detail"])
        self.provider.assert_not_called()

    def test_provider_errors_do_not_expose_the_key_or_provider_body(self):
        for status in (401, 403, 429, 500):
            with self.subTest(status=status):
                self.provider.return_value = httpx.Response(status, text="private provider details")
                response = self.client.get("/api/places/search", params={"q": "Ouray"})
                self.assertEqual(response.status_code, 502)
                self.assertNotIn("private provider details", response.text)
                self.assertNotIn("test-only-key", response.text)

    def test_timeout_returns_readable_error(self):
        self.provider.side_effect = httpx.ReadTimeout("private provider URL")
        response = self.client.get("/api/places/search", params={"q": "Ouray"})
        self.assertEqual(response.status_code, 502)
        self.assertIn("Could not reach", response.json()["detail"])
        self.assertNotIn("private provider URL", response.text)

    def test_malformed_payload_or_coordinates_returns_readable_error(self):
        invalid_places = [
            {},
            {"geometry": {"type": "Point", "coordinates": [-107]}, "properties": {"label": "Place"}},
            {"geometry": {"type": "Point", "coordinates": [181, 38]}, "properties": {"label": "Place"}},
            {"geometry": {"type": "Point", "coordinates": [-107, 91]}, "properties": {"label": "Place"}},
            {"geometry": {"type": "Point", "coordinates": [True, 38]}, "properties": {"label": "Place"}},
            {"geometry": {"type": "Point", "coordinates": ["-107", 38]}, "properties": {"label": "Place"}},
            {"geometry": {"type": "Point", "coordinates": [-107, 38]}, "properties": {"label": " "}},
        ]
        responses = [httpx.Response(200, text="not JSON"), httpx.Response(200, json={}),
                     httpx.Response(200, json={"features": {}})]
        responses.extend(httpx.Response(200, json={"features": [place]}) for place in invalid_places)
        for provider_response in responses:
            with self.subTest(body=provider_response.text):
                self.provider.return_value = provider_response
                response = self.client.get("/api/places/search", params={"q": "Ouray"})
                self.assertEqual(response.status_code, 502)
                self.assertIn("unreadable", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
