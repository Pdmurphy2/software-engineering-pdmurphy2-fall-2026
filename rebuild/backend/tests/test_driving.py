"""Check how provider driving times are shared across route points"""

import unittest

from backend.driving import cumulative_driving_times


class DrivingTimeTests(unittest.TestCase):
    def test_shares_an_instruction_time_in_proportion_to_segment_lengths(self):
        coordinates = [[0, 0], [0.01, 0], [0.03, 0]]
        steps = [{"duration": 300, "way_points": [0, 2]}]
        times = cumulative_driving_times(coordinates, steps, 300)
        self.assertEqual(times[0], 0)
        self.assertAlmostEqual(times[1], 100)
        self.assertEqual(times[2], 300)

    def test_distinct_instructions_keep_their_different_speeds(self):
        coordinates = [[0, 0], [0.01, 0], [0.02, 0]]
        steps = [
            {"duration": 60, "way_points": [0, 1]},
            {"duration": 240, "way_points": [1, 2]},
        ]
        self.assertEqual(cumulative_driving_times(coordinates, steps, 300), [0, 60, 300])

    def test_aligns_rounded_instruction_times_with_the_provider_total(self):
        coordinates = [[0, 0], [0.01, 0], [0.02, 0]]
        steps = [{"duration": 100.1, "way_points": [0, 2]}]
        times = cumulative_driving_times(coordinates, steps, 100)
        self.assertAlmostEqual(times[1], 50)
        self.assertEqual(times[-1], 100)

    def test_zero_length_instruction_counts_its_time_once(self):
        coordinates = [[0, 0], [0, 0], [0, 0]]
        steps = [{"duration": 5, "way_points": [0, 2]}]
        self.assertEqual(cumulative_driving_times(coordinates, steps, 5), [0, 5, 5])

    def test_zero_duration_arrival_instruction_does_not_add_time(self):
        coordinates = [[0, 0], [0.01, 0]]
        steps = [
            {"duration": 60, "way_points": [0, 1]},
            {"duration": 0, "way_points": [1, 1]},
        ]
        self.assertEqual(cumulative_driving_times(coordinates, steps, 60), [0, 60])

    def test_missing_or_incomplete_instruction_ranges_are_rejected(self):
        coordinates = [[0, 0], [0.01, 0], [0.02, 0]]
        for steps in (
            [],
            [{"duration": 60, "way_points": [1, 2]}],
            [{"duration": 60, "way_points": [0, 1]}],
            [{"duration": 60, "way_points": [0, 3]}],
            [{"duration": -60, "way_points": [0, 2]}],
        ):
            with self.subTest(steps=steps):
                with self.assertRaises(ValueError):
                    cumulative_driving_times(coordinates, steps, 60)


if __name__ == "__main__":
    unittest.main()
