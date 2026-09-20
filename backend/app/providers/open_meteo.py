"""Open-Meteo adapter: a batch of cells in, one Forecast per cell out.

No API key needed (free, non-commercial use — data-sources.md). Batches
every cell into a single request rather than one call per cell, per the
free-tier limits and NFR-3.
"""

from datetime import UTC, datetime

import httpx

from app.providers.retry import ProviderError, request_with_retry

OPEN_METEO_BASE_URL = "https://api.open-meteo.com"

# design.md §4.4 — confirmed against a real request (see NOTES.md):
# weather_code/temperature_2m/precipitation/wind_gusts_10m vary at 15-min
# resolution; visibility does too; lightning_potential came back null in
# every slot tested, so callers should treat it as "no signal", not "error"
_VARIABLES = (
    "weather_code,temperature_2m,precipitation,wind_speed_10m,"
    "wind_gusts_10m,visibility,lightning_potential"
)
_FORECAST_DAYS = 7


class Forecast:
    def __init__(
        self,
        lat: float,
        lon: float,
        elevation_m: float,
        times: list[datetime],
        series: dict[str, list[float | None]],
    ) -> None:
        # lat/lon are the cell we asked for, NOT necessarily what
        # Open-Meteo echoes back in the response — two distinct nearby
        # cells can come back reporting identical coordinates (confirmed
        # for real; see NOTES.md), so the response's own lat/lon isn't a
        # reliable way to identify which cell this is
        self.lat = lat
        self.lon = lon
        self.elevation_m = elevation_m
        self.times = times  # UTC, aligned with each list in `series`
        self.series = series  # variable name -> values, e.g. series["temperature_2m"]


def get_forecasts(cells: list[tuple[float, float]]) -> list[Forecast]:
    """cells are (lat, lon) — Open-Meteo's own order, the opposite of
    ORS's (lon, lat). One batched request covers every cell."""
    if not cells:
        return []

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
    # a single-location request returns one object; a batched request
    # returns a list — normalize to always be a list
    locations = data if isinstance(data, list) else [data]

    # match response entries to requested cells BY POSITION. Not by the
    # response's own lat/lon (see Forecast's docstring above) — order is
    # the only reliable link between what we asked for and what came back
    return [_parse_forecast(cell, location) for cell, location in zip(cells, locations)]


def _parse_forecast(cell: tuple[float, float], location: dict) -> Forecast:
    lat, lon = cell
    minutely = location["minutely_15"]
    times = [datetime.fromisoformat(t).replace(tzinfo=UTC) for t in minutely["time"]]
    series = {variable: values for variable, values in minutely.items() if variable != "time"}

    return Forecast(lat=lat, lon=lon, elevation_m=location["elevation"], times=times, series=series)
