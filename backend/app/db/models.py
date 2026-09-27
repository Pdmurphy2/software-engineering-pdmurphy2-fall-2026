"""Current SQLAlchemy tables; schema changes are recorded in Alembic migrations."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    """An account with its public email, password hash, and creation timestamp (FR-38)."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime]


class ForecastCache(Base):
    """One forecast series per (latitude/longitude cell key, provider source).

    The grid uses 0.02-degree spacing. series holds elevation, timestamps, and
    aligned variable arrays; fetched_at and expires_at control cache age.
    """

    __tablename__ = "forecast_cache"

    cell_key: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(primary_key=True)
    series: Mapped[dict] = mapped_column(JSONB)  # times + every variable, keyed like the raw API response
    fetched_at: Mapped[datetime]
    expires_at: Mapped[datetime]


class Trail(Base):
    """A curated trail with fixed endpoints and catalog distance/elevation (ADR-021).

    The planner calculates travel time from its fetched route and selected pace.
    Catalog measurements are seed data, not recalculated planning results.
    """

    __tablename__ = "trails"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str]
    region: Mapped[str]
    trailhead_lat: Mapped[float]
    trailhead_lon: Mapped[float]
    destination_lat: Mapped[float]
    destination_lon: Mapped[float]
    distance_m: Mapped[float]
    elevation_gain_m: Mapped[float]
    created_at: Mapped[datetime]


class TrailRating(Base):
    """One user's 1-5 star rating per trail; re-rating updates this row (FR-64).

    The API computes the trail's average on read rather than storing a second copy.
    """

    __tablename__ = "trail_ratings"

    trail_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("trails.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    stars: Mapped[int]
    created_at: Mapped[datetime]


class TrailFavorite(Base):
    """A user's favorited trail (FR-66) -- plain join table."""

    __tablename__ = "trail_favorites"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    trail_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("trails.id"), primary_key=True)
    created_at: Mapped[datetime]
