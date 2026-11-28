"""Store the original publisher name for aggregator-discovered articles.

Revision ID: 003
Revises: 002
"""
from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "articles" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("articles")}
    if "publisher_name" not in columns:
        op.add_column("articles", sa.Column("publisher_name", sa.String(length=255), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "articles" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("articles")}
    if "publisher_name" in columns:
        op.drop_column("articles", "publisher_name")
