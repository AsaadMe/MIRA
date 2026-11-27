from datetime import datetime, timedelta, timezone
import logging
import signal
import time

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.logging import setup_logging
from app.models import AppSettings, BackgroundJob
from app.providers.imdb import extract_imdb_user_id
from app.queue import enqueue_tracked_job

setup_logging()
logger = logging.getLogger(__name__)

_running = True


def _handle_signal(signum, frame) -> None:
    global _running
    logger.info("Scheduler received signal %s, shutting down...", signum)
    _running = False


def check_and_enqueue_sync() -> None:
    db = SessionLocal()
    try:
        settings = db.scalar(select(AppSettings).where(AppSettings.id == 1))
        user_id = extract_imdb_user_id(settings.imdb_user_id, settings.imdb_profile_url) if settings else None
        if not settings or not settings.auto_sync_enabled or not user_id:
            return

        active_sync = db.scalar(
            select(BackgroundJob).where(
                BackgroundJob.job_type == "imdb_sync",
                BackgroundJob.status.in_(["queued", "started"]),
            )
        )
        if active_sync:
            return

        now = datetime.now(timezone.utc)
        recent_attempt = db.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.job_type == "imdb_sync",
                BackgroundJob.created_at >= now - timedelta(hours=1),
            )
            .order_by(BackgroundJob.created_at.desc())
        )
        if recent_attempt:
            return

        interval = timedelta(hours=settings.sync_interval_hours or 24)
        last_sync = settings.last_successful_sync_at
        if last_sync is not None and last_sync.tzinfo is None:
            last_sync = last_sync.replace(tzinfo=timezone.utc)
        if last_sync is None or (now - last_sync) >= interval:
            job = enqueue_tracked_job(
                db,
                job_type="imdb_sync",
                func_path="app.tasks.task_imdb_sync",
                sync_type="ratings",
                retry_on_failure=True,
            )
            logger.info("Scheduled automatic IMDb ratings sync job %s", job.id)
    except Exception:
        logger.exception("Scheduler check failed")
    finally:
        db.close()


def main() -> None:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    logger.info("Starting MIRA scheduler loop")
    while _running:
        check_and_enqueue_sync()
        for _ in range(60):
            if not _running:
                break
            time.sleep(1)


if __name__ == "__main__":
    main()
