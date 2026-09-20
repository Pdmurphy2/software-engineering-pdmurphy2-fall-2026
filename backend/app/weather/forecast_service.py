"""Cell snapping + DB-backed forecast cache, sitting in front of the raw
Open-Meteo adapter (docs/design.md §4.4). Callers hand over checkpoint
coordinates and get forecasts back — snapping and caching stay hidden in
here, same as chunk 4's checkpoint generator doesn't know about weather.

Doesn't commit the DB session itself — the caller owns the transaction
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
    """checkpoint_coords are (lat, lon). Returns every INPUT coordinate
    mapped to its forecast, even when several coordinates share one cell.

    A coordinate maps to None if no forecast could be obtained for it --
    NFR-4: a weather-provider outage degrades the affected checkpoints to
    Unknown (FR-56 already treats missing data that way) rather than
    failing the whole trip; routing is the only provider allowed to do
    that. Cells already served from cache are unaffected by an outage on
    the cells that still needed a live fetch.
    """
    cell_by_coord = {coord: _snap_to_cell(*coord) for coord in checkpoint_coords}
    unique_cells = sorted(set(cell_by_coord.values()))

    forecast_by_cell = _load_from_cache(unique_cells, db)

    missing_cells = [cell for cell in unique_cells if cell not in forecast_by_cell]
    if missing_cells:
        # one batched call for every cell this trip actually needs, not
        # one call per checkpoint (NFR-3)
        try:
            fetched = open_meteo.get_forecasts(missing_cells)
        except ProviderError:
            fetched = None

        if fetched is not None:
            _store_in_cache(fetched, db)
            for cell, forecast in zip(missing_cells, fetched):
                forecast_by_cell[cell] = forecast
        # if fetched is None, missing_cells simply stay absent from
        # forecast_by_cell -- the .get(cell) below turns that into None
        # for every coordinate that needed one of those cells

    return {coord: forecast_by_cell.get(cell) for coord, cell in cell_by_coord.items()}


def _snap_to_cell(lat: float, lon: float) -> tuple[float, float]:
    return (round(lat / _CELL_SIZE) * _CELL_SIZE, round(lon / _CELL_SIZE) * _CELL_SIZE)


def _cell_key(cell: tuple[float, float]) -> str:
    lat, lon = cell
    return f"{lat:.2f},{lon:.2f}"


def _load_from_cache(
    cells: list[tuple[float, float]], db: Session
) -> dict[tuple[float, float], open_meteo.Forecast]:
    if not cells:
        return {}

    key_to_cell = {_cell_key(cell): cell for cell in cells}
    now = datetime.now(UTC)
    rows = db.execute(
        select(ForecastCache).where(
            ForecastCache.cell_key.in_(key_to_cell.keys()),
            ForecastCache.source == _SOURCE,
            ForecastCache.expires_at > now,  # an expired row is a cache miss, not a hit
        )
    ).scalars()

    return {key_to_cell[row.cell_key]: _deserialize(row) for row in rows}


def _store_in_cache(forecasts: list[open_meteo.Forecast], db: Session) -> None:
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
    # our session has autoflush off (app/db/session.py), so without this a
    # later _load_from_cache in the *same* session wouldn't see what was
    # just written here — flush pushes it to the DB without committing,
    # so the caller still owns the transaction boundary
    db.flush()


def _serialize(forecast: open_meteo.Forecast) -> dict:
    # one JSON blob per row: elevation + times + every variable, keyed the
    # same way the raw Open-Meteo response is — no separate columns to
    # keep in sync with whatever variables get added later
    return {
        "elevation_m": forecast.elevation_m,
        "time": [t.isoformat() for t in forecast.times],
        **forecast.series,
    }


def _deserialize(row: ForecastCache) -> open_meteo.Forecast:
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
        # the row's own original fetch time, not "now" -- a cache hit
        # wasn't just retrieved, and FR-28 means the real retrieval time
        fetched_at=row.fetched_at,
    )
