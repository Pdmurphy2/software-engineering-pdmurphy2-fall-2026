"""GET /api/v1/geocode (docs/design.md §7.1, FR-1)."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.providers import ors
from app.providers.retry import ProviderError

router = APIRouter()


class PlaceOut(BaseModel):
    label: str
    lat: float
    lon: float


@router.get("/geocode", response_model=list[PlaceOut])
def geocode(q: str = Query(min_length=2)) -> list[PlaceOut]:
    # min_length=2 stops a single keystroke from burning a request against
    # ORS's geocoding quota; real debouncing still belongs on the frontend
    try:
        places = ors.geocode(q)
    except ProviderError as exc:
        raise HTTPException(
            status_code=502, detail={"error": {"code": "PROVIDER_ERROR", "message": str(exc)}}
        ) from exc

    # zero matches is a normal, valid result (ORS returns 200 with an empty
    # list, not a 404) -- an empty array here, not an error
    return [PlaceOut(label=place.label, lat=place.lat, lon=place.lon) for place in places]
