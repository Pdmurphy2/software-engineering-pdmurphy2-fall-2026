"""create forecast_cache table

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-20

The first persistent table after the empty baseline (ADR-011, design §4.4/§6).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the forecast cache table."""
    op.create_table(
        "forecast_cache",
        sa.Column("cell_key", sa.String, primary_key=True),
        sa.Column("source", sa.String, primary_key=True),
        sa.Column("series", JSONB, nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Drop the forecast cache table and its cached forecasts."""
    op.drop_table("forecast_cache")
