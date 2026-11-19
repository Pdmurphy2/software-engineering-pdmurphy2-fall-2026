"""Apply the project's default weather rules and select worst known conditions"""


# Keys are provider weather codes; values are our severity ratings
# Ratings: 0 Clear, 1 Light, 2 Moderate, 3 Severe, 4 Dangerous
# Defaults come from reference/docs/design.md section 5, with thunderstorm code 97 included
_WEATHER_CODE_SEVERITY = {
    0: 0, 1: 0, 2: 0, 3: 0,      # Clear through overcast -> Clear
    45: 1, 48: 1,                  # Fog -> Light before the driving adjustment
    51: 1, 53: 1, 61: 1, 80: 1,  # Drizzle and light rain/showers -> Light
    55: 2, 63: 2, 81: 2,          # Dense drizzle and moderate rain/showers -> Moderate
    71: 2, 77: 2, 85: 2,          # Light snow, snow grains, snow showers -> Moderate
    65: 3, 82: 3,                  # Heavy rain and violent showers -> Severe
    73: 3, 75: 3, 86: 3,          # Moderate/heavy snow -> Severe
    56: 3, 57: 3, 66: 3, 67: 3,  # Freezing drizzle/rain -> Severe before the driving adjustment
    95: 4, 96: 4, 97: 4, 99: 4,  # Thunderstorms, including hail -> Dangerous
}
# Clear is the rating for no matched hazard rule, even when the sky is cloudy
_SEVERITY_LABELS = {0: "Clear", 1: "Light", 2: "Moderate", 3: "Severe", 4: "Dangerous"}

# Physical conversions used to compare US thresholds with metric forecast values
_KM_PER_MILE = 1.609344
_METERS_PER_MILE = 1609.344
_MM_PER_INCH = 25.4

# Wind pairs are (minimum gust in mph, severity), including the exact threshold
_WIND_RULES_MPH = {
    "driving": [
        (35, 2),  # Gusts at least 35 mph -> Moderate
        (50, 3),  # Gusts at least 50 mph -> Severe
        (65, 4),  # Gusts at least 65 mph -> Dangerous
    ],
    "hiking": [
        (25, 2),  # Gusts at least 25 mph -> Moderate
        (40, 3),  # Gusts at least 40 mph -> Severe
        (55, 4),  # Gusts at least 55 mph -> Dangerous
    ],
}
# Visibility pairs are (cutoff in miles, severity), applying only below the cutoff
_VISIBILITY_RULES_MILES = {
    "driving": [(1, 2), (0.25, 3)],  # Below 1 mile -> Moderate; below 1/4 mile -> Severe
    "hiking": [(0.1, 3)],            # Below 1/10 mile -> Severe
}
# Temperature triples are (cold cutoff in F, hot cutoff in F, severity)
# A reading at or beyond either cutoff can raise the rating
_TEMPERATURE_RULES_F = {
    "driving": [(0, 105, 2)],                    # At most 0 F or at least 105 F -> Moderate
    "hiking": [(20, 90, 2), (0, 100, 3)],       # Moderate at 20/90 F; Severe at 0/100 F
}


def severity_label(level: int | None) -> str:
    """Name severity 0 through 4, using Unknown when no rating is available"""
    return _SEVERITY_LABELS.get(level, "Unknown")


def score_slot(slot: dict, mode: str) -> int | None:
    """Keep the highest project rule matched by one checked forecast reading

    Args:
        slot: Weather reading with a supported weather_code, temperature_c,
            wind_gust_kmh, precipitation_mm for the preceding fifteen minutes,
            and visibility_m, with None for missing measurements
            Numeric values have already been checked by weather_window
        mode: Validated driving or hiking mode, selecting its threshold rules

    Returns:
        Severity from 0 (Clear) to 4 (Dangerous), or None for a missing or
        unsupported condition code
        Missing additional measurements do not contribute a rule
        The caller flags incomplete data alongside any known rating
    """
    weather_code = slot.get("weather_code")
    slot_severity = _WEATHER_CODE_SEVERITY.get(weather_code)
    if slot_severity is None:
        return None

    # Fog and freezing precipitation receive higher driving ratings in the design
    if mode == "driving":
        if weather_code in (45, 48):  # Fog -> at least Moderate
            slot_severity = max(slot_severity, 2)
        if weather_code in (56, 57, 66, 67):  # Freezing drizzle/rain -> Dangerous
            slot_severity = max(slot_severity, 4)

    # Convert each US threshold to the metric unit held by the backend
    wind_gust_kmh = slot.get("wind_gust_kmh")
    if wind_gust_kmh is not None:
        for threshold_mph, rule_severity in _WIND_RULES_MPH[mode]:
            threshold_kmh = threshold_mph * _KM_PER_MILE
            if wind_gust_kmh >= threshold_kmh:
                slot_severity = max(slot_severity, rule_severity)

    # A fifteen-minute accumulation times four is an hourly-equivalent rate
    precipitation_mm = slot.get("precipitation_mm")
    if precipitation_mm is not None:
        precipitation_rate_mm_h = precipitation_mm * 4
        severe_precipitation_rate_mm_h = 0.3 * _MM_PER_INCH  # Project threshold: 0.3 inches/hour
        if precipitation_rate_mm_h >= severe_precipitation_rate_mm_h:
            slot_severity = max(slot_severity, 3)  # Severe

    visibility_m = slot.get("visibility_m")
    if visibility_m is not None:
        for threshold_miles, rule_severity in _VISIBILITY_RULES_MILES[mode]:
            threshold_m = threshold_miles * _METERS_PER_MILE
            if visibility_m < threshold_m:
                slot_severity = max(slot_severity, rule_severity)

    # Either side of a temperature band can raise the rating
    temperature_c = slot.get("temperature_c")
    if temperature_c is not None:
        for low_f, high_f, rule_severity in _TEMPERATURE_RULES_F[mode]:
            cold_cutoff_c = (low_f - 32) * 5 / 9
            hot_cutoff_c = (high_f - 32) * 5 / 9
            if temperature_c <= cold_cutoff_c or temperature_c >= hot_cutoff_c:
                slot_severity = max(slot_severity, rule_severity)

    return slot_severity


def rate_checkpoints(checkpoints: list[dict], mode: str) -> dict:
    """Attach slot and checkpoint ratings and summarize the trip's worst known rating

    Args:
        checkpoints: Route-ordered checkpoints with seq and attached weather windows
            Slot dictionaries are updated with severity and severity_label
            Weather dictionaries gain severity, severity_label, worst_slot, and
            partial_data, which marks incomplete data alongside a known rating
        mode: Validated driving or hiking mode

    Returns:
        Severity and label for the worst known checkpoint, its zero-based sequence
        and forecast timestamp, plus counts of unknown and partially known checkpoints
        Missing ratings stay None and have no worst checkpoint or forecast time
        Equal slot ratings prefer greater precipitation, then gusts, then earlier slot
        Equal checkpoint ratings keep the first checkpoint in route order
    """
    weather_summary = {
        "severity": None,
        "severity_label": "Unknown",
        "worst_checkpoint_seq": None,
        "worst_slot_at": None,
        "unknown_checkpoints": 0,
        "partial_checkpoints": 0,
    }

    for checkpoint in checkpoints:
        checkpoint_weather = checkpoint["weather"]
        worst_slot = None
        worst_slot_rank = None
        known_slot_count = 0
        for slot in checkpoint_weather["slots"]:
            slot_severity = score_slot(slot, mode)
            slot["severity"] = slot_severity
            slot["severity_label"] = severity_label(slot_severity)
            if slot_severity is None:
                continue
            known_slot_count += 1

            # Zero is only a tie-break fallback here; the original missing values stay None
            precipitation_for_tie = slot["precipitation_mm"]
            if precipitation_for_tie is None:
                precipitation_for_tie = 0
            gust_for_tie = slot["wind_gust_kmh"]
            if gust_for_tie is None:
                gust_for_tie = 0

            # Python compares tuple values left to right: rating, rain, then gust
            # A complete tie leaves the earlier reading selected
            slot_rank = (slot_severity, precipitation_for_tie, gust_for_tie)
            if worst_slot_rank is None or slot_rank > worst_slot_rank:
                worst_slot = slot
                worst_slot_rank = slot_rank

        checkpoint_severity = None
        if worst_slot is not None:
            checkpoint_severity = worst_slot["severity"]
        checkpoint_weather["severity"] = checkpoint_severity
        checkpoint_weather["severity_label"] = severity_label(checkpoint_severity)
        checkpoint_weather["worst_slot"] = worst_slot

        # Status describes measurement availability; severity describes known weather impact
        has_missing_values = checkpoint_weather["status"] != "available"
        has_unknown_slots = known_slot_count < len(checkpoint_weather["slots"])
        checkpoint_weather["partial_data"] = checkpoint_severity is not None and (
            has_missing_values or has_unknown_slots
        )

        # Unknown and incomplete checkpoints remain visible beside the best available rating
        if checkpoint_severity is None:
            weather_summary["unknown_checkpoints"] += 1
        else:
            if checkpoint_weather["partial_data"]:
                weather_summary["partial_checkpoints"] += 1
            if weather_summary["severity"] is None or checkpoint_severity > weather_summary["severity"]:
                weather_summary["severity"] = checkpoint_severity
                weather_summary["severity_label"] = severity_label(checkpoint_severity)
                weather_summary["worst_checkpoint_seq"] = checkpoint["seq"]
                weather_summary["worst_slot_at"] = worst_slot["time"]

    return weather_summary
