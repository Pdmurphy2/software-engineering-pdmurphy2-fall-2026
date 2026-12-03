"""Check project weather rules, worst-reading selection, and unknown data"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest

from backend.severity import rate_checkpoints, score_slot


class SeverityTests(unittest.TestCase):
    def setUp(self):
        self.slot = {
            "time": datetime(2026, 11, 15, 12, tzinfo=timezone.utc),
            "weather_code": 0, "description": "Clear sky", "temperature_c": 20,
            "precipitation_mm": 0, "wind_gust_kmh": 0, "visibility_m": 10000,
        }

    def checkpoint(self, seq, slots, status="available"):
        return {"seq": seq, "weather": {"status": status, "slots": slots}}

    def test_clear_and_thunderstorm_codes_score_correctly_in_both_modes(self):
        for mode in ("driving", "hiking"):
            for code, expected in ((0, 0), (3, 0), (95, 4), (96, 4), (97, 4), (99, 4)):
                with self.subTest(mode=mode, code=code):
                    self.slot["weather_code"] = code
                    self.assertEqual(score_slot(self.slot, mode), expected)

    def test_missing_or_unsupported_condition_codes_are_unknown(self):
        for code in (None, 999):
            self.slot["weather_code"] = code
            self.assertIsNone(score_slot(self.slot, "driving"))

    def test_fog_scores_higher_for_driving(self):
        for code in (45, 48):
            self.slot["weather_code"] = code
            self.assertEqual(score_slot(self.slot, "hiking"), 1)
            self.assertEqual(score_slot(self.slot, "driving"), 2)

    def test_winter_precipitation_ratings_apply_to_both_modes(self):
        for code, expected in ((56, 4), (57, 4), (66, 4), (67, 4), (73, 3), (75, 4), (86, 4)):
            with self.subTest(code=code):
                self.slot["weather_code"] = code
                self.assertEqual(score_slot(self.slot, "hiking"), expected)
                self.assertEqual(score_slot(self.slot, "driving"), expected)

    def test_wind_thresholds_include_the_exact_boundary_for_each_mode(self):
        for mode, thresholds in (("driving", (35, 50, 65)), ("hiking", (25, 40, 55))):
            for mph, expected in zip(thresholds, (2, 3, 4)):
                with self.subTest(mode=mode, mph=mph):
                    self.slot["wind_gust_kmh"] = mph * 1.609344
                    self.assertEqual(score_slot(self.slot, mode), expected)
            self.slot["wind_gust_kmh"] = (thresholds[0] - 0.01) * 1.609344
            self.assertEqual(score_slot(self.slot, mode), 0)

    def test_the_same_wind_gust_can_score_higher_for_hiking(self):
        self.slot["wind_gust_kmh"] = 70
        self.assertEqual(score_slot(self.slot, "driving"), 2)
        self.assertEqual(score_slot(self.slot, "hiking"), 3)

    def test_precipitation_uses_hourly_equivalent_rate_from_the_quarter_hour_sum(self):
        self.slot["precipitation_mm"] = 0.3 * 25.4 / 4
        self.assertEqual(score_slot(self.slot, "driving"), 3)
        self.slot["precipitation_mm"] -= 0.001
        self.assertEqual(score_slot(self.slot, "driving"), 0)

    def test_visibility_escalates_only_below_the_threshold_and_zero_is_valid(self):
        for mode, miles, expected in (
            ("driving", 1, 0), ("driving", 0.999, 2),
            ("driving", 0.25, 2), ("driving", 0.249, 3),
            ("hiking", 0.1, 0), ("hiking", 0.099, 3), ("hiking", 0, 3),
        ):
            with self.subTest(mode=mode, miles=miles):
                self.slot["visibility_m"] = miles * 1609.344
                self.assertEqual(score_slot(self.slot, mode), expected)

    def test_temperature_rules_include_their_boundaries(self):
        for mode, fahrenheit, expected in (
            ("driving", 0, 2), ("driving", 105, 2), ("driving", 60, 0),
            ("hiking", 20, 2), ("hiking", 90, 2),
            ("hiking", 0, 3), ("hiking", 100, 3),
        ):
            with self.subTest(mode=mode, fahrenheit=fahrenheit):
                self.slot["temperature_c"] = (fahrenheit - 32) * 5 / 9
                self.assertEqual(score_slot(self.slot, mode), expected)

    def test_highest_matching_rule_wins_instead_of_adding_scores(self):
        self.slot.update(weather_code=61, wind_gust_kmh=90, temperature_c=-30)
        self.assertEqual(score_slot(self.slot, "driving"), 3)

    def test_worst_slot_is_selected_with_its_original_measurements(self):
        slots = [deepcopy(self.slot) for _ in range(3)]
        slots[1].update(weather_code=97, description="Heavy thunderstorm", temperature_c=12)
        checkpoint = self.checkpoint(0, slots)
        summary = rate_checkpoints([checkpoint], "hiking")
        weather = checkpoint["weather"]
        self.assertEqual(weather["severity"], 4)
        self.assertEqual(weather["severity_label"], "Dangerous")
        self.assertIs(weather["worst_slot"], slots[1])
        self.assertEqual(weather["worst_slot"]["temperature_c"], 12)
        self.assertEqual(summary["worst_checkpoint_seq"], 0)

    def test_equal_severity_uses_precipitation_then_gust_to_select_the_worst_slot(self):
        slots = []
        for minutes, rain, gust in ((0, 0.1, 30), (15, 0.2, 10), (30, 0.2, 20)):
            slot = deepcopy(self.slot)
            slot.update(time=self.slot["time"] + timedelta(minutes=minutes),
                        weather_code=61, precipitation_mm=rain, wind_gust_kmh=gust)
            slots.append(slot)
        checkpoint = self.checkpoint(0, slots)
        rate_checkpoints([checkpoint], "driving")
        self.assertIs(checkpoint["weather"]["worst_slot"], slots[2])

    def test_unknown_and_partial_data_remain_visible_alongside_a_known_rating(self):
        for code in (0, 97):
            with self.subTest(code=code):
                known = deepcopy(self.slot)
                known["weather_code"] = code
                unknown = deepcopy(self.slot)
                unknown["weather_code"] = None
                checkpoint = self.checkpoint(0, [known, unknown, deepcopy(known)], status="partial")
                summary = rate_checkpoints([checkpoint], "hiking")
                self.assertTrue(checkpoint["weather"]["partial_data"])
                self.assertEqual(summary["partial_checkpoints"], 1)
                self.assertEqual(summary["unknown_checkpoints"], 0)

    def test_all_unknown_checkpoints_do_not_become_clear(self):
        self.slot["weather_code"] = None
        checkpoint = self.checkpoint(0, [deepcopy(self.slot) for _ in range(3)], status="unavailable")
        summary = rate_checkpoints([checkpoint], "driving")
        self.assertIsNone(summary["severity"])
        self.assertEqual(summary["severity_label"], "Unknown")
        self.assertIsNone(summary["worst_checkpoint_seq"])
        self.assertIsNone(checkpoint["weather"]["worst_slot"])
        self.assertEqual(summary["unknown_checkpoints"], 1)

    def test_trip_summary_keeps_the_first_highest_rated_checkpoint_and_counts_unknowns(self):
        storm = deepcopy(self.slot)
        storm["weather_code"] = 95
        unknown = deepcopy(self.slot)
        unknown["weather_code"] = None
        checkpoints = [
            self.checkpoint(0, [deepcopy(self.slot) for _ in range(3)]),
            self.checkpoint(1, [deepcopy(storm) for _ in range(3)]),
            self.checkpoint(2, [deepcopy(storm) for _ in range(3)]),
            self.checkpoint(3, [deepcopy(unknown) for _ in range(3)], status="unavailable"),
        ]
        summary = rate_checkpoints(checkpoints, "hiking")
        self.assertEqual(summary["severity"], 4)
        self.assertEqual(summary["worst_checkpoint_seq"], 1)
        self.assertEqual(summary["unknown_checkpoints"], 1)
        self.assertEqual(summary["worst_slot_at"], storm["time"])


if __name__ == "__main__":
    unittest.main()
