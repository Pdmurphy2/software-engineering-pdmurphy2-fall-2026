"""Check checkpoint schedules, positions, and estimated arrival times"""

from datetime import datetime, timedelta, timezone
import unittest

from backend.checkpoints import generate_checkpoints


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.coordinates = [[0, 0, 100], [0.03, 0, 130]]
        self.departure = datetime(2026, 11, 15, 12, tzinfo=timezone.utc)

    def test_places_departure_every_fifteen_minutes_and_arrival(self):
        checkpoints = generate_checkpoints(self.coordinates, [0, 2400], self.departure)
        self.assertEqual([point["offset_s"] for point in checkpoints], [0, 900, 1800, 2400])
        self.assertEqual([point["seq"] for point in checkpoints], [0, 1, 2, 3])
        self.assertEqual(checkpoints[1]["eta"], self.departure + timedelta(minutes=15))
        self.assertEqual(checkpoints[-1]["eta"], self.departure + timedelta(minutes=40))

    def test_interpolates_location_elevation_and_distance_using_time(self):
        checkpoints = generate_checkpoints(self.coordinates, [0, 1800], self.departure)
        midpoint = checkpoints[1]
        self.assertAlmostEqual(midpoint["lon"], 0.015)
        self.assertEqual(midpoint["lat"], 0)
        self.assertEqual(midpoint["elevation_m"], 115)
        self.assertAlmostEqual(midpoint["cumulative_distance_m"],
                               checkpoints[-1]["cumulative_distance_m"] / 2)

    def test_uses_the_containing_segment_instead_of_whole_route_average_speed(self):
        coordinates = [[0, 0], [0.01, 0], [0.02, 0]]
        checkpoints = generate_checkpoints(coordinates, [0, 600, 1800], self.departure)
        self.assertAlmostEqual(checkpoints[1]["lon"], 0.0125)
        self.assertIsNone(checkpoints[1]["elevation_m"])

    def test_keeps_departure_and_arrival_on_a_trip_shorter_than_two_minutes(self):
        checkpoints = generate_checkpoints(self.coordinates, [0, 60], self.departure)
        self.assertEqual([point["offset_s"] for point in checkpoints], [0, 60])
        self.assertEqual(checkpoints[0]["lon"], self.coordinates[0][0])
        self.assertEqual(checkpoints[-1]["lon"], self.coordinates[-1][0])

    def test_exact_fifteen_minute_arrival_is_not_duplicated(self):
        checkpoints = generate_checkpoints(self.coordinates, [0, 1800], self.departure)
        self.assertEqual([point["offset_s"] for point in checkpoints], [0, 900, 1800])

    def test_repeated_times_preserve_both_exact_endpoints(self):
        coordinates = [[0, 0], [0.01, 0], [0.02, 0], [0.03, 0]]
        checkpoints = generate_checkpoints(coordinates, [0, 0, 900, 900], self.departure)
        self.assertEqual(checkpoints[0]["lon"], 0)
        self.assertEqual(checkpoints[-1]["lon"], 0.03)

    def test_zero_duration_preserves_departure_and_arrival_without_dividing_by_zero(self):
        checkpoints = generate_checkpoints(self.coordinates, [0, 0], self.departure)
        self.assertEqual(len(checkpoints), 2)
        self.assertEqual(checkpoints[0]["lon"], 0)
        self.assertEqual(checkpoints[-1]["lon"], 0.03)
        self.assertEqual(checkpoints[0]["eta"], checkpoints[-1]["eta"])

    def test_date_line_interpolation_stays_near_the_date_line(self):
        coordinates = [[179, 0], [-179, 0]]
        checkpoints = generate_checkpoints(coordinates, [0, 1800], self.departure)
        self.assertAlmostEqual(abs(checkpoints[1]["lon"]), 180)

    def test_rejects_misaligned_or_decreasing_times(self):
        for times in ([0], [10, 900], [0, -1], [0, float("inf")]):
            with self.subTest(times=times):
                with self.assertRaises(ValueError):
                    generate_checkpoints(self.coordinates, times, self.departure)


if __name__ == "__main__":
    unittest.main()
