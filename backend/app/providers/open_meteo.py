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
    params = {
        "latitude": ",".join(str(lat) for lat, lon in cells),
        "longitude": ",".join(str(lon) for lat, lon in cells),
        "minutely_15": _VARIABLES,
        "timezone": "UTC",
        "forecast_days": _FORECAST_DAYS,
    }

    response = request_with_retry(
        lambda: httpx.get(f"{OPEN_METEO_BASE_URL}/v1/forecast", params=params, timeout=15.0)
    )
    if response.status_code >= 400:
        raise ProviderError(f"Open-Meteo returned {response.status_code}")

    data = response.json()
    # A single-location request returns one object; a batched request
    # returns a list -- normalize to always be a list.
    locations = data if isinstance(data, list) else [data]

    # Match by position: distinct requested cells can have identical returned coordinates.
    return [_parse_forecast(cell, location) for cell, location in zip(cells, locations)]


def _parse_forecast(cell: tuple[float, float], location: dict) -> Forecast:
    """Build a Forecast for one requested cell from its response entry."""
    lat, lon = cell
    minutely = location["minutely_15"]
    times = [datetime.fromisoformat(timestamp_text).replace(tzinfo=UTC) for timestamp_text in minutely["time"]]
    series = {variable: values for variable, values in minutely.items() if variable != "time"}

    return Forecast(
        lat=lat,
        lon=lon,
        elevation_m=location["elevation"],
        times=times,
        series=series,
        fetched_at=datetime.now(UTC),
    )
