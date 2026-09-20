"""SQLAlchemy models — the DB schema as it exists right now. Alembic
migrations (alembic/versions/) track how it got here; this file is just
what it currently looks like.
"""

import uuid
from datetime import datetime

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
