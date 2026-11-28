"""Initial EGIIP schema

Revision ID: 001
Revises:
Create Date: 2026-11-19
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tables are also created via Base.metadata.create_all on startup.
    # This migration documents the intended schema for production use.
    op.execute("SELECT 1")  # no-op placeholder when create_all already applied
    # Full autogenerate can be run with: alembic revision --autogenerate -m "..."


def downgrade() -> None:
    pass
