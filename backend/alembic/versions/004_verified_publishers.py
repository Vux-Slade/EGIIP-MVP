"""Track publisher identity verification separately from article verification.

Revision ID: 004
Revises: 003
"""
from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "sources" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("sources")}
    if "is_verified" not in columns:
        op.add_column(
            "sources",
            sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "sources" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("sources")}
    if "is_verified" in columns:
        op.drop_column("sources", "is_verified")
