"""create users table

Revision ID: 0003
Revises: 0002
Create Date: 2026-09-21

FR-38 (register/login/logout) -- design.md §6, §10. Just the identity
columns needed for that; role/is_active/etc. from the full design's USERS
table aren't here because nothing reads them yet.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the user account table."""
    op.create_table(
        "users",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String, nullable=False, unique=True),
        sa.Column("password_hash", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Drop the user account table."""
    op.drop_table("users")
