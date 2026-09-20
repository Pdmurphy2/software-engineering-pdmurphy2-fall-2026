"""GET/POST/DELETE /api/v1/trails/*, GET /api/v1/me/favorites
(docs/design.md §7.6, ADR-021) -- a small curated trail catalog, not a
live external search. Rating/favoriting reuse chunk 9's auth as-is:
get_current_user + require_csrf, no new auth mechanism.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.api.schemas import Point
from app.db.models import Trail, TrailFavorite, TrailRating, User
from app.db.session import get_db

router = APIRouter()


class RateTrailRequest(BaseModel):
    stars: int = Field(ge=1, le=5)


class TrailOut(BaseModel):
    id: uuid.UUID
    name: str
    region: str
    trailhead: Point
    destination: Point
    distance_m: float
    elevation_gain_m: float
    average_rating: float | None  # None = no ratings yet, not 0
    rating_count: int


@router.get("/trails", response_model=list[TrailOut])
def list_trails(q: str | None = None, db: Session = Depends(get_db)) -> list[TrailOut]:
    stmt = select(Trail)
    if q:
        # a small curated catalog doesn't need real search infrastructure
        # (ADR-021) -- a case-insensitive substring match on the name is enough
        stmt = stmt.where(Trail.name.ilike(f"%{q}%"))
    trails = db.scalars(stmt.order_by(Trail.name)).all()
    return [_to_trail_out(trail, db) for trail in trails]


@router.get("/trails/{trail_id}", response_model=TrailOut)
def get_trail(trail_id: uuid.UUID, db: Session = Depends(get_db)) -> TrailOut:
    trail = _get_trail_or_404(trail_id, db)
    return _to_trail_out(trail, db)


@router.post("/trails/{trail_id}/rating", response_model=TrailOut)
def rate_trail(
    trail_id: uuid.UUID,
    request: RateTrailRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TrailOut:
    trail = _get_trail_or_404(trail_id, db)

    existing = db.get(TrailRating, {"trail_id": trail_id, "user_id": user.id})
    if existing is not None:
        existing.stars = request.stars  # re-rating replaces, never duplicates (FR-64)
    else:
        db.add(
            TrailRating(
                trail_id=trail_id, user_id=user.id, stars=request.stars, created_at=datetime.now(timezone.utc)
            )
        )
    db.flush()
    return _to_trail_out(trail, db)


@router.delete("/trails/{trail_id}/rating", status_code=204)
def delete_rating(
    trail_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    existing = db.get(TrailRating, {"trail_id": trail_id, "user_id": user.id})
    if existing is not None:
        db.delete(existing)
        db.flush()  # autoflush=False (app/db/session.py) -- a same-session read right after this needs it gone now


@router.post("/trails/{trail_id}/favorite", status_code=204)
def favorite_trail(
    trail_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    _get_trail_or_404(trail_id, db)

    existing = db.get(TrailFavorite, {"user_id": user.id, "trail_id": trail_id})
    if existing is None:
        db.add(TrailFavorite(user_id=user.id, trail_id=trail_id, created_at=datetime.now(timezone.utc)))
        db.flush()


@router.delete("/trails/{trail_id}/favorite", status_code=204)
def unfavorite_trail(
    trail_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    existing = db.get(TrailFavorite, {"user_id": user.id, "trail_id": trail_id})
    if existing is not None:
        db.delete(existing)
        db.flush()


@router.get("/me/favorites", response_model=list[TrailOut])
def list_favorites(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TrailOut]:
    stmt = (
        select(Trail)
        .join(TrailFavorite, TrailFavorite.trail_id == Trail.id)
        .where(TrailFavorite.user_id == user.id)
        .order_by(Trail.name)
    )
    trails = db.scalars(stmt).all()
    return [_to_trail_out(trail, db) for trail in trails]


def _get_trail_or_404(trail_id: uuid.UUID, db: Session) -> Trail:
    trail = db.get(Trail, trail_id)
    if trail is None:
        raise HTTPException(
            status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "trail not found"}}
        )
    return trail


def _to_trail_out(trail: Trail, db: Session) -> TrailOut:
    # computed on read, not denormalized onto Trail -- see models.py's
    # TrailRating docstring for why
    avg_stars, count = db.execute(
        select(func.avg(TrailRating.stars), func.count(TrailRating.stars)).where(TrailRating.trail_id == trail.id)
    ).one()
    return TrailOut(
        id=trail.id,
        name=trail.name,
        region=trail.region,
        trailhead=Point(lat=trail.trailhead_lat, lon=trail.trailhead_lon),
        destination=Point(lat=trail.destination_lat, lon=trail.destination_lon),
        distance_m=trail.distance_m,
        elevation_gain_m=trail.elevation_gain_m,
        average_rating=float(avg_stars) if avg_stars is not None else None,
        rating_count=count,
    )
