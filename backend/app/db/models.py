"""SQLAlchemy models -- the DB schema as it exists right now. Alembic
migrations (alembic/versions/) track how it got here; this file is just
what it currently looks like.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    """An account (design.md §6, §10). Just enough for FR-38
    (register/login/logout) -- columns for things nothing reads yet
    (role, is_active) aren't here; add them when a real feature needs
    them, not before."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime]


class ForecastCache(Base):
    """One row per (cell, source): the 15-minute forecast series for a
    ~2km grid cell, so nearby checkpoints share one row instead of each
    fetching (and storing) their own (design.md §4.4)."""

    __tablename__ = "forecast_cache"

    cell_key: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(primary_key=True)
    series: Mapped[dict] = mapped_column(JSONB)  # times + every variable, keyed like the raw API response
    fetched_at: Mapped[datetime]
    expires_at: Mapped[datetime]


class Trail(Base):
    """A real, curated trail in the catalog (design.md §6/§7.6, ADR-021) --
    seeded once via migration from real, ORS-verified data, not a live
    external search. distance_m/elevation_gain_m are static physical
    properties of the trail; estimated hiking *time* stays dynamic
    (depends on pace/date) and is computed by the existing planner from
    trailhead/destination, not stored here."""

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
    """A user's 1-5 star rating of a trail (FR-64) -- one row per
    (trail, user); re-rating replaces it rather than adding a second one.
    Average shown to users is computed on read (AVG(stars)), not
    denormalized onto Trail -- the dataset is small enough that a cached
    column would only add a sync-bug risk for no real benefit."""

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
