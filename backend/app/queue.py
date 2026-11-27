import uuid
from redis import Redis
from rq import Queue, Retry
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import BackgroundJob


def get_redis_connection() -> Redis:
    return Redis.from_url(get_settings().redis_url)


def get_queue() -> Queue:
    return Queue("mira", connection=get_redis_connection())


def enqueue_tracked_job(
    db: Session,
    job_type: str,
    func_path: str,
    *args,
    retry_on_failure: bool = False,
    job_timeout: int = 900,
    **kwargs,
) -> BackgroundJob:
    """Create a persistent BackgroundJob row in PostgreSQL and enqueue it to RQ."""
    job_row = BackgroundJob(id=uuid.uuid4(), job_type=job_type, status="queued")
    db.add(job_row)
    db.commit()
    db.refresh(job_row)

    q = get_queue()
    retry = Retry(max=3, interval=[10, 30, 90]) if retry_on_failure else None
    rq_job = q.enqueue(
        func_path,
        str(job_row.id),
        *args,
        job_timeout=job_timeout,
        retry=retry,
        **kwargs,
    )
    job_row.rq_job_id = rq_job.id
    db.commit()
    db.refresh(job_row)
    return job_row
