import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AppSettings, MediaItem, SyncHistory, UserRating, WatchlistEntry
from app.providers.imdb import NormalizedTitleRecord, parse_mira_json, parse_imdb_csv
from app.services.sync_service import apply_ratings_records, apply_watchlist_records, upsert_media_item


def safe_upload_path(filename: str) -> Path:
    settings = get_settings()
    upload_dir = Path(settings.upload_dir).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower()
    if ext not in (".csv", ".json"):
        raise ValueError("Unsupported file extension. Only .csv and .json are allowed.")
    target = (upload_dir / f"{uuid.uuid4()}{ext}").resolve()
    if not str(target).startswith(str(upload_dir)):
        raise ValueError("Invalid upload path.")
    return target


def safe_export_path(filename: str) -> Path:
    settings = get_settings()
    export_dir = Path(settings.export_dir).resolve()
    export_dir.mkdir(parents=True, exist_ok=True)
    clean_name = Path(filename).name
    target = (export_dir / clean_name).resolve()
    if not str(target).startswith(str(export_dir)):
        raise ValueError("Invalid export path.")
    return target


def import_csv_data(
    db: Session,
    content: str,
    dataset_type: str = "ratings",
    mode: str = "merge",
) -> dict:
    records, errors = parse_imdb_csv(content, dataset_type=dataset_type)

    if mode == "replace":
        if dataset_type == "ratings":
            db.execute(delete(UserRating))
        elif dataset_type == "watchlist":
            db.execute(delete(WatchlistEntry))

    if dataset_type == "watchlist":
        added, updated, removed = apply_watchlist_records(
            db, records, source="csv_import", remove_missing=(mode == "replace")
        )
    else:
        added, updated = apply_ratings_records(db, records, source="csv_import")
        removed = 0

    db.commit()
    return {
        "dataset_type": dataset_type,
        "mode": mode,
        "parsed": len(records),
        "added": added,
        "updated": updated,
        "removed": removed,
        "errors": errors[:20],
    }


def import_json_backup(db: Session, content: str, mode: str = "merge") -> dict:
    payload = parse_mira_json(content)
    items_data = payload.get("media_items") if "media_items" in payload else payload.get("movies", [])

    if mode == "replace":
        db.execute(delete(WatchlistEntry))
        db.execute(delete(UserRating))

    added = 0
    updated = 0
    for item in items_data:
        rec = NormalizedTitleRecord(
            imdb_id=item["imdb_id"],
            title=item["title"],
            release_year=item.get("release_year"),
            media_type=item.get("media_type", "movie"),
            runtime_minutes=item.get("runtime_minutes"),
            imdb_rating=item.get("imdb_rating"),
            imdb_vote_count=item.get("imdb_vote_count"),
            genres=item.get("genres", []),
            directors=item.get("directors", []),
            poster_url=item.get("poster_url"),
            plot=item.get("plot"),
            user_rating=item.get("user_rating"),
            rated_at=datetime.fromisoformat(item["rated_at"]) if item.get("rated_at") else None,
            added_at=datetime.fromisoformat(item["watchlist_added_at"])
            if item.get("watchlist_added_at")
            else None,
        )
        item_row, created = upsert_media_item(db, rec)
        if created:
            added += 1
        else:
            updated += 1

        if rec.user_rating is not None:
            existing_r = db.scalar(select(UserRating).where(UserRating.media_item_id == item_row.id))
            if existing_r is None:
                db.add(UserRating(media_item_id=item_row.id, rating=rec.user_rating, rated_at=rec.rated_at, source="json_import"))
            else:
                existing_r.rating = rec.user_rating
                existing_r.rated_at = rec.rated_at

        if item.get("in_watchlist"):
            existing_w = db.scalar(select(WatchlistEntry).where(WatchlistEntry.media_item_id == item_row.id))
            if existing_w is None:
                db.add(
                    WatchlistEntry(
                        media_item_id=item_row.id,
                        added_at=rec.added_at or datetime.now(timezone.utc),
                        source="json_import",
                    )
                )

    db.commit()
    return {"mode": mode, "processed": len(items_data), "added": added, "updated": updated}


def export_csv_file(db: Session, dataset: str, job_id: str) -> str:
    stmt = select(MediaItem).order_by(MediaItem.title.asc())
    movies = db.scalars(stmt).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "imdb_id",
            "title",
            "release_year",
            "media_type",
            "genres",
            "runtime_minutes",
            "imdb_rating",
            "user_rating",
            "rated_at",
            "in_watchlist",
            "watchlist_added_at",
            "poster_url",
        ]
    )

    count = 0
    for m in movies:
        if dataset == "ratings" and m.user_rating is None:
            continue
        if dataset == "watchlist" and m.watchlist_entry is None:
            continue
        writer.writerow(
            [
                m.imdb_id,
                m.title,
                m.release_year or "",
                m.media_type,
                ", ".join(g.name for g in m.genres),
                m.runtime_minutes or "",
                m.imdb_rating or "",
                m.user_rating.rating if m.user_rating else "",
                m.user_rating.rated_at.isoformat() if m.user_rating and m.user_rating.rated_at else "",
                "true" if m.watchlist_entry else "false",
                m.watchlist_entry.added_at.isoformat()
                if m.watchlist_entry and m.watchlist_entry.added_at
                else "",
                m.poster_url or "",
            ]
        )
        count += 1

    filename = f"mira_{dataset}_{job_id}.csv"
    path = safe_export_path(filename)
    path.write_text(buf.getvalue(), encoding="utf-8")
    return filename


def export_json_file(db: Session, dataset: str, job_id: str) -> str:
    movies = db.scalars(select(MediaItem).order_by(MediaItem.title.asc())).all()
    items = []
    for m in movies:
        if dataset == "ratings" and m.user_rating is None:
            continue
        if dataset == "watchlist" and m.watchlist_entry is None:
            continue
        items.append(
            {
                "imdb_id": m.imdb_id,
                "title": m.title,
                "release_year": m.release_year,
                "media_type": m.media_type,
                "genres": [g.name for g in m.genres],
                "directors": [d.strip() for d in m.directors.split(",") if d.strip()] if m.directors else [],
                "runtime_minutes": m.runtime_minutes,
                "imdb_rating": m.imdb_rating,
                "imdb_vote_count": m.imdb_vote_count,
                "poster_url": m.poster_url,
                "plot": m.plot,
                "user_rating": m.user_rating.rating if m.user_rating else None,
                "rated_at": m.user_rating.rated_at.isoformat()
                if m.user_rating and m.user_rating.rated_at
                else None,
                "in_watchlist": m.watchlist_entry is not None,
                "watchlist_added_at": m.watchlist_entry.added_at.isoformat()
                if m.watchlist_entry and m.watchlist_entry.added_at
                else None,
            }
        )

    payload: dict = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset,
        "media_items": items,
    }

    if dataset == "backup":
        settings_row = db.scalar(select(AppSettings).where(AppSettings.id == 1))
        if settings_row:
            payload["settings"] = {
                "imdb_user_id": settings_row.imdb_user_id,
                "imdb_profile_url": settings_row.imdb_profile_url,
                "auto_sync_enabled": settings_row.auto_sync_enabled,
                "sync_interval_hours": settings_row.sync_interval_hours,
            }
        syncs = db.scalars(select(SyncHistory).order_by(SyncHistory.id.desc()).limit(50)).all()
        payload["sync_history_count"] = len(syncs)

    filename = f"mira_{dataset}_{job_id}.json"
    path = safe_export_path(filename)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return filename
