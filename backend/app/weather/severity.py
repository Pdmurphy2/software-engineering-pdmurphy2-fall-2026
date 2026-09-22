"""Severity scoring for a single forecast slot (docs/design.md §5).

A slot's severity is the max of every rule that matches -- not the first
match, all of them. Hardcoded here, not admin-editable (FR-49 is cut --
no admin panel this week); design.md's `severity_rules` DB table and
admin UI are specified but not built.

Thresholds are kept in design.md's original imperial numbers (mph, degF,
inches, miles), converted once at import time -- our forecast data is
metric (Open-Meteo's default units), but writing e.g. `_mph_to_kmh(35)`
instead of `56.33` keeps the number checkable against the spec table at
a glance.

Not implemented: the lightning-potential rule. Design.md says "tune in
spike" for its threshold, but a real spike found lightning_potential
null in every slot tested (192/192) -- no real data to tune against yet.
Revisit if that ever changes.
"""


def _mph_to_kmh(mph: float) -> float:
    return mph * 1.60934


def _mi_to_m(mi: float) -> float:
    return mi * 1609.34


def _in_to_mm(inches: float) -> float:
    return inches * 25.4


def _f_to_c(f: float) -> float:
    return (f - 32) * 5 / 9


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

# Each entry is (threshold, severity) -- every rule that matches counts, not just the closest/highest.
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
            Unknown before ever calling this (FR-56); this function
            doesn't make that call itself. The other keys --
            wind_gust_kmh, precip_rate_mm_h, visibility_m, temperature_c
            -- are optional; a missing one just means that rule doesn't
            contribute, not that the whole slot is unknown.
        mode: "driving" or "hiking" -- selects which threshold table applies.

    Returns:
        Severity from 0 (clear) to 4 (dangerous). An unrecognized
        weather_code is treated as non-hazardous (0), not an error.
    """
    severities = [_weather_code_severity(slot["weather_code"], mode)]

    if slot.get("wind_gust_kmh") is not None:
        severities.append(_max_matching(_WIND_GUST_KMH[mode], slot["wind_gust_kmh"], _at_least))
    if slot.get("precip_rate_mm_h") is not None:
        severities.append(_max_matching(_PRECIP_RATE_MM_H, slot["precip_rate_mm_h"], _at_least))
    if slot.get("visibility_m") is not None:
        rules = _VISIBILITY_M.get(mode, [])
        severities.append(_max_matching(rules, slot["visibility_m"], _below))
    if slot.get("temperature_c") is not None:
        severities.append(_temperature_severity(slot["temperature_c"], mode))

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
    """Return the highest severity among every (threshold, severity) rule the value matches."""
    hits = [severity for threshold, severity in rules if matches(value, threshold)]
    return max(hits, default=0)


def _temperature_severity(temp_c: float, mode: str) -> int:
    """Return the highest severity among every two-sided temperature band the value falls outside."""
    bands = _TEMPERATURE_BANDS_C.get(mode, [])
    hits = [severity for low, high, severity in bands if temp_c <= low or temp_c >= high]
    return max(hits, default=0)
