"""Persist news and media agent output.

Revision ID: 002
Revises: 001
"""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "articles" not in inspector.get_table_names():
        return

    existing_columns = {column["name"] for column in inspector.get_columns("articles")}
    columns = [
        sa.Column("image_attribution", sa.String(length=512), nullable=True),
        sa.Column("key_points", sa.JSON(), nullable=True),
        sa.Column("agent_confidence", sa.Float(), nullable=True),
        sa.Column("auto_published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.false()),
    ]
    for column in columns:
        if column.name not in existing_columns:
            op.add_column("articles", column)

    existing_indexes = {index["name"] for index in inspector.get_indexes("articles")}
    if "ix_articles_is_featured" not in existing_indexes:
        op.create_index("ix_articles_is_featured", "articles", ["is_featured"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "articles" not in inspector.get_table_names():
        return
    existing_indexes = {index["name"] for index in inspector.get_indexes("articles")}
    if "ix_articles_is_featured" in existing_indexes:
        op.drop_index("ix_articles_is_featured", table_name="articles")
    op.drop_column("articles", "is_featured")
    op.drop_column("articles", "auto_published_at")
    op.drop_column("articles", "agent_confidence")
    op.drop_column("articles", "key_points")
    op.drop_column("articles", "image_attribution")
