"""Rename movies table and movie_id foreign keys to media_items

Revision ID: 0003_rename_movies_media_items
Revises: 0002_directors_snapshot
Create Date: 2026-11-30
"""
from alembic import op

revision = "0003_rename_movies_media_items"
down_revision = "0002_directors_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("movies", "media_items")
    op.rename_table("movie_genres", "media_item_genres")

    op.alter_column("media_item_genres", "movie_id", new_column_name="media_item_id")
    op.alter_column("user_ratings", "movie_id", new_column_name="media_item_id")
    op.alter_column("watchlist_entries", "movie_id", new_column_name="media_item_id")

    op.execute("ALTER INDEX IF EXISTS ix_movies_imdb_id RENAME TO ix_media_items_imdb_id")
    op.execute("ALTER INDEX IF EXISTS ix_movies_title RENAME TO ix_media_items_title")
    op.execute("ALTER INDEX IF EXISTS ix_movies_release_year RENAME TO ix_media_items_release_year")
    op.execute("ALTER INDEX IF EXISTS ix_movies_media_type RENAME TO ix_media_items_media_type")

    op.execute(
        "ALTER TABLE user_ratings RENAME CONSTRAINT uq_user_ratings_movie_id TO uq_user_ratings_media_item_id"
    )
    op.execute(
        "ALTER TABLE watchlist_entries RENAME CONSTRAINT uq_watchlist_entries_movie_id TO uq_watchlist_entries_media_item_id"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE watchlist_entries RENAME CONSTRAINT uq_watchlist_entries_media_item_id TO uq_watchlist_entries_movie_id"
    )
    op.execute(
        "ALTER TABLE user_ratings RENAME CONSTRAINT uq_user_ratings_media_item_id TO uq_user_ratings_movie_id"
    )

    op.execute("ALTER INDEX IF EXISTS ix_media_items_media_type RENAME TO ix_movies_media_type")
    op.execute("ALTER INDEX IF EXISTS ix_media_items_release_year RENAME TO ix_movies_release_year")
    op.execute("ALTER INDEX IF EXISTS ix_media_items_title RENAME TO ix_movies_title")
    op.execute("ALTER INDEX IF EXISTS ix_media_items_imdb_id RENAME TO ix_movies_imdb_id")

    op.alter_column("watchlist_entries", "media_item_id", new_column_name="movie_id")
    op.alter_column("user_ratings", "media_item_id", new_column_name="movie_id")
    op.alter_column("media_item_genres", "media_item_id", new_column_name="movie_id")

    op.rename_table("media_item_genres", "movie_genres")
    op.rename_table("media_items", "movies")
