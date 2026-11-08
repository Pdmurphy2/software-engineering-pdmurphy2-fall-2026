"""Score a forecast slot using the highest matching weather threshold.

Thresholds use the specification's imperial values, converted once to metric.
Rule background: CODE_NOTES.md#forecast-series-and-severity-inputs.
"""


def _mph_to_kmh(mph: float) -> float:
    """Convert miles per hour to kilometers per hour."""
    return mph * 1.60934


def _mi_to_m(mi: float) -> float:
    """Convert miles to meters."""
    return mi * 1609.34


def _in_to_mm(inches: float) -> float:
    """Convert inches to millimeters."""
    return inches * 25.4


def _f_to_c(fahrenheit: float) -> float:
    """Convert degrees Fahrenheit to degrees Celsius."""
    return (fahrenheit - 32) * 5 / 9


# WMO weather_code -> severity, same for both modes except the driving overrides below (design §5.2).
_WEATHER_CODE_SEVERITY: dict[int, int] = {
    0: 0, 1: 0, 2: 0, 3: 0,  # Clear to overcast.
    45: 1, 48: 1,  # Fog.
    51: 1, 53: 1, 61: 1, 80: 1,  # Drizzle, light rain, light showers.
    71: 2, 77: 2, 85: 2,  # Light snow.
    55: 2, 63: 2, 81: 2,  # Moderate rain/showers.
    65: 3, 82: 3,  # Heavy rain, violent showers.
    73: 3, 75: 3, 86: 3,  # Moderate to heavy snow.
    56: 3, 57: 3, 66: 3, 67: 3,  # Freezing drizzle/rain.
    95: 4, 96: 4, 99: 4,  # Thunderstorm, with or without hail.
}
_WEATHER_CODE_DRIVING_OVERRIDES: dict[int, int] = {45: 2, 48: 2, 56: 4, 57: 4, 66: 4, 67: 4}

# Each entry is (threshold, severity); check all rules and keep the highest matching severity.
_WIND_GUST_KMH: dict[str, list[tuple[float, int]]] = {
    "driving": [(_mph_to_kmh(35), 2), (_mph_to_kmh(50), 3), (_mph_to_kmh(65), 4)],
    "hiking": [(_mph_to_kmh(25), 2), (_mph_to_kmh(40), 3), (_mph_to_kmh(55), 4)],
}
_VISIBILITY_M: dict[str, list[tuple[float, int]]] = {
    "driving": [(_mi_to_m(1), 2), (_mi_to_m(0.25), 3)],
    "hiking": [(_mi_to_m(0.1), 3)],
}
_PRECIP_RATE_MM_H: list[tuple[float, int]] = [(_in_to_mm(0.3), 3)]  # Same threshold for both modes.

# Temperature is two-sided (too cold OR too hot): (low_c, high_c, severity).
_TEMPERATURE_BANDS_C: dict[str, list[tuple[float, float, int]]] = {
    "driving": [(_f_to_c(0), _f_to_c(105), 2)],
    "hiking": [(_f_to_c(20), _f_to_c(90), 2), (_f_to_c(0), _f_to_c(100), 3)],
}


def score(slot: dict, mode: str) -> int:
    """Score one forecast slot's severity as the max of every matching rule.

    Args:
        slot: Weather values for one 15-minute slot. "weather_code" must
            be present and non-null -- callers (window.evaluate) are
            responsible for treating a slot with no weather_code as
            Unknown before calling this (FR-56). The other keys --
            wind_gust_kmh, precip_rate_mm_h, visibility_m, temperature_c
            -- are optional; a missing one just means that rule doesn't
            contribute, not that the whole slot is unknown.
        mode: "driving" or "hiking" -- selects which threshold table applies.

    Returns:
        Severity from 0 (clear) to 4 (dangerous). An unrecognized
        weather_code is treated as non-hazardous (0), not an error.
    """
    # Start with the weather code, then add rules for each available measurement.
    severities = [_weather_code_severity(slot["weather_code"], mode)]

    # Wind becomes hazardous at or above a mode-specific gust threshold.
    wind_gust_kmh = slot.get("wind_gust_kmh")
    if wind_gust_kmh is not None:
        wind_rules = _WIND_GUST_KMH[mode]
        wind_severity = _max_matching(wind_rules, wind_gust_kmh, _at_least)
        severities.append(wind_severity)

    # Precipitation is an hourly-equivalent rate; its threshold is shared by both modes.
    precip_rate_mm_h = slot.get("precip_rate_mm_h")
    if precip_rate_mm_h is not None:
        precipitation_severity = _max_matching(_PRECIP_RATE_MM_H, precip_rate_mm_h, _at_least)
        severities.append(precipitation_severity)

    # Visibility becomes hazardous below its cutoff; zero visibility is a valid measurement.
    visibility_m = slot.get("visibility_m")
    if visibility_m is not None:
        visibility_rules = _VISIBILITY_M.get(mode, [])
        visibility_severity = _max_matching(visibility_rules, visibility_m, _below)
        severities.append(visibility_severity)

    # Either extreme cold or extreme heat can trigger a temperature band.
    temperature_c = slot.get("temperature_c")
    if temperature_c is not None:
        temperature_severity = _temperature_severity(temperature_c, mode)
        severities.append(temperature_severity)

    # Keep the worst result across all available measurements (FR-22).
    return max(severities)


def _weather_code_severity(code: int, mode: str) -> int:
    """Look up a WMO weather code's severity, applying driving's overrides."""
    if mode == "driving" and code in _WEATHER_CODE_DRIVING_OVERRIDES:
        return _WEATHER_CODE_DRIVING_OVERRIDES[code]
    return _WEATHER_CODE_SEVERITY.get(code, 0)  # An unrecognized code is treated as non-hazardous.


def _at_least(value: float, threshold: float) -> bool:
    return value >= threshold


def _below(value: float, threshold: float) -> bool:
    return value < threshold


def _max_matching(rules: list[tuple[float, int]], value: float, matches) -> int:
    """Return the highest severity from rules accepted by the comparison callback.

    Args:
        rules: (Threshold, severity) pairs in the measurement's units.
        value: Measurement to compare with each threshold.
        matches: Comparison function for (value, threshold): _at_least uses >=
            for wind/precipitation, while _below uses < for visibility.

    Returns:
        Highest matching severity, or zero when no rule matches.
    """
    # Collect every matching rule, since several thresholds can apply to one measurement.
    matching_severities = []
    for threshold, rule_severity in rules:
        if matches(value, threshold):
            matching_severities.append(rule_severity)
    return max(matching_severities, default=0)


def _temperature_severity(temperature_c: float, mode: str) -> int:
    """Return the highest band severity at or beyond a cold/hot boundary."""
    # A temperature can cross multiple bands; include all of them before choosing the worst.
    temperature_bands = _TEMPERATURE_BANDS_C.get(mode, [])
    matching_severities = []
    for lower_c, upper_c, rule_severity in temperature_bands:
        if temperature_c <= lower_c or temperature_c >= upper_c:
            matching_severities.append(rule_severity)
    return max(matching_severities, default=0)
