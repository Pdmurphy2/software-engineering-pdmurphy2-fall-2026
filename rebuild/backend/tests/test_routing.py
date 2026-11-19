"""Check route requests and provider failures without using a real API key"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        weather_patch = patch("httpx.get", return_value=httpx.Response(503))
        weather_patch.start()
        self.addCleanup(weather_patch.stop)
        self.trip = {
            "origin": {"lat": 38.4783, "lon": -107.8762},
            "destination": {"lat": 38.1567, "lon": -107.7563},
            "mode": "driving",
            "departure_at": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        }

        # Replace only the outgoing provider request, keeping our whole endpoint in the test
        provider_patch = patch("httpx.post")
        self.provider = provider_patch.start()
        self.addCleanup(provider_patch.stop)
        key_patch = patch.dict("os.environ", {"ORS_API_KEY": "test-only-key"})
        key_patch.start()
        self.addCleanup(key_patch.stop)

    def test_driving_request_uses_longitude_first_and_returns_route_totals(self):
        fixture_path = Path(__file__).parent / "fixtures" / "ors_driving_route.json"
        data = json.loads(fixture_path.read_text())
        self.provider.return_value = httpx.Response(200, json=data)

        response = self.client.post("/api/trips/plan", json=self.trip)

        self.assertEqual(response.status_code, 200)
        route = response.json()["route"]
        self.assertEqual(route["distance_m"], 43761.3)
        self.assertEqual(route["duration_s"], 2252.3)
        checkpoints = response.json()["checkpoints"]
        self.assertEqual([point["offset_s"] for point in checkpoints], [0, 900, 1800, 2252.3])
        self.assertEqual(checkpoints[0]["weather"]["status"], "unavailable")
        self.assertEqual(response.json()["weather_summary"]["severity_label"], "Unknown")
        self.assertEqual(response.json()["weather_summary"]["unknown_checkpoints"], len(checkpoints))
        arrival = datetime.fromisoformat(checkpoints[-1]["eta"])
        departure = datetime.fromisoformat(self.trip["departure_at"])
        self.assertEqual(arrival, departure + timedelta(seconds=route["duration_s"]))
        self.assertNotIn("elapsed_seconds", route)
        self.assertEqual(route["coordinates"], data["features"][0]["geometry"]["coordinates"])
        self.provider.assert_called_once_with(
            "https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson",
            json={"coordinates": [[-107.8762, 38.4783], [-107.7563, 38.1567]]},
            headers={"Authorization": "test-only-key"},
            timeout=10.0,
        )

    def test_hiking_requests_elevation_and_does_not_use_provider_time(self):
        fixture_path = Path(__file__).parent / "fixtures" / "ors_hiking_route.json"
        data = json.loads(fixture_path.read_text())
        # Make provider time clearly wrong so this proves we calculate our own hiking time
        data["features"][0]["properties"]["summary"]["duration"] = 999999
        self.provider.return_value = httpx.Response(200, json=data)
        self.trip["mode"] = "hiking"

        response = self.client.post("/api/trips/plan", json=self.trip)

        self.assertEqual(response.status_code, 200)
        route = response.json()["route"]
        self.assertEqual(route["distance_m"], 3055.2)
        self.assertAlmostEqual(route["duration_s"] / 60, 37, delta=9)
        checkpoints = response.json()["checkpoints"]
        self.assertEqual([point["offset_s"] for point in checkpoints[:-1]], [0, 900, 1800])
        self.assertEqual(checkpoints[-1]["offset_s"], route["duration_s"])
        self.assertIsNotNone(checkpoints[1]["elevation_m"])
        self.assertEqual(route["coordinates"][0], [-107.882607, 38.483141, 1766.0])
        request = self.provider.call_args
        self.assertTrue(request.args[0].endswith("/foot-hiking/geojson"))
        self.assertTrue(request.kwargs["json"]["elevation"])

    def test_missing_key_returns_service_unavailable_without_a_provider_request(self):
        with patch.dict("os.environ", {"ORS_API_KEY": ""}):
            response = self.client.post("/api/trips/plan", json=self.trip)

        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.json()["detail"])
        self.provider.assert_not_called()

    def test_missing_route_returns_a_clear_bad_request(self):
        self.provider.return_value = httpx.Response(404, json={"error": {"message": "No route"}})
        response = self.client.post("/api/trips/plan", json=self.trip)
        self.assertEqual(response.status_code, 400)
        self.assertIn("No route", response.json()["detail"])

    def test_provider_errors_return_bad_gateway_without_forwarding_the_provider_body(self):
        for status in (401, 429, 500):
            with self.subTest(status=status):
                self.provider.return_value = httpx.Response(status, text="provider internals")
                response = self.client.post("/api/trips/plan", json=self.trip)

                self.assertEqual(response.status_code, 502)
                self.assertNotIn("provider internals", response.text)

    def test_timeout_returns_a_readable_provider_error(self):
        self.provider.side_effect = httpx.ReadTimeout("Request timed out")
        response = self.client.post("/api/trips/plan", json=self.trip)
        self.assertEqual(response.status_code, 502)
        self.assertIn("Could not reach", response.json()["detail"])

    def test_malformed_provider_responses_return_bad_gateway(self):
        for response in (
            httpx.Response(200, text="not JSON"),
            httpx.Response(200, json={"features": []}),
            httpx.Response(200, json={"features": [{"geometry": {}}]}),
        ):
            with self.subTest(body=response.text):
                self.provider.return_value = response
                result = self.client.post("/api/trips/plan", json=self.trip)
                self.assertEqual(result.status_code, 502)

    def test_hiking_without_elevation_is_rejected(self):
        fixture_path = Path(__file__).parent / "fixtures" / "ors_driving_route.json"
        self.provider.return_value = httpx.Response(200, json=json.loads(fixture_path.read_text()))
        self.trip["mode"] = "hiking"
        response = self.client.post("/api/trips/plan", json=self.trip)
        self.assertEqual(response.status_code, 502)

    def test_incomplete_driving_timing_returns_a_provider_error(self):
        fixture_path = Path(__file__).parent / "fixtures" / "ors_driving_route.json"
        data = json.loads(fixture_path.read_text())
        data["features"][0]["properties"]["segments"][0]["steps"] = []
        self.provider.return_value = httpx.Response(200, json=data)
        response = self.client.post("/api/trips/plan", json=self.trip)
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
