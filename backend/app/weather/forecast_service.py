"""Cell snapping and a DB-backed forecast cache, in front of the raw
Open-Meteo adapter (docs/design.md §4.4). Callers hand over checkpoint
coordinates and get forecasts back -- snapping and caching stay hidden
in here, the same way the checkpoint generator doesn't know about weather.

Doesn't commit the DB session itself -- the caller owns the transaction
boundary (a FastAPI request, or a test that wants to roll everything
back). Storing a forecast still shows up to a read later in the same
session even without a commit, which is what makes the cache-hit test
below possible without any real waiting.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ForecastCache
from app.providers import open_meteo
from app.providers.retry import ProviderError

_CELL_SIZE = 0.02  # ~2km (design.md §4.4) — nearby checkpoints share one cached forecast
_CACHE_TTL = timedelta(minutes=60)  # HRRR updates hourly
_SOURCE = "open-meteo"


def get_forecasts(
    checkpoint_coords: list[tuple[float, float]], db: Session
) -> dict[tuple[float, float], open_meteo.Forecast | None]:
    """Fetch forecasts for checkpoint coordinates, using and filling the cache.

    Args:
        checkpoint_coords: (Latitude, longitude) pairs, one per checkpoint.
        db: Open database session used to read and store cached forecasts.
            The caller owns the commit or rollback.

    Returns:
        Every input coordinate mapped to its forecast, even when several
        coordinates share one cell. A coordinate maps to None if no
        forecast could be obtained for it (NFR-4): a weather-provider
        outage degrades the affected checkpoints to Unknown (FR-56
        already treats missing data that way) rather than failing the
        whole trip -- routing is the only provider allowed to do that.
        Cells already served from cache are unaffected by an outage on
        the cells that still needed a live fetch.
    """
    cell_by_coord = {coord: _snap_to_cell(*coord) for coord in checkpoint_coords}
    unique_cells = sorted(set(cell_by_coord.values()))

    forecast_by_cell = _load_from_cache(unique_cells, db)

    missing_cells = [cell for cell in unique_cells if cell not in forecast_by_cell]
    if missing_cells:
        # One batched call for every cell this trip actually needs, not one call per checkpoint (NFR-3).
        try:
            fetched = open_meteo.get_forecasts(missing_cells)
        except ProviderError:
            fetched = None

        if fetched is not None:
            _store_in_cache(fetched, db)
            for cell, forecast in zip(missing_cells, fetched):
                forecast_by_cell[cell] = forecast
        # If fetched is None, missing_cells simply stay absent from
        # forecast_by_cell -- the .get(cell) below turns that into None
        # for every coordinate that needed one of those cells.

    return {coord: forecast_by_cell.get(cell) for coord, cell in cell_by_coord.items()}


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
    """Load any unexpired cached forecasts for the given cells."""
    if not cells:
        return {}

    key_to_cell = {_cell_key(cell): cell for cell in cells}
    now = datetime.now(UTC)
    rows = db.execute(
        select(ForecastCache).where(
            ForecastCache.cell_key.in_(key_to_cell.keys()),
            ForecastCache.source == _SOURCE,
            ForecastCache.expires_at > now,  # An expired row is a cache miss, not a hit.
        )
    ).scalars()

    return {key_to_cell[row.cell_key]: _deserialize(row) for row in rows}


def _store_in_cache(forecasts: list[open_meteo.Forecast], db: Session) -> None:
    """Upsert each forecast into the cache table, keyed by cell and source."""
    now = datetime.now(UTC)
    for forecast in forecasts:
        cell = (forecast.lat, forecast.lon)
        db.merge(
            ForecastCache(
                cell_key=_cell_key(cell),
                source=_SOURCE,
                series=_serialize(forecast),
                fetched_at=now,
                expires_at=now + _CACHE_TTL,
            )
        )
    # This session has autoflush off (app/db/session.py), so without this a
    # later _load_from_cache in the *same* session wouldn't see what was
    # just written here -- flush pushes it to the DB without committing,
    # so the caller still owns the transaction boundary.
    db.flush()


def _serialize(forecast: open_meteo.Forecast) -> dict:
    """Flatten a Forecast into the cache row's JSON blob."""
    # One JSON blob per row: elevation + times + every variable, keyed the
    # same way the raw Open-Meteo response is -- no separate columns to
    # keep in sync with whatever variables get added later.
    return {
        "elevation_m": forecast.elevation_m,
        "time": [t.isoformat() for t in forecast.times],
        **forecast.series,
    }


def _deserialize(row: ForecastCache) -> open_meteo.Forecast:
    """Rebuild a Forecast from a cache row, preserving its original fetch time."""
    data = row.series
    lat, lon = (float(x) for x in row.cell_key.split(","))
    times = [datetime.fromisoformat(t) for t in data["time"]]
    series = {k: v for k, v in data.items() if k not in ("time", "elevation_m")}
    return open_meteo.Forecast(
        lat=lat,
        lon=lon,
        elevation_m=data["elevation_m"],
        times=times,
        series=series,
        # The row's own original fetch time, not "now" -- a cache hit
        # wasn't just retrieved, and FR-28 means the real retrieval time.
        fetched_at=row.fetched_at,
    )
