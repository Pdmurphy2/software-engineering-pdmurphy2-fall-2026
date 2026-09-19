"""initial (empty) baseline

Revision ID: 0001
Revises:
Create Date: 2026-09-19

Proves the migration tooling runs end to end against the real database.
No tables yet — those arrive in whichever chunk first needs to persist
something (see docs/decisions.md ADR-011).
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
