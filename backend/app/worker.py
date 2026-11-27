import logging

from rq import Worker

from app.core.logging import setup_logging
from app.queue import get_redis_connection

setup_logging()
logger = logging.getLogger(__name__)


def main() -> None:
    logger.info("Starting MIRA RQ worker on queue 'mira'")
    conn = get_redis_connection()
    worker = Worker(["mira"], connection=conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
