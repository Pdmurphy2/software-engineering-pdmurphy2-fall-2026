"""Fetch 15-minute weather series for a batch of latitude/longitude cells."""

from datetime import UTC, datetime

import httpx

from app.providers.retry import ProviderError, request_with_retry

OPEN_METEO_BASE_URL = "https://api.open-meteo.com"

# Request the variables used by scoring plus wind speed and lightning potential.
# Recorded provider details: CODE_NOTES.md#forecast-series-and-severity-inputs.
_VARIABLES = (
    "weather_code,temperature_2m,precipitation,wind_speed_10m,"
    "wind_gusts_10m,visibility,lightning_potential"
)
# Midnight-based coverage can still miss the tail of a trip departing seven days out.
# Accepted coverage limits: CODE_NOTES.md#forecast-coverage-window.
_FORECAST_DAYS = 8


class Forecast:
    """One cell's 15-minute weather series and when it was retrieved.

    Attributes:
        lat: The requested cell's latitude in degrees -- not necessarily
            what Open-Meteo echoes back in its response (see get_forecasts).
        lon: The requested cell's longitude in degrees, same caveat.
        elevation_m: Provider-reported elevation for this cell, in meters.
        times: UTC timestamps for each 15-minute slot, aligned with every
            list in series.
        series: Variable name to values, e.g. series["temperature_2m"]. A
            None value means that slot is missing, not zero.
        fetched_at: When this data was actually retrieved from the
            provider (FR-28) -- "now" for a fresh fetch, or the original
            timestamp recorded in the cache row on a cache hit, not the time
            of that lookup. See CODE_NOTES.md#forecast-caching.
    """

    def __init__(
        self,
        lat: float,
        lon: float,
        elevation_m: float,
        times: list[datetime],
        series: dict[str, list[float | None]],
        fetched_at: datetime,
    ) -> None:
        self.lat = lat
        self.lon = lon
        self.elevation_m = elevation_m
        self.times = times
        self.series = series
        self.fetched_at = fetched_at


def get_forecasts(cells: list[tuple[float, float]]) -> list[Forecast]:
    """Fetch 15-minute forecasts for a batch of cells in one request.

    JSON decoding and payload parsing failures propagate without wrapping.

    Args:
        cells: (Latitude, longitude) pairs -- Open-Meteo's own order, the
            opposite of ORS's (longitude, latitude).

    Returns:
        One Forecast per input cell, in the same order. Empty if cells is empty.

    Raises:
        ProviderError: Retries were exhausted or Open-Meteo returned an error status.
    """
    if not cells:
        return []

    # Batch all cells and ask for UTC timestamps with the configured coverage.
    latitude_values = []
    longitude_values = []
    for lat, lon in cells:
        latitude_values.append(str(lat))
        longitude_values.append(str(lon))

    params = {
        "latitude": ",".join(latitude_values),
        "longitude": ",".join(longitude_values),
        "minutely_15": _VARIABLES,
        "timezone": "UTC",
        "forecast_days": _FORECAST_DAYS,
    }

    # The retry helper calls this function again for each attempt; parsing happens afterward.
    def send_request() -> httpx.Response:
        """Send one batch request using the prepared parameters."""
        return httpx.get(f"{OPEN_METEO_BASE_URL}/v1/forecast", params=params, timeout=15.0)

    response = request_with_retry(send_request)
    if response.status_code >= 400:
        raise ProviderError(f"Open-Meteo returned {response.status_code}")

    response_data = response.json()
    # A single-location request returns one object; a batched request
    # returns a list -- normalize to always be a list.
    if isinstance(response_data, list):
        locations = response_data
    else:
        locations = [response_data]

    # Match by position: distinct requested cells can have identical returned coordinates.
    forecasts = []
    for cell, location in zip(cells, locations):
        forecast = _parse_forecast(cell, location)
        forecasts.append(forecast)
    return forecasts


def _parse_forecast(cell: tuple[float, float], location: dict) -> Forecast:
    """Build a Forecast for one requested cell from its response entry.

    Args:
        cell: Requested (latitude, longitude) in degrees, used to identify this forecast.
        location: Provider entry with elevation in meters and minutely_15 timestamps/arrays.

    Returns:
        Forecast using the requested coordinates and provider variable names. Timestamps
        are labeled UTC, matching the request; retrieval time is assigned during parsing.

    Raises:
        KeyError: A required elevation, minutely_15, or time field is absent.
        ValueError: A timestamp string cannot be parsed.
    """
    lat, lon = cell
    minutely_data = location["minutely_15"]

    # The request asks for UTC; attach that timezone to each parsed provider timestamp.
    times = []
    for timestamp_text in minutely_data["time"]:
        slot_time = datetime.fromisoformat(timestamp_text)
        times.append(slot_time.replace(tzinfo=UTC))

    # Keep provider variable names and arrays, separating them from the timestamp list.
    series = {}
    for variable, values in minutely_data.items():
        if variable != "time":
            series[variable] = values

    return Forecast(
        lat=lat,
        lon=lon,
        elevation_m=location["elevation"],
        times=times,
        series=series,
        fetched_at=datetime.now(UTC),
    )
