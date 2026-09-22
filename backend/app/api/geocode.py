"""GET /api/v1/geocode (docs/design.md §7.1, FR-1)."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.providers import ors
from app.providers.retry import ProviderError

router = APIRouter()


class PlaceOut(BaseModel):
    """One place/address search result."""

    label: str
    lat: float
    lon: float


@router.get("/geocode", response_model=list[PlaceOut])
def geocode(q: str = Query(min_length=2)) -> list[PlaceOut]:
    """Search for places or addresses matching the query (FR-1).

    Args:
        q: Free-text search string. Must be at least 2 characters, so a
            single keystroke doesn't burn a request against ORS's
            geocoding quota -- real debouncing still belongs on the frontend.

    Returns:
        Matching places. Empty, not a 404, when nothing matched (ORS's
        own "no results" shape).

    Raises:
        HTTPException: 502 if the provider request fails.
    """
    try:
        places = ors.geocode(q)
    except ProviderError as exc:
        raise HTTPException(
            status_code=502, detail={"error": {"code": "PROVIDER_ERROR", "message": str(exc)}}
        ) from exc

    return [PlaceOut(label=place.label, lat=place.lat, lon=place.lon) for place in places]
