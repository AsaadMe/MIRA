"""Add directors column and analytics_snapshots table

Revision ID: 0002_directors_and_analytics_snapshot
Revises: 0001_initial
Create Date: 2026-11-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_directors_snapshot"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("movies", sa.Column("directors", sa.Text(), nullable=True))
    op.create_table(
        "analytics_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("analytics_snapshots")
    op.drop_column("movies", "directors")
