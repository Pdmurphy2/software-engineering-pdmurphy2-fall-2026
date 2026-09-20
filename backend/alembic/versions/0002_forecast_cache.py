"""create forecast_cache table

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-20

First real table (see docs/decisions.md ADR-011) — chunk 1's baseline
migration was deliberately empty until something actually needed to
persist data. This is that something (design.md §4.4, §6).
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
    op.create_table(
        "forecast_cache",
        sa.Column("cell_key", sa.String, primary_key=True),
        sa.Column("source", sa.String, primary_key=True),
        sa.Column("series", JSONB, nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("forecast_cache")
