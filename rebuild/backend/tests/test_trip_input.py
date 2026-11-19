"""Check trip requests through FastAPI without calling outside services"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app


class TripInputTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        # Keep weather offline too; route validation still works when weather is unavailable
        weather_patch = patch("httpx.get", return_value=httpx.Response(503))
        self.weather_provider = weather_patch.start()
        self.addCleanup(weather_patch.stop)

        # Input tests use a recorded route so they never contact the real provider
        fixture_path = Path(__file__).parent / "fixtures" / "ors_hiking_route.json"
        route_data = json.loads(fixture_path.read_text())
        route_response = httpx.Response(200, json=route_data)
        provider_patch = patch("httpx.post", return_value=route_response)
        self.provider = provider_patch.start()
        self.addCleanup(provider_patch.stop)
        key_patch = patch.dict("os.environ", {"ORS_API_KEY": "test-only-key"})
        key_patch.start()
        self.addCleanup(key_patch.stop)

        # Use a future departure so the test does not depend on today's date
        self.departure = datetime.now(timezone.utc) + timedelta(hours=2)
        self.trip = {
            "origin": {"lat": 38.48, "lon": -107.88},
            "destination": {"lat": 38.55, "lon": -107.92},
            "mode": "driving",
            "departure_at": self.departure.isoformat(),
        }

    def test_accepts_both_travel_modes_and_returns_the_trip(self):
        for mode in ("driving", "hiking"):
            with self.subTest(mode=mode):
                self.trip["mode"] = mode
                response = self.client.post("/api/trips/plan", json=self.trip)

                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["message"], "Route found")
                self.assertEqual(result["trip"]["origin"], self.trip["origin"])
                self.assertEqual(result["trip"]["destination"], self.trip["destination"])
                self.assertEqual(result["trip"]["mode"], mode)
                self.assertEqual(datetime.fromisoformat(result["trip"]["departure_at"]), self.departure)
                self.assertIn("route", result)

    def test_accepts_zero_and_geographic_coordinate_boundaries(self):
        for point in ({"lat": 0, "lon": 0}, {"lat": -90, "lon": -180},
                      {"lat": 90, "lon": 180}):
            with self.subTest(point=point):
                self.trip["origin"] = point
                self.trip["destination"] = point
                response = self.client.post("/api/trips/plan", json=self.trip)
                self.assertEqual(response.status_code, 200)

    def test_rejects_invalid_coordinates_in_either_point(self):
        for point_name in ("origin", "destination"):
            for coordinate, value in (
                ("lat", -90.01), ("lat", 90.01),
                ("lon", -180.01), ("lon", 180.01),
                ("lat", "not a number"), ("lon", "NaN"), ("lon", "Infinity"),
            ):
                with self.subTest(point=point_name, coordinate=coordinate, value=value):
                    trip = deepcopy(self.trip)
                    trip[point_name][coordinate] = value
                    response = self.client.post("/api/trips/plan", json=trip)

                    self.assertEqual(response.status_code, 422)
                    self.assertEqual( response.json()["detail"][0]["loc"], ["body", point_name, coordinate])
                    self.provider.assert_not_called()

    def test_rejects_missing_trip_fields(self):
        for field in self.trip:
            with self.subTest(field=field):
                trip = deepcopy(self.trip)
                del trip[field]
                response = self.client.post("/api/trips/plan", json=trip)
                self.assertEqual(response.status_code, 422)

    def test_rejects_a_point_without_longitude(self):
        del self.trip["origin"]["lon"]
        response = self.client.post("/api/trips/plan", json=self.trip)
        self.assertEqual(response.status_code, 422)

    def test_rejects_an_unsupported_travel_mode(self):
        self.trip["mode"] = "cycling"
        response = self.client.post("/api/trips/plan", json=self.trip)
        self.assertEqual(response.status_code, 422)

    def test_rejects_invalid_or_timezone_free_departures(self):
        for departure in ("tomorrow", self.departure.replace(tzinfo=None).isoformat()):
            with self.subTest(departure=departure):
                self.trip["departure_at"] = departure
                response = self.client.post("/api/trips/plan", json=self.trip)
                self.assertEqual(response.status_code, 422)

    def test_rejects_departures_outside_the_seven_day_window(self):
        now = datetime.now(timezone.utc)
        for departure in (now - timedelta(minutes=1), now + timedelta(days=8)):
            with self.subTest(departure=departure):
                self.trip["departure_at"] = departure.isoformat()
                response = self.client.post("/api/trips/plan", json=self.trip)
                self.assertEqual(response.status_code, 422)

    def test_normalizes_a_timezone_offset_to_utc(self):
        local_departure = self.departure.astimezone(timezone(timedelta(hours=-7)))
        self.trip["departure_at"] = local_departure.isoformat()
        response = self.client.post("/api/trips/plan", json=self.trip)

        self.assertEqual(response.status_code, 200)
        departure = datetime.fromisoformat(response.json()["trip"]["departure_at"])
        self.assertEqual(departure, self.departure)
        self.assertEqual(departure.utcoffset(), timedelta(0))

    def test_trip_endpoint_requires_post(self):
        response = self.client.get("/api/trips/plan")
        self.assertEqual(response.status_code, 405)


if __name__ == "__main__":
    unittest.main()
