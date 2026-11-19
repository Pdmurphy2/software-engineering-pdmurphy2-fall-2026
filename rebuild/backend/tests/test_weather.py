"""Check forecast windows and failures using recorded weather responses"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app
from backend.weather import attach_weather, round_to_quarter_hour, weather_window


class WeatherTests(unittest.TestCase):
    def setUp(self):
        fixtures = Path(__file__).parent / "fixtures"
        self.forecast = json.loads((fixtures / "open_meteo_single.json").read_text())
        self.batch = json.loads((fixtures / "open_meteo_batch.json").read_text())
        self.eta = datetime(2026, 9, 19, 0, 15, tzinfo=timezone.utc)
        self.fetched_at = datetime(2026, 9, 19, tzinfo=timezone.utc)
        self.checkpoints = [
            {"lat": 38.48, "lon": -107.88, "eta": self.eta},
            {"lat": 38.49, "lon": -107.87, "eta": self.eta},
        ]

    def test_rounds_to_quarter_hours_with_halfway_cases_forward(self):
        before_half = datetime(2026, 9, 19, 0, 7, 29, tzinfo=timezone.utc)
        at_half = before_half + timedelta(seconds=1)
        near_midnight = datetime(2026, 9, 19, 23, 59, tzinfo=timezone.utc)
        self.assertEqual(round_to_quarter_hour(before_half).minute, 0)
        self.assertEqual(round_to_quarter_hour(at_half).minute, 15)
        self.assertEqual(round_to_quarter_hour(near_midnight),
                         datetime(2026, 9, 20, tzinfo=timezone.utc))

    def test_returns_three_slots_around_rounded_arrival(self):
        weather = weather_window(self.eta + timedelta(minutes=2), self.forecast, self.fetched_at)
        slots = weather["slots"]
        self.assertEqual(weather["status"], "available")
        self.assertEqual(weather["window_center"], self.eta)
        self.assertEqual([slot["time"] for slot in slots],
                         [self.eta - timedelta(minutes=15), self.eta, self.eta + timedelta(minutes=15)])
        self.assertEqual([slot["temperature_c"] for slot in slots], [24.4, 24.0, 23.6])
        self.assertEqual(slots[1]["description"], "Clear sky")
        self.assertEqual(weather["forecast_fetched_at"], self.fetched_at)

    def test_zero_measurements_are_preserved(self):
        series = self.forecast["minutely_15"]
        for variable in ("temperature_2m", "precipitation", "wind_gusts_10m", "weather_code"):
            series[variable][:3] = [0, 0, 0]
        weather = weather_window(self.eta, self.forecast, self.fetched_at)
        self.assertEqual(weather["status"], "available")
        self.assertEqual(weather["slots"][1]["temperature_c"], 0)
        self.assertEqual(weather["slots"][1]["precipitation_mm"], 0)
        self.assertEqual(weather["slots"][1]["wind_gust_kmh"], 0)

    def test_missing_or_invalid_measurements_are_partial_and_never_zero(self):
        series = self.forecast["minutely_15"]
        series["precipitation"][1] = None
        series["temperature_2m"][1] = "bad value"
        series["wind_gusts_10m"][1] = float("nan")
        weather = weather_window(self.eta, self.forecast, self.fetched_at)
        self.assertEqual(weather["status"], "partial")
        slot = weather["slots"][1]
        self.assertIsNone(slot["precipitation_mm"])
        self.assertIsNone(slot["temperature_c"])
        self.assertIsNone(slot["wind_gust_kmh"])

    def test_short_arrays_and_missing_fields_do_not_crash(self):
        self.forecast["minutely_15"]["precipitation"] = []
        del self.forecast["minutely_15"]["wind_gusts_10m"]
        weather = weather_window(self.eta, self.forecast, self.fetched_at)
        self.assertEqual(weather["status"], "partial")
        self.assertIsNone(weather["slots"][0]["precipitation_mm"])

    def test_unknown_codes_are_not_labeled_clear(self):
        self.forecast["minutely_15"]["weather_code"][1] = 999
        weather = weather_window(self.eta, self.forecast, self.fetched_at)
        self.assertEqual(weather["status"], "partial")
        self.assertIsNone(weather["slots"][1]["description"])

    def test_arrival_beyond_forecast_coverage_is_unavailable(self):
        weather = weather_window(self.eta + timedelta(days=20), self.forecast, self.fetched_at)
        self.assertEqual(weather["status"], "unavailable")
        self.assertTrue(all(slot["weather_code"] is None for slot in weather["slots"]))

    @patch("httpx.get")
    def test_batches_locations_and_matches_responses_by_position(self, provider):
        # The recorded provider echoes identical coordinates for these two locations
        self.batch[1]["minutely_15"]["temperature_2m"][1] = 10
        provider.return_value = httpx.Response(200, json=self.batch)
        attach_weather(self.checkpoints)

        provider.assert_called_once()
        request = provider.call_args
        self.assertEqual(request.args[0], "https://api.open-meteo.com/v1/forecast")
        self.assertEqual(request.kwargs["params"]["latitude"], "38.48,38.49")
        self.assertEqual(request.kwargs["params"]["longitude"], "-107.88,-107.87")
        self.assertEqual(request.kwargs["params"]["timezone"], "UTC")
        self.assertEqual(request.kwargs["params"]["forecast_days"], 8)
        self.assertEqual(self.checkpoints[0]["weather"]["slots"][1]["temperature_c"], 24)
        self.assertEqual(self.checkpoints[1]["weather"]["slots"][1]["temperature_c"], 10)

    @patch("httpx.get")
    def test_accepts_single_location_object_responses(self, provider):
        provider.return_value = httpx.Response(200, json=self.forecast)
        checkpoints = self.checkpoints[:1]
        attach_weather(checkpoints)
        self.assertEqual(checkpoints[0]["weather"]["status"], "available")

    @patch("httpx.get")
    def test_provider_failures_preserve_checkpoints_as_weather_unavailable(self, provider):
        for failure in (httpx.ReadTimeout("Timed out"), httpx.Response(503)):
            with self.subTest(failure=type(failure).__name__):
                provider.side_effect = failure if isinstance(failure, Exception) else None
                provider.return_value = failure
                attach_weather(self.checkpoints)
                self.assertEqual(len(self.checkpoints), 2)
                self.assertTrue(all(point["weather"]["status"] == "unavailable"
                                    for point in self.checkpoints))

    @patch("httpx.get")
    def test_bad_json_or_wrong_location_count_is_unavailable(self, provider):
        for response in (httpx.Response(200, text="HTML"), httpx.Response(200, json=[])):
            with self.subTest(response=response.text):
                provider.return_value = response
                attach_weather(self.checkpoints)
                self.assertTrue(all(point["weather"]["status"] == "unavailable"
                                    for point in self.checkpoints))

    @patch("httpx.get")
    def test_one_malformed_location_does_not_discard_other_locations(self, provider):
        provider.return_value = httpx.Response(200, json=[{}, self.forecast])
        attach_weather(self.checkpoints)
        self.assertEqual(self.checkpoints[0]["weather"]["status"], "unavailable")
        self.assertEqual(self.checkpoints[1]["weather"]["status"], "available")

    @patch("httpx.get")
    def test_empty_checkpoints_do_not_request_weather(self, provider):
        attach_weather([])
        provider.assert_not_called()

    @patch("httpx.get")
    @patch("httpx.post")
    def test_api_returns_weather_with_route_and_checkpoints(self, routing_provider, weather_provider):
        fixtures = Path(__file__).parent / "fixtures"
        route = json.loads((fixtures / "ors_hiking_route.json").read_text())
        routing_provider.return_value = httpx.Response(200, json=route)
        departure = datetime.now(timezone.utc) + timedelta(hours=2)
        center = round_to_quarter_hour(departure)

        # Shift recorded values to future timestamps so request validation still applies
        forecast = deepcopy(self.forecast)
        series = forecast["minutely_15"]
        series["weather_code"][1] = 97  # Current provider code for heavy thunderstorms
        for variable in series:
            if variable != "time":
                series[variable] = series[variable][:6]
        series["time"] = [(center + timedelta(minutes=15 * offset)).isoformat()
                          for offset in range(-1, 5)]
        weather_provider.return_value = httpx.Response(200, json=[forecast] * 4)
        trip = {
            "origin": {"lat": 38.483141, "lon": -107.882607},
            "destination": {"lat": 38.464696, "lon": -107.879},
            "mode": "hiking", "departure_at": departure.isoformat(),
        }
        with patch.dict("os.environ", {"ORS_API_KEY": "test-only-key"}), TestClient(app) as client:
            response = client.post("/api/trips/plan", json=trip)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["checkpoints"]), 4)
        weather = response.json()["checkpoints"][0]["weather"]
        self.assertEqual(weather["status"], "available")
        self.assertEqual(len(weather["slots"]), 3)
        self.assertIsNotNone(weather["forecast_fetched_at"])
        self.assertEqual(weather["severity"], 4)
        self.assertEqual(weather["worst_slot"]["weather_code"], 97)
        self.assertEqual(response.json()["weather_summary"]["severity"], 4)
        self.assertEqual(response.json()["weather_summary"]["worst_checkpoint_seq"], 0)


if __name__ == "__main__":
    unittest.main()
