"""Check hiking estimates against known distances and different terrain"""

import json
import math
from pathlib import Path
import unittest

from backend.distance import horizontal_distance_m
from backend.hiking import cumulative_hiking_times


class HikingTimeTests(unittest.TestCase):
    def test_one_degree_at_the_equator_is_about_111_km(self):
        distance_m = horizontal_distance_m([0, 0], [1, 0])
        self.assertAlmostEqual(distance_m, 111195, delta=1)

    def test_distance_crosses_the_date_line_without_going_around_the_world(self):
        distance_m = horizontal_distance_m([179, 0], [-179, 0])
        self.assertAlmostEqual(distance_m, 222390, delta=1)

    def test_empty_and_single_point_routes_have_no_travel_time(self):
        self.assertEqual(cumulative_hiking_times([]), [])
        self.assertEqual(cumulative_hiking_times([[-107, 38, 100]]), [0.0])

    def test_one_km_on_flat_ground_takes_about_twelve_minutes(self):
        coordinates = [[-107, 38, 100], [-107, 38.009, 100]]
        times = cumulative_hiking_times(coordinates)
        self.assertEqual(times[0], 0)
        self.assertAlmostEqual(times[-1], 720, delta=36)

    def test_uphill_is_slower_and_gentle_downhill_is_faster_than_flat(self):
        flat = [[-107, 38, 100], [-107, 38.009, 100]]
        uphill = [[-107, 38, 100], [-107, 38.009, 200]]
        downhill = [[-107, 38, 100], [-107, 38.009, 50]]

        flat_time = cumulative_hiking_times(flat)[-1]
        self.assertGreater(cumulative_hiking_times(uphill)[-1], flat_time)
        self.assertLess(cumulative_hiking_times(downhill)[-1], flat_time)

    def test_steep_downhill_is_slower_than_flat(self):
        flat = [[-107, 38, 1000], [-107, 38.009, 1000]]
        steep_downhill = [[-107, 38, 1000], [-107, 38.009, 100]]
        self.assertGreater(
            cumulative_hiking_times(steep_downhill)[-1],
            cumulative_hiking_times(flat)[-1],
        )

    def test_speed_floor_keeps_extreme_climbs_finite(self):
        coordinates = [[-107, 38, 100], [-107, 38.009, 2100]]
        duration_s = cumulative_hiking_times(coordinates)[-1]
        self.assertTrue(math.isfinite(duration_s))
        self.assertGreater(duration_s, 0)
        self.assertLess(duration_s, 3 * 3600)

    def test_repeated_points_do_not_add_time_or_divide_by_zero(self):
        coordinates = [
            [-107, 38, 100], [-107, 38, 100],
            [-107, 38.009, 100], [-107, 38.009, 100],
        ]
        times = cumulative_hiking_times(coordinates)
        self.assertEqual(len(times), len(coordinates))
        self.assertEqual(times[0], times[1])
        self.assertEqual(times[2], times[3])

    def test_cumulative_time_stays_aligned_with_route_points_and_never_decreases(self):
        path = Path(__file__).parent / "fixtures" / "ors_hiking_route.json"
        data = json.loads(path.read_text())
        coordinates = data["features"][0]["geometry"]["coordinates"]
        times = cumulative_hiking_times(coordinates)

        self.assertEqual(len(times), len(coordinates))
        self.assertEqual(times[0], 0)
        for earlier, later in zip(times, times[1:]):
            self.assertGreaterEqual(later, earlier)
        self.assertAlmostEqual(times[-1] / 60, 37, delta=9)

    def test_densely_sampled_climbs_do_not_lose_their_elevation_gain(self):
        durations = []
        for segment_count in (50, 100):
            coordinates = []
            for index in range(segment_count + 1):
                fraction = index / segment_count
                coordinates.append([-107, 38 + 0.0036 * fraction, 100 + 80 * fraction])
            durations.append(cumulative_hiking_times(coordinates)[-1])

        self.assertAlmostEqual(durations[0], durations[1], delta=durations[0] * 0.15)

    def test_bends_use_walked_distance_instead_of_the_shortcut_between_endpoints(self):
        # Two 3 m segments with the same climb should take the same time after a bend
        latitude_step = 3 / 111320
        longitude_step = 3 / (111320 * math.cos(math.radians(38)))
        straight = [
            [-107, 38, 100],
            [-107, 38 + latitude_step, 101.2],
            [-107, 38 + 2 * latitude_step, 102.4],
        ]
        bent = [straight[0], straight[1], [-107 + longitude_step, 38 + latitude_step, 102.4]]

        straight_time = cumulative_hiking_times(straight)[-1]
        bent_time = cumulative_hiking_times(bent)[-1]
        self.assertAlmostEqual(straight_time, bent_time, delta=straight_time * 0.01)


if __name__ == "__main__":
    unittest.main()
