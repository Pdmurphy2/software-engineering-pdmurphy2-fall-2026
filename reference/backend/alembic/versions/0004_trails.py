"""create trails, trail_ratings, trail_favorites; seed 5 real trails

Revision ID: 0004
Revises: 0003
Create Date: 2026-09-21

Curated trail catalog and fixed seed data (ADR-021).
Seed provenance: CODE_NOTES.md#trail-seed-provenance.
"""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_SEEDED_AT = datetime(2026, 9, 21, tzinfo=timezone.utc)


def upgrade() -> None:
    """Create trail, rating, and favorite tables, then insert the fixed catalog."""
    op.create_table(
        "trails",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("region", sa.String, nullable=False),
        sa.Column("trailhead_lat", sa.Float, nullable=False),
        sa.Column("trailhead_lon", sa.Float, nullable=False),
        sa.Column("destination_lat", sa.Float, nullable=False),
        sa.Column("destination_lon", sa.Float, nullable=False),
        sa.Column("distance_m", sa.Float, nullable=False),
        sa.Column("elevation_gain_m", sa.Float, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "trail_ratings",
        sa.Column("trail_id", UUID(as_uuid=True), sa.ForeignKey("trails.id"), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("stars", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "trail_favorites",
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("trail_id", UUID(as_uuid=True), sa.ForeignKey("trails.id"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # Freeze the seed table shape here so later ORM model changes do not alter this migration.
    trails = sa.table(
        "trails",
        sa.column("id", UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("region", sa.String),
        sa.column("trailhead_lat", sa.Float),
        sa.column("trailhead_lon", sa.Float),
        sa.column("destination_lat", sa.Float),
        sa.column("destination_lon", sa.Float),
        sa.column("distance_m", sa.Float),
        sa.column("elevation_gain_m", sa.Float),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        trails,
        [
            {
                "id": "a08af623-b266-4c1d-9e23-61aed6fd5713",
                "name": "Blue Lakes Trail #201",
                "region": "Mt. Sneffels Wilderness",
                "trailhead_lat": 38.0339793,
                "trailhead_lon": -107.8076779,
                "destination_lat": 38.002891,
                "destination_lon": -107.815990,
                "distance_m": 5004.15,
                "elevation_gain_m": 467,
                "created_at": _SEEDED_AT,
            },
            {
                "id": "4f80deed-aa51-425e-b93b-e001087b480e",
                "name": "Montrose Riverway Trail",
                "region": "Montrose",
                "trailhead_lat": 38.4884127,
                "trailhead_lon": -107.8953666,
                "destination_lat": 38.463711,
                "destination_lon": -107.87796,
                "distance_m": 3986.02,
                "elevation_gain_m": 28,
                "created_at": _SEEDED_AT,
            },
            {
                "id": "24e31edc-0699-4652-a08e-d06a73421c24",
                "name": "Hanging Lake Trail",
                "region": "Glenwood Canyon",
                "trailhead_lat": 39.5883038,
                "trailhead_lon": -107.1923573,
                "destination_lat": 39.6015744,
                "destination_lon": -107.1915223,
                "distance_m": 2612.79,
                "elevation_gain_m": 322,
                "created_at": _SEEDED_AT,
            },
            {
                "id": "dc52338b-42b5-4be4-8954-af32cb935c89",
                "name": "Maroon Lake to West Maroon Trail",
                "region": "Maroon Bells, Aspen",
                "trailhead_lat": 39.0985332,
                "trailhead_lon": -106.9406985,
                "destination_lat": 39.0882820,
                "destination_lon": -106.9660832,
                "distance_m": 3064.58,
                "elevation_gain_m": 172,
                "created_at": _SEEDED_AT,
            },
            {
                "id": "556e381c-d914-4472-ae0f-4fb4901b17fb",
                "name": "Royal Arch Trail",
                "region": "Chautauqua, Boulder",
                "trailhead_lat": 39.9987932,
                "trailhead_lon": -105.2829937,
                "destination_lat": 39.9819558,
                "destination_lon": -105.2914851,
                "distance_m": 2658.19,
                "elevation_gain_m": 384,
                "created_at": _SEEDED_AT,
            },
        ],
    )


def downgrade() -> None:
    """Drop dependent favorites and ratings before dropping the trail table."""
    op.drop_table("trail_favorites")
    op.drop_table("trail_ratings")
    op.drop_table("trails")
