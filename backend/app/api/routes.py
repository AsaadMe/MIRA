import math
from pathlib import Path
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
import httpx
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.models import (
    AppSettings,
    BackgroundJob,
    Genre,
    MediaItem,
    SyncHistory,
    UserRating,
    WatchlistEntry,
)
from app.providers.imdb import search_imdb_catalog
from app.queue import enqueue_tracked_job
from app.schemas import (
    AnalyticsOverview,
    AppSettingsOut,
    AppSettingsUpdate,
    ExportRequest,
    GenreStat,
    IMDbSearchResult,
    JobAccepted,
    JobOut,
    LibraryCounts,
    MovieDetail,
    MovieSummary,
    PaginatedMovies,
    RatingBucket,
    SyncHistoryOut,
    TimelinePoint,
)
from app.services.analytics_service import get_cached_analytics, get_dashboard_payload
from app.services.import_export_service import safe_export_path, safe_upload_path
from app.services.sync_service import _cache_poster_locally

router = APIRouter(prefix="/api")


def _to_movie_summary(m: MediaItem) -> MovieSummary:
    return MovieSummary(
        id=m.id,
        imdb_id=m.imdb_id,
        title=m.title,
        release_year=m.release_year,
        media_type=m.media_type,
        runtime_minutes=m.runtime_minutes,
        imdb_rating=m.imdb_rating,
        poster_url=(
            m.poster_url
            if (m.poster_url and not m.poster_url.startswith("http"))
            else f"/api/posters/{m.imdb_id}.jpg"
        ),
        genres=[g.name for g in m.genres],
        user_rating=m.user_rating.rating if m.user_rating else None,
        rated_at=m.user_rating.rated_at if m.user_rating else None,
        in_watchlist=m.watchlist_entry is not None,
        watchlist_added_at=m.watchlist_entry.added_at if m.watchlist_entry else None,
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


@router.get("/movies", response_model=PaginatedMovies)
def list_movies(
    q: str | None = None,
    media_type: str | None = None,
    genre: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    min_rating: int | None = Query(default=None, ge=1, le=10),
    in_watchlist: bool | None = None,
    rated_only: bool | None = None,
    sort_by: str = Query(
        default="activity_date",
        pattern="^(activity_date|watchlist_added_at|title|release_year|user_rating|imdb_rating|rated_at|created_at|updated_at)$",
    ),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = (
        select(MediaItem)
        .outerjoin(UserRating, UserRating.media_item_id == MediaItem.id)
        .outerjoin(WatchlistEntry, WatchlistEntry.media_item_id == MediaItem.id)
        .options(
            selectinload(MediaItem.genres),
            selectinload(MediaItem.user_rating),
            selectinload(MediaItem.watchlist_entry),
        )
    )

    if q:
        term = q.strip()
        conditions = [MediaItem.title.ilike(f"%{term}%"), MediaItem.imdb_id.ilike(f"%{term}%")]
        if term.isdigit():
            conditions.append(MediaItem.release_year == int(term))
        stmt = stmt.where(or_(*conditions))

    if media_type:
        stmt = stmt.where(MediaItem.media_type == media_type)
    if genre:
        stmt = stmt.where(MediaItem.genres.any(Genre.name == genre))
    if year_min is not None:
        stmt = stmt.where(MediaItem.release_year >= year_min)
    if year_max is not None:
        stmt = stmt.where(MediaItem.release_year <= year_max)
    if min_rating is not None:
        stmt = stmt.where(UserRating.rating >= min_rating)
    if in_watchlist is True:
        stmt = stmt.where(WatchlistEntry.id.is_not(None))
    elif in_watchlist is False:
        stmt = stmt.where(WatchlistEntry.id.is_(None))
    if rated_only is True:
        stmt = stmt.where(UserRating.id.is_not(None))
    elif rated_only is False:
        stmt = stmt.where(UserRating.id.is_(None))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    sort_map = {
        "activity_date": func.coalesce(UserRating.rated_at, WatchlistEntry.added_at, MediaItem.created_at),
        "watchlist_added_at": WatchlistEntry.added_at,
        "title": MediaItem.title,
        "release_year": MediaItem.release_year,
        "user_rating": UserRating.rating,
        "imdb_rating": MediaItem.imdb_rating,
        "rated_at": UserRating.rated_at,
        "created_at": MediaItem.created_at,
        "updated_at": MediaItem.updated_at,
    }
    sort_col = sort_map[sort_by]
    order_expr = asc(sort_col).nulls_last() if sort_dir == "asc" else desc(sort_col).nulls_last()
    stmt = stmt.order_by(order_expr, MediaItem.id.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    items = db.scalars(stmt).all()
    total_pages = max(1, math.ceil(total / page_size))
    return PaginatedMovies(
        items=[_to_movie_summary(m) for m in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/movies/counts", response_model=LibraryCounts)
def get_library_counts(db: Session = Depends(get_db)):
    return LibraryCounts(
        all=db.scalar(select(func.count(MediaItem.id))) or 0,
        movies=db.scalar(select(func.count(MediaItem.id)).where(MediaItem.media_type == "movie")) or 0,
        tv_series=db.scalar(select(func.count(MediaItem.id)).where(MediaItem.media_type == "tv_series")) or 0,
        video_game=db.scalar(select(func.count(MediaItem.id)).where(MediaItem.media_type == "video_game")) or 0,
        rated=db.scalar(select(func.count(UserRating.id))) or 0,
        watchlist=db.scalar(select(func.count(WatchlistEntry.id))) or 0,
    )


@router.get("/movies/{movie_id}", response_model=MovieDetail)
def get_movie(movie_id: int, db: Session = Depends(get_db)):
    movie = db.get(MediaItem, movie_id)
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    summary = _to_movie_summary(movie)
    return MovieDetail(
        **summary.model_dump(),
        original_title=movie.original_title,
        release_date=movie.release_date,
        imdb_vote_count=movie.imdb_vote_count,
        plot=movie.plot,
        directors=[d.strip() for d in movie.directors.split(",") if d.strip()] if movie.directors else [],
        metadata_updated_at=movie.metadata_updated_at,
    )


@router.get("/genres", response_model=list[str])
def list_genres(db: Session = Depends(get_db)):
    return list(db.scalars(select(Genre.name).order_by(Genre.name.asc())).all())


@router.get("/imdb/search", response_model=list[IMDbSearchResult])
def imdb_search(q: str = Query(min_length=2, max_length=120)):
    return search_imdb_catalog(q, limit=10)


@router.post("/sync/imdb", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def trigger_imdb_sync(
    sync_type: str = Query(default="full", pattern="^(full|ratings|watchlist)$"),
    db: Session = Depends(get_db),
):
    active = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.job_type == "imdb_sync",
            BackgroundJob.status.in_(["queued", "started"]),
        )
    )
    if active:
        raise HTTPException(status_code=409, detail="An IMDb sync job is already queued or running.")
    job = enqueue_tracked_job(
        db,
        job_type="imdb_sync",
        func_path="app.tasks.task_imdb_sync",
        sync_type=sync_type,
        retry_on_failure=False,
    )
    return JobAccepted(job_id=job.id, status=job.status, message="IMDb sync queued.")


@router.post("/movies/enrich-posters", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def trigger_poster_enrichment(db: Session = Depends(get_db)):
    job = enqueue_tracked_job(
        db,
        job_type="poster_enrichment",
        func_path="app.tasks.task_enrich_posters",
    )
    return JobAccepted(job_id=job.id, status=job.status, message="Poster enrichment queued.")


@router.get("/sync/history", response_model=list[SyncHistoryOut])
def list_sync_history(limit: int = Query(default=25, ge=1, le=100), db: Session = Depends(get_db)):
    return list(db.scalars(select(SyncHistory).order_by(SyncHistory.id.desc()).limit(limit)).all())


async def _save_upload(file: UploadFile) -> str:
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    try:
        target = safe_upload_path(file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit."
        )
    target.write_bytes(data)
    return str(target)


@router.post("/import/csv", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
async def import_csv(
    file: UploadFile = File(...),
    dataset_type: str = Form(default="ratings"),
    mode: str = Form(default="merge"),
    confirm_replace: bool = Form(default=False),
    db: Session = Depends(get_db),
):
    if dataset_type not in ("ratings", "watchlist"):
        raise HTTPException(status_code=400, detail="dataset_type must be 'ratings' or 'watchlist'.")
    if mode not in ("merge", "replace"):
        raise HTTPException(status_code=400, detail="mode must be 'merge' or 'replace'.")
    if mode == "replace" and not confirm_replace:
        raise HTTPException(status_code=400, detail="Replace mode requires confirm_replace=true.")

    path = await _save_upload(file)
    job = enqueue_tracked_job(
        db,
        job_type="csv_import",
        func_path="app.tasks.task_csv_import",
        file_path=path,
        dataset_type=dataset_type,
        mode=mode,
    )
    return JobAccepted(job_id=job.id, status=job.status, message="CSV import queued.")


@router.post("/import/json", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
async def import_json(
    file: UploadFile = File(...),
    mode: str = Form(default="merge"),
    confirm_replace: bool = Form(default=False),
    db: Session = Depends(get_db),
):
    if mode not in ("merge", "replace"):
        raise HTTPException(status_code=400, detail="mode must be 'merge' or 'replace'.")
    if mode == "replace" and not confirm_replace:
        raise HTTPException(status_code=400, detail="Replace mode requires confirm_replace=true.")

    path = await _save_upload(file)
    job = enqueue_tracked_job(
        db,
        job_type="json_import",
        func_path="app.tasks.task_json_import",
        file_path=path,
        mode=mode,
    )
    return JobAccepted(job_id=job.id, status=job.status, message="JSON import queued.")


@router.post("/export/csv", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def export_csv(body: ExportRequest, db: Session = Depends(get_db)):
    job = enqueue_tracked_job(
        db,
        job_type="csv_export",
        func_path="app.tasks.task_csv_export",
        dataset=body.dataset,
    )
    return JobAccepted(job_id=job.id, status=job.status, message="CSV export queued.")


@router.post("/export/json", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def export_json(body: ExportRequest, db: Session = Depends(get_db)):
    job = enqueue_tracked_job(
        db,
        job_type="json_export",
        func_path="app.tasks.task_json_export",
        dataset=body.dataset,
    )
    return JobAccepted(job_id=job.id, status=job.status, message="JSON export queued.")


@router.get("/export/{job_id}/download")
def download_export(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.get(BackgroundJob, job_id)
    if not job or job.status != "completed" or not job.result_summary:
        raise HTTPException(status_code=404, detail="Export file not ready or job not found.")
    filename = job.result_summary.get("filename")
    if not filename:
        raise HTTPException(status_code=404, detail="Export filename missing.")
    path = safe_export_path(filename)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Export file no longer exists on disk.")
    return FileResponse(path=path, filename=filename)


@router.get("/posters/{filename}")
def get_poster(filename: str, db: Session = Depends(get_db)):
    if not re.match(r"^tt\d{5,12}\.jpg$", filename):
        raise HTTPException(status_code=400, detail="Invalid poster filename.")
    poster_dir = Path(get_settings().poster_dir).resolve()
    poster_dir.mkdir(parents=True, exist_ok=True)
    path = (poster_dir / filename).resolve()
    if not str(path).startswith(str(poster_dir)):
        raise HTTPException(status_code=400, detail="Invalid poster path.")

    if not path.exists():
        imdb_id = filename[:-4]
        item = db.scalar(select(MediaItem).where(MediaItem.imdb_id == imdb_id))
        remote_url = item.poster_url if (item and item.poster_url and item.poster_url.startswith("http")) else None
        with httpx.Client(timeout=8) as client:
            local_url = _cache_poster_locally(imdb_id, remote_url, poster_dir, client)
        if local_url and item:
            item.poster_url = local_url
            db.commit()

    if not path.exists():
        raise HTTPException(status_code=404, detail="Poster not found.")
    return FileResponse(
        path=path,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)):
    return list(
        db.scalars(select(BackgroundJob).order_by(BackgroundJob.created_at.desc()).limit(limit)).all()
    )


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.get(BackgroundJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/settings", response_model=AppSettingsOut)
def get_app_settings(db: Session = Depends(get_db)):
    row = db.scalar(select(AppSettings).where(AppSettings.id == 1))
    if not row:
        row = AppSettings(id=1)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.put("/settings", response_model=AppSettingsOut)
def update_app_settings(body: AppSettingsUpdate, db: Session = Depends(get_db)):
    row = db.scalar(select(AppSettings).where(AppSettings.id == 1))
    if not row:
        row = AppSettings(id=1)
        db.add(row)
    row.imdb_user_id = body.imdb_user_id
    row.imdb_profile_url = body.imdb_profile_url
    row.auto_sync_enabled = body.auto_sync_enabled
    row.sync_interval_hours = body.sync_interval_hours
    db.commit()
    db.refresh(row)
    return row


@router.get("/analytics/overview", response_model=AnalyticsOverview)
def analytics_overview(db: Session = Depends(get_db)):
    return get_cached_analytics(db)["overview"]


@router.get("/analytics/ratings", response_model=list[RatingBucket])
def analytics_ratings(db: Session = Depends(get_db)):
    return get_cached_analytics(db)["ratings"]


@router.get("/analytics/genres", response_model=list[GenreStat])
def analytics_genres(db: Session = Depends(get_db)):
    return get_cached_analytics(db)["genres"]


@router.get("/analytics/timeline", response_model=list[TimelinePoint])
def analytics_timeline(db: Session = Depends(get_db)):
    return get_cached_analytics(db)["timeline"]


@router.get("/analytics/insights")
def analytics_insights(db: Session = Depends(get_db)):
    return get_cached_analytics(db)["insights"]


@router.get("/analytics/dashboard")
def analytics_dashboard(
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
):
    return get_dashboard_payload(db, year=year)


@router.post("/analytics/refresh", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def refresh_analytics(db: Session = Depends(get_db)):
    active = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.job_type == "analytics_refresh",
            BackgroundJob.status.in_(["queued", "started"]),
        )
    )
    if active:
        return JobAccepted(job_id=active.id, status=active.status, message="Analytics refresh already in progress.")
    job = enqueue_tracked_job(
        db,
        job_type="analytics_refresh",
        func_path="app.tasks.task_refresh_analytics",
    )
    return JobAccepted(job_id=job.id, status=job.status, message="Analytics refresh queued.")
