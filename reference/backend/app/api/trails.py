"""Serve the curated trail catalog, ratings, and favorites (ADR-021).

Mutations require a session and CSRF check; get_db commits or rolls back.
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
    """POST /trails/{id}/rating's request body."""

    stars: int = Field(ge=1, le=5)


class TrailOut(BaseModel):
    """A catalog trail, with its rating aggregated on read (not stored)."""

    id: uuid.UUID
    name: str
    region: str
    trailhead: Point
    destination: Point
    distance_m: float
    elevation_gain_m: float
    average_rating: float | None  # None = no ratings yet, not 0.
    rating_count: int


@router.get("/trails", response_model=list[TrailOut])
def list_trails(q: str | None = None, db: Session = Depends(get_db)) -> list[TrailOut]:
    """List trails alphabetically, with optional case-insensitive name filtering.

    Args:
        q: Optional SQL ILIKE search text; % and _ retain wildcard meanings.
        db: Session used to load trails and aggregate their ratings.

    Returns:
        Matching trails with rating averages/counts, or an empty list.
    """
    statement = select(Trail)
    if q:
        # Wrap the query to match anywhere in the name (ADR-021).
        statement = statement.where(Trail.name.ilike(f"%{q}%"))
    trails = db.scalars(statement.order_by(Trail.name)).all()
    return [_to_trail_out(trail, db) for trail in trails]


@router.get("/trails/{trail_id}", response_model=TrailOut)
def get_trail(trail_id: uuid.UUID, db: Session = Depends(get_db)) -> TrailOut:
    """Get one catalog trail by id.

    Raises:
        HTTPException: 404 if no trail has that id.
    """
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
    """Rate a trail 1-5 stars, replacing the caller's existing rating if any (FR-64).

    Session and CSRF dependencies check the caller before this function runs.
    get_db owns the transaction; this function flushes the write but does not commit it.

    Args:
        trail_id: Catalog trail UUID from the URL.
        request: Validated star value, from 1 through 5.
        user: Account resolved from the session cookie, not supplied in the JSON body.
        _csrf: Unused result of the required cookie/header CSRF check.
        db: Request's database session for the rating write and aggregate read.

    Returns:
        Trail details with the updated average and count across all users' ratings.
        The caller's personal rating is not a separate response field.

    Raises:
        HTTPException: 404 if no trail has that id.
    """
    trail = _get_trail_or_404(trail_id, db)

    # Update this user's existing rating or add their first one.
    existing_rating = db.get(TrailRating, {"trail_id": trail_id, "user_id": user.id})
    if existing_rating is not None:
        existing_rating.stars = request.stars  # Re-rating replaces, never duplicates (FR-64).
    else:
        db.add(
            TrailRating(
                trail_id=trail_id, user_id=user.id, stars=request.stars, created_at=datetime.now(timezone.utc)
            )
        )
    # Send the pending write to PostgreSQL so the next query includes the new stars.
    # autoflush=False means a read will not do this automatically; commit happens in get_db.
    db.flush()
    return _to_trail_out(trail, db)


@router.delete("/trails/{trail_id}/rating", status_code=204)
def delete_rating(
    trail_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    """Remove the caller's rating for a trail, if one exists."""
    existing = db.get(TrailRating, {"trail_id": trail_id, "user_id": user.id})
    if existing is not None:
        db.delete(existing)
        # autoflush=False (app/db/session.py) -- a same-session read right after this needs it gone now.
        db.flush()


@router.post("/trails/{trail_id}/favorite", status_code=204)
def favorite_trail(
    trail_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    """Favorite a trail for the caller (idempotent -- favoriting twice is a no-op).

    Raises:
        HTTPException: 404 if no trail has that id.
    """
    _get_trail_or_404(trail_id, db)

    # Both user and trail identify a favorite row.
    # Regression history: CODE_NOTES.md#why-the-composite-pk-favoriterating-lookup-is-trustworthy.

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
    """Remove a trail from the caller's favorites, if it's there."""
    existing = db.get(TrailFavorite, {"user_id": user.id, "trail_id": trail_id})
    if existing is not None:
        db.delete(existing)
        db.flush()


@router.get("/me/favorites", response_model=list[TrailOut])
def list_favorites(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TrailOut]:
    """List the caller's favorited trails."""
    statement = (
        select(Trail)
        .join(TrailFavorite, TrailFavorite.trail_id == Trail.id)
        .where(TrailFavorite.user_id == user.id)
        .order_by(Trail.name)
    )
    trails = db.scalars(statement).all()
    return [_to_trail_out(trail, db) for trail in trails]


def _get_trail_or_404(trail_id: uuid.UUID, db: Session) -> Trail:
    """Look up a trail by id, or raise the documented 404."""
    trail = db.get(Trail, trail_id)
    if trail is None:
        raise HTTPException(
            status_code=404, detail={"error": {"code": "NOT_FOUND", "message": "trail not found"}}
        )
    return trail


def _to_trail_out(trail: Trail, db: Session) -> TrailOut:
    """Build a trail response with its current rating average and count; unrated averages are None."""
    # Calculate the average and count for this trail, across all users who rated it.
    rating_query = select(func.avg(TrailRating.stars), func.count(TrailRating.stars)).where(
        TrailRating.trail_id == trail.id
    )
    average_stars, rating_count = db.execute(rating_query).one()

    # Return catalog data and the calculated ratings in the shape expected by the frontend.
    return TrailOut(
        id=trail.id,
        name=trail.name,
        region=trail.region,
        trailhead=Point(lat=trail.trailhead_lat, lon=trail.trailhead_lon),
        destination=Point(lat=trail.destination_lat, lon=trail.destination_lon),
        distance_m=trail.distance_m,
        elevation_gain_m=trail.elevation_gain_m,
        average_rating=float(average_stars) if average_stars is not None else None,
        rating_count=rating_count,
    )
