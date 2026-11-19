"""Fetch checkpoint forecasts and select three readings around each arrival"""

from datetime import datetime, timedelta, timezone
import math

import httpx


# Open-Meteo returns WMO numbers, so give the browser a readable condition too
_CONDITIONS = {
    0: "Clear sky", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Heavy drizzle",
    56: "Light freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Moderate rain", 65: "Heavy rain",
    66: "Light freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Moderate snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Light rain showers", 81: "Moderate rain showers", 82: "Heavy rain showers",
    85: "Light snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 97: "Heavy thunderstorm",
    99: "Thunderstorm with heavy hail",
}


def attach_weather(checkpoints: list[dict]) -> None:
    """Add a weather window to each checkpoint using one batch request

    Args:
        checkpoints: Checkpoints with lat/lon in degrees and a timezone-aware eta
            Each dictionary is updated in place with a 'weather' field

    Returns:
        None, because the supplied checkpoint dictionaries are updated directly
        Empty input makes no request
        Provider failures leave weather unavailable and preserve the trip
    """
    if not checkpoints:
        return

    # Update the supplied dictionaries directly; a weather failure leaves these unknown values
    for checkpoint in checkpoints:
        checkpoint["weather"] = weather_window(checkpoint["eta"], None, None)

    # Open-Meteo accepts separate comma-separated latitude and longitude lists
    params = {
        "latitude": ",".join(str(point["lat"]) for point in checkpoints),
        "longitude": ",".join(str(point["lon"]) for point in checkpoints),
        "minutely_15": "weather_code,temperature_2m,precipitation,wind_gusts_10m,visibility",
        "timezone": "UTC",
        "forecast_days": 8,  # Today and the next seven forecast days
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
    }
    try:
        response = httpx.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=15.0)
        if not response.is_success:
            return
        locations = response.json()
    except (httpx.RequestError, ValueError):
        return

    # One location returns an object; multiple locations return a list
    # Wrap the single object so the following loop can handle either response shape
    if not isinstance(locations, list):
        locations = [locations]
    if len(locations) != len(checkpoints):
        return  # Do not guess which checkpoint an incomplete batch belongs to

    # Match by request order because different locations can echo the same grid coordinates
    fetched_at = datetime.now(timezone.utc)
    for checkpoint, forecast in zip(checkpoints, locations):
        checkpoint["weather"] = weather_window(checkpoint["eta"], forecast, fetched_at)


def weather_window(eta: datetime, forecast: dict | None, fetched_at: datetime | None) -> dict:
    """Read forecasts at rounded arrival and fifteen minutes before and after it

    Args:
        eta: Timezone-aware checkpoint arrival, normally already in UTC
        forecast: One Open-Meteo response location, or None when unavailable
            Its minutely_15 arrays share a time array with UTC timestamps
        fetched_at: UTC retrieval timestamp, or None when no forecast was retrieved

    Returns:
        A window_center timestamp, forecast_fetched_at timestamp, three slots,
        and status of available, partial, or unavailable
        Slots contain time, weather_code, description, temperature_c,
        precipitation_mm for the preceding fifteen minutes, wind_gust_kmh, and visibility_m
        Missing, invalid, or unsupported values are None, never invented zeros

    Raises:
        ValueError: If eta does not include timezone information
    """
    window_center = round_to_quarter_hour(eta)
    series = {}
    if isinstance(forecast, dict) and isinstance(forecast.get("minutely_15"), dict):
        series = forecast["minutely_15"]

    # Translate provider timestamps to UTC and remember their matching array indices
    index_by_time = {}
    times = series.get("time", [])
    if isinstance(times, list):
        for index, text in enumerate(times):
            try:
                timestamp = datetime.fromisoformat(text)
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                index_by_time[timestamp.astimezone(timezone.utc)] = index
            except (ValueError, TypeError):
                continue

    slots = []
    known_measurement_count = 0
    expected_measurement_count = 0
    for forecast_offset_minutes in (-15, 0, 15):
        slot_time = window_center + timedelta(minutes=forecast_offset_minutes)
        forecast_index = index_by_time.get(slot_time)
        weather_code = number_at(series, "weather_code", forecast_index)
        if weather_code not in _CONDITIONS:
            weather_code = None
        temperature_c = number_at(series, "temperature_2m", forecast_index)
        precipitation_mm = number_at(series, "precipitation", forecast_index)
        wind_gust_kmh = number_at(series, "wind_gusts_10m", forecast_index)
        visibility_m = number_at(series, "visibility", forecast_index)

        if precipitation_mm is not None and precipitation_mm < 0:
            precipitation_mm = None
        if wind_gust_kmh is not None and wind_gust_kmh < 0:
            wind_gust_kmh = None
        if visibility_m is not None and visibility_m < 0:
            visibility_m = None

        # Count known values using None checks, because zero is a real measurement
        slot_measurements = (weather_code, temperature_c, precipitation_mm, wind_gust_kmh, visibility_m)
        expected_measurement_count += len(slot_measurements)
        for measurement in slot_measurements:
            if measurement is not None:
                known_measurement_count += 1
        slots.append({
            "time": slot_time,
            "weather_code": weather_code,
            "description": _CONDITIONS.get(weather_code),
            "temperature_c": temperature_c,
            "precipitation_mm": precipitation_mm,
            "wind_gust_kmh": wind_gust_kmh,
            "visibility_m": visibility_m,
        })

    # Availability counts measurements, separately from their weather severity
    # Five measurements across three readings currently gives fifteen expected values
    availability_status = "unavailable"
    if known_measurement_count == expected_measurement_count:
        availability_status = "available"
    elif known_measurement_count > 0:
        availability_status = "partial"

    return {
        "status": availability_status,
        "window_center": window_center,
        "forecast_fetched_at": fetched_at,
        "slots": slots,
    }


def number_at(series: dict, variable: str, index: int | None) -> float | None:
    """Read one finite numeric measurement, keeping missing or invalid values unknown"""
    values = series.get(variable, [])
    if index is None or not isinstance(values, list) or index >= len(values):
        return None
    value = values[index]
    # Python treats booleans as a kind of integer, but they are not weather measurements
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return value


def round_to_quarter_hour(timestamp: datetime) -> datetime:
    """Round an aware timestamp to a UTC quarter hour, with halfway cases forward"""
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Forecast arrival must include a timezone")
    timestamp = timestamp.astimezone(timezone.utc)
    # For 10:17:20, this remainder is two minutes and twenty seconds beyond 10:15
    elapsed_since_quarter = timedelta(minutes=timestamp.minute % 15, seconds=timestamp.second,
                                     microseconds=timestamp.microsecond)
    quarter_start = timestamp - elapsed_since_quarter
    if elapsed_since_quarter >= timedelta(minutes=7, seconds=30):
        return quarter_start + timedelta(minutes=15)
    return quarter_start
