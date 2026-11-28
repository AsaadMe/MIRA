from datetime import datetime, timezone
import logging
from pathlib import Path
import uuid

from app.core.database import SessionLocal
from app.core.logging import job_id_ctx
from app.models import AnalyticsSnapshot, BackgroundJob
from app.queue import enqueue_tracked_job
from app.services.analytics_service import refresh_analytics_cache
from app.services.import_export_service import (
    export_csv_file,
    export_json_file,
    import_csv_data,
    import_json_backup,
)
from app.services.sync_service import enrich_missing_directors, enrich_missing_posters, run_imdb_sync

logger = logging.getLogger(__name__)


def _mark_started(db, job_uuid: uuid.UUID) -> BackgroundJob | None:
    job = db.get(BackgroundJob, job_uuid)
    if job:
        job.status = "started"
        job.started_at = datetime.now(timezone.utc)
        db.commit()
    return job


def _mark_completed(db, job: BackgroundJob | None, summary: dict) -> None:
    if job:
        job.status = "completed"
        job.result_summary = summary
        job.completed_at = datetime.now(timezone.utc)
        db.commit()


def _mark_failed(db, job: BackgroundJob | None, exc: Exception) -> None:
    if job:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()


def task_imdb_sync(job_id: str, sync_type: str = "full") -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        logger.info("Starting IMDb sync (type=%s)", sync_type)
        history = run_imdb_sync(db, sync_type=sync_type)
        if (
            history.items_added > 0
            or history.items_updated > 0
            or history.items_removed > 0
            or db.get(AnalyticsSnapshot, 1) is None
        ):
            refresh_analytics_cache(db)
        if history.items_added > 0:
            enqueue_tracked_job(
                db,
                job_type="director_enrichment",
                func_path="app.tasks.task_enrich_directors",
            )
        summary = {
            "sync_history_id": history.id,
            "items_found": history.items_found,
            "items_added": history.items_added,
            "items_updated": history.items_updated,
            "items_removed": history.items_removed,
        }
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("IMDb sync task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_csv_import(job_id: str, file_path: str, dataset_type: str, mode: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        content = Path(file_path).read_text(encoding="utf-8-sig")
        summary = import_csv_data(db, content, dataset_type=dataset_type, mode=mode)
        refresh_analytics_cache(db)
        enqueue_tracked_job(
            db,
            job_type="director_enrichment",
            func_path="app.tasks.task_enrich_directors",
        )
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("CSV import task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_json_import(job_id: str, file_path: str, mode: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        content = Path(file_path).read_text(encoding="utf-8")
        summary = import_json_backup(db, content, mode=mode)
        refresh_analytics_cache(db)
        enqueue_tracked_job(
            db,
            job_type="director_enrichment",
            func_path="app.tasks.task_enrich_directors",
        )
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("JSON import task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_enrich_directors(job_id: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        directors_res = enrich_missing_directors(db, limit=3000)
        refresh_analytics_cache(db)
        summary = {"directors": directors_res}
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("Director enrichment task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_enrich_posters(job_id: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        posters_res = enrich_missing_posters(db, limit=3000)
        directors_res = enrich_missing_directors(db, limit=3000)
        refresh_analytics_cache(db)
        summary = {"posters": posters_res, "directors": directors_res}
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("Poster enrichment task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_refresh_analytics(job_id: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        snapshot = refresh_analytics_cache(db)
        summary = {
            "computed_at": snapshot["computed_at"],
            "total_titles": snapshot["overview"]["total_titles"],
            "total_rated": snapshot["overview"]["total_rated"],
        }
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("Analytics refresh task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_csv_export(job_id: str, dataset: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        filename = export_csv_file(db, dataset=dataset, job_id=job_id)
        summary = {"filename": filename, "dataset": dataset}
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("CSV export task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)


def task_json_export(job_id: str, dataset: str) -> dict:
    token = job_id_ctx.set(job_id)
    db = SessionLocal()
    job = None
    try:
        job = _mark_started(db, uuid.UUID(job_id))
        filename = export_json_file(db, dataset=dataset, job_id=job_id)
        summary = {"filename": filename, "dataset": dataset}
        _mark_completed(db, job, summary)
        return summary
    except Exception as exc:
        logger.exception("JSON export task failed")
        _mark_failed(db, job, exc)
        raise
    finally:
        db.close()
        job_id_ctx.reset(token)
