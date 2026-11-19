"""Share forecasts across nearby checkpoints using a database cache.

Writes are flushed within the supplied session; the caller commits or rolls back.
Cache details: CODE_NOTES.md#forecast-caching.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ForecastCache
from app.providers import open_meteo
from app.providers.retry import ProviderError

_CELL_SIZE = 0.02  # Grid spacing in degrees; nearby checkpoints share a forecast.
_CACHE_TTL = timedelta(minutes=60)  # HRRR updates hourly
_SOURCE = "open-meteo"


def get_forecasts(
    checkpoint_coords: list[tuple[float, float]], db: Session
) -> dict[tuple[float, float], open_meteo.Forecast | None]:
    """Read cached forecasts and fetch missing cells in one batch.

    Successful fetches are stored and flushed without committing the session.

    Args:
        checkpoint_coords: Checkpoint (latitude, longitude) pairs in degrees.
        db: Open session used to read and write the cache; the caller owns it.

    Returns:
        Each distinct input coordinate mapped to a forecast. Nearby coordinates
        may share one forecast. A handled ProviderError leaves uncached cells
        mapped to None while cached cells remain usable. Empty input returns {}.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: Reading, storing, or flushing the cache fails.
    """
    # Snap coordinates to cells and load each distinct cell once.
    cell_by_coordinate = {}
    for coordinate in checkpoint_coords:
        lat, lon = coordinate
        cell_by_coordinate[coordinate] = _snap_to_cell(lat, lon)
    unique_cells = sorted(set(cell_by_coordinate.values()))

    forecast_by_cell = _load_from_cache(unique_cells, db)

    # Only cells without a usable cache entry need the provider request.
    missing_cells = []
    for cell in unique_cells:
        if cell not in forecast_by_cell:
            missing_cells.append(cell)
    if missing_cells:
        # Fetch all missing cells in one provider request (NFR-3).
        try:
            fetched_forecasts = open_meteo.get_forecasts(missing_cells)
        except ProviderError:
            fetched_forecasts = None

        if fetched_forecasts is not None:
            _store_in_cache(fetched_forecasts, db)
            for cell, forecast in zip(missing_cells, fetched_forecasts):
                forecast_by_cell[cell] = forecast
        # Failed cells stay absent; the final lookup maps them to None.

    # Restore the original coordinates as keys, including any unavailable cells.
    forecasts_by_coordinate = {}
    for coordinate, cell in cell_by_coordinate.items():
        forecasts_by_coordinate[coordinate] = forecast_by_cell.get(cell)
    return forecasts_by_coordinate


def _snap_to_cell(lat: float, lon: float) -> tuple[float, float]:
    """Round a coordinate to its 0.02-degree cache cell."""
    return (round(lat / _CELL_SIZE) * _CELL_SIZE, round(lon / _CELL_SIZE) * _CELL_SIZE)


def _cell_key(cell: tuple[float, float]) -> str:
    """Format a cell as the cache table's string key."""
    lat, lon = cell
    return f"{lat:.2f},{lon:.2f}"


def _load_from_cache(
    cells: list[tuple[float, float]], db: Session
) -> dict[tuple[float, float], open_meteo.Forecast]:
    """Load unexpired forecasts for the requested cells and provider source.

    Args:
        cells: Snapped (latitude, longitude) pairs in degrees.
        db: Session used for the cache query; the caller owns the transaction.

    Returns:
        Available forecasts keyed by cell; missing or expired cells are absent.
        Empty input returns an empty dictionary without querying the database.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: Reading the cached rows fails.
    """
    if not cells:
        return {}

    key_to_cell = {_cell_key(cell): cell for cell in cells}
    now = datetime.now(UTC)
    cache_query = select(ForecastCache).where(
        ForecastCache.cell_key.in_(key_to_cell.keys()),
        ForecastCache.source == _SOURCE,
        ForecastCache.expires_at > now,  # An expired row is a cache miss, not a hit.
    )
    cache_rows = db.execute(cache_query).scalars()

    # Convert stored string keys back to the coordinate tuples used by the caller.
    forecast_by_cell = {}
    for row in cache_rows:
        cell = key_to_cell[row.cell_key]
        forecast_by_cell[cell] = _deserialize(row)
    return forecast_by_cell


def _store_in_cache(forecasts: list[open_meteo.Forecast], db: Session) -> None:
    """Merge forecasts by cell/source, then flush without committing.

    Rows use this store operation's timestamp for fetched_at and the 60-minute
    expiry. See CODE_NOTES.md#forecast-caching for the timestamp distinction.

    Args:
        forecasts: Provider forecasts, each identified by its requested cell coordinates.
        db: Session receiving the cache rows; pending writes are flushed, not committed.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: Merging or flushing the cache rows fails.
    """
    now = datetime.now(UTC)
    for forecast in forecasts:
        cell = (forecast.lat, forecast.lon)
        cache_row = ForecastCache(
            cell_key=_cell_key(cell),
            source=_SOURCE,
            series=_serialize(forecast),
            fetched_at=now,
            expires_at=now + _CACHE_TTL,
        )
        db.merge(cache_row)
    # Autoflush is disabled; flush makes these writes visible to later reads in this session.
    db.flush()


def _serialize(forecast: open_meteo.Forecast) -> dict:
    """Flatten a Forecast into the cache row's JSON blob."""
    # Store elevation, ISO timestamps, and variable arrays together in JSON.
    return {
        "elevation_m": forecast.elevation_m,
        "time": [slot_time.isoformat() for slot_time in forecast.times],
        **forecast.series,
    }


def _deserialize(row: ForecastCache) -> open_meteo.Forecast:
    """Rebuild a Forecast from a cache row, preserving its original fetch time."""
    cached_data = row.series
    lat_text, lon_text = row.cell_key.split(",")
    lat = float(lat_text)
    lon = float(lon_text)
    times = [datetime.fromisoformat(slot_time) for slot_time in cached_data["time"]]

    # Separate weather-variable arrays from the elevation and timestamp metadata.
    weather_series = {}
    for variable, values in cached_data.items():
        if variable not in ("time", "elevation_m"):
            weather_series[variable] = values
    return open_meteo.Forecast(
        lat=lat,
        lon=lon,
        elevation_m=cached_data["elevation_m"],
        times=times,
        series=weather_series,
        # Preserve the row timestamp rather than the time of this cache lookup.
        fetched_at=row.fetched_at,
    )
