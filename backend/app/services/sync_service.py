from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
from pathlib import Path

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AppSettings,
    Genre,
    Movie,
    SyncHistory,
    UserRating,
    WatchlistEntry,
)
from app.providers.imdb import (
    IMDB_ID_RE,
    IMDbProvider,
    NormalizedTitleRecord,
    PublicIMDbProvider,
    extract_imdb_user_id,
    fetch_directors_batch,
    fetch_poster_url,
)

logger = logging.getLogger(__name__)


def _get_or_create_genres(db: Session, names: list[str]) -> list[Genre]:
    if not names:
        return []
    existing = {
        g.name: g
        for g in db.scalars(select(Genre).where(Genre.name.in_(names))).all()
    }
    result: list[Genre] = []
    for name in names:
        genre = existing.get(name)
        if genre is None:
            genre = Genre(name=name)
            db.add(genre)
            db.flush()
            existing[name] = genre
        result.append(genre)
    return result


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def upsert_movie(db: Session, rec: NormalizedTitleRecord) -> tuple[Movie, bool]:
    """Idempotently insert or update a Movie by imdb_id. Returns (movie, created)."""
    movie = db.scalar(select(Movie).where(Movie.imdb_id == rec.imdb_id))
    created = movie is None
    if movie is None:
        movie = Movie(imdb_id=rec.imdb_id, title=rec.title, media_type=rec.media_type)
        db.add(movie)

    changed = created
    if movie.title != rec.title:
        movie.title = rec.title
        changed = True
    if rec.release_year is not None and movie.release_year != rec.release_year:
        movie.release_year = rec.release_year
        changed = True
    if rec.release_date is not None and movie.release_date != rec.release_date:
        movie.release_date = rec.release_date
        changed = True
    if rec.media_type and movie.media_type != rec.media_type:
        movie.media_type = rec.media_type
        changed = True
    if rec.runtime_minutes is not None and movie.runtime_minutes != rec.runtime_minutes:
        movie.runtime_minutes = rec.runtime_minutes
        changed = True
    if rec.imdb_rating is not None and movie.imdb_rating != rec.imdb_rating:
        movie.imdb_rating = rec.imdb_rating
        changed = True
    if rec.imdb_vote_count is not None and movie.imdb_vote_count != rec.imdb_vote_count:
        movie.imdb_vote_count = rec.imdb_vote_count
        changed = True
    if (
        rec.poster_url
        and not (movie.poster_url and movie.poster_url.startswith("/api/posters/"))
        and movie.poster_url != rec.poster_url
    ):
        movie.poster_url = rec.poster_url
        changed = True
    if rec.plot and movie.plot != rec.plot:
        movie.plot = rec.plot
        changed = True
    if rec.genres and {g.name for g in movie.genres} != set(rec.genres):
        movie.genres = _get_or_create_genres(db, rec.genres)
        changed = True
    if rec.directors:
        joined_directors = ", ".join(rec.directors)
        if movie.directors != joined_directors:
            movie.directors = joined_directors
            changed = True

    if changed:
        movie.metadata_updated_at = datetime.now(timezone.utc)
        db.flush()
    return movie, created


def apply_ratings_records(
    db: Session, records: list[NormalizedTitleRecord], source: str = "imdb"
) -> tuple[int, int]:
    """Upsert movies and their UserRating rows. Returns (added, updated)."""
    added = 0
    updated = 0
    for rec in records:
        movie, movie_created = upsert_movie(db, rec)
        if rec.user_rating is None:
            if movie_created:
                added += 1
            continue

        rating_row = db.scalar(select(UserRating).where(UserRating.movie_id == movie.id))
        if rating_row is None:
            db.add(
                UserRating(
                    movie_id=movie.id,
                    rating=rec.user_rating,
                    rated_at=rec.rated_at,
                    source=source,
                )
            )
            added += 1
        else:
            existing_rated_at = _as_utc(rating_row.rated_at)
            incoming_rated_at = _as_utc(rec.rated_at)
            changed = rating_row.rating != rec.user_rating or (
                incoming_rated_at is not None and existing_rated_at != incoming_rated_at
            )
            if changed:
                rating_row.rating = rec.user_rating
                if rec.rated_at is not None:
                    rating_row.rated_at = rec.rated_at
                rating_row.source = source
            if changed or movie_created:
                updated += 1
    return added, updated


def apply_watchlist_records(
    db: Session,
    records: list[NormalizedTitleRecord],
    source: str = "imdb",
    remove_missing: bool = True,
) -> tuple[int, int, int]:
    """Upsert movies and WatchlistEntry rows. Never deletes Movie or UserRating on removal."""
    added = 0
    updated = 0
    removed = 0
    seen_movie_ids: set[int] = set()

    for rec in records:
        movie, movie_created = upsert_movie(db, rec)
        seen_movie_ids.add(movie.id)
        entry = db.scalar(select(WatchlistEntry).where(WatchlistEntry.movie_id == movie.id))
        if entry is None:
            db.add(
                WatchlistEntry(
                    movie_id=movie.id,
                    added_at=rec.added_at or datetime.now(timezone.utc),
                    source=source,
                )
            )
            added += 1
        elif movie_created:
            updated += 1

    if remove_missing:
        existing_entries = db.scalars(select(WatchlistEntry)).all()
        for entry in existing_entries:
            if entry.movie_id not in seen_movie_ids:
                db.delete(entry)
                removed += 1

    return added, updated, removed


def _cache_poster_locally(imdb_id: str, remote_url: str | None, poster_dir: Path, client: httpx.Client) -> str | None:
    """Download poster image to local volume and return local API path, or None on failure."""
    if not IMDB_ID_RE.match(imdb_id):
        return None
    target = poster_dir / f"{imdb_id}.jpg"
    if target.exists() and target.stat().st_size > 0:
        return f"/api/posters/{imdb_id}.jpg"

    url = remote_url if (remote_url and remote_url.startswith("http")) else fetch_poster_url(imdb_id, client=client)
    if not url:
        return None
    try:
        resp = client.get(url)
        if resp.status_code == 200 and resp.content:
            target.write_bytes(resp.content)
            return f"/api/posters/{imdb_id}.jpg"
    except httpx.HTTPError:
        return None
    return None


def enrich_missing_posters(db: Session, limit: int = 3000) -> dict[str, int]:
    """Fetch missing posters and cache remote poster images locally on disk."""
    poster_dir = Path(get_settings().poster_dir).resolve()
    poster_dir.mkdir(parents=True, exist_ok=True)

    movies = db.scalars(
        select(Movie)
        .where(or_(Movie.poster_url.is_(None), Movie.poster_url.like("http%")))
        .order_by(Movie.id.desc())
        .limit(limit)
    ).all()
    if not movies:
        return {"checked": 0, "updated": 0}

    updated = 0
    batch_size = 50
    with httpx.Client(timeout=10, limits=httpx.Limits(max_connections=8)) as client:
        with ThreadPoolExecutor(max_workers=6) as pool:
            for i in range(0, len(movies), batch_size):
                batch = movies[i : i + batch_size]
                local_urls = list(
                    pool.map(
                        lambda m: _cache_poster_locally(m.imdb_id, m.poster_url, poster_dir, client),
                        batch,
                    )
                )
                now = datetime.now(timezone.utc)
                for movie, local_url in zip(batch, local_urls):
                    if local_url:
                        movie.poster_url = local_url
                        movie.metadata_updated_at = now
                        updated += 1
                db.commit()
    return {"checked": len(movies), "updated": updated}


def enrich_missing_directors(db: Session, limit: int = 3000) -> dict[str, int]:
    """Batch-fetch missing director names from Wikidata SPARQL in chunks of 100."""
    movies = db.scalars(
        select(Movie)
        .where(Movie.directors.is_(None), Movie.media_type.in_(["movie", "tv_movie", "short", "tv_series"]))
        .order_by(Movie.id.desc())
        .limit(limit)
    ).all()
    if not movies:
        return {"checked": 0, "updated": 0}

    updated = 0
    chunk_size = 100
    with httpx.Client(timeout=20) as client:
        for i in range(0, len(movies), chunk_size):
            batch = movies[i : i + chunk_size]
            found = fetch_directors_batch([m.imdb_id for m in batch], client=client)
            now = datetime.now(timezone.utc)
            for movie in batch:
                names = found.get(movie.imdb_id)
                if names:
                    movie.directors = ", ".join(names)
                    movie.metadata_updated_at = now
                    updated += 1
            db.commit()
    return {"checked": len(movies), "updated": updated}


def run_imdb_sync(
    db: Session,
    provider: IMDbProvider | None = None,
    sync_type: str = "ratings",
) -> SyncHistory:
    """Execute IMDb sync via provider and record SyncHistory safely."""
    provider = provider or PublicIMDbProvider()
    settings_row = db.scalar(select(AppSettings).where(AppSettings.id == 1))
    user_id = (
        extract_imdb_user_id(settings_row.imdb_user_id, settings_row.imdb_profile_url)
        if settings_row
        else None
    )

    history = SyncHistory(sync_type=sync_type, status="running", started_at=datetime.now(timezone.utc))
    db.add(history)
    db.commit()
    db.refresh(history)

    try:
        total_found = 0
        total_added = 0
        total_updated = 0
        total_removed = 0

        if sync_type in ("full", "ratings"):
            ratings = provider.fetch_ratings(user_id or "")
            total_found += len(ratings)
            a, u = apply_ratings_records(db, ratings, source="imdb")
            total_added += a
            total_updated += u

        run_watchlist = sync_type == "watchlist" or (
            sync_type == "full" and getattr(provider, "supports_watchlist", True)
        )
        if run_watchlist:
            watchlist = provider.fetch_watchlist(user_id or "")
            total_found += len(watchlist)
            a, u, r = apply_watchlist_records(db, watchlist, source="imdb", remove_missing=True)
            total_added += a
            total_updated += u
            total_removed += r

        now = datetime.now(timezone.utc)
        history.status = "completed"
        history.completed_at = now
        history.items_found = total_found
        history.items_added = total_added
        history.items_updated = total_updated
        history.items_removed = total_removed

        if settings_row:
            settings_row.last_successful_sync_at = now

        db.commit()
        db.refresh(history)
        return history
    except Exception as exc:
        db.rollback()
        history.status = "failed"
        history.completed_at = datetime.now(timezone.utc)
        history.error_message = str(exc)
        db.add(history)
        db.commit()
        db.refresh(history)
        logger.warning("IMDb sync failed: %s", exc)
        raise
