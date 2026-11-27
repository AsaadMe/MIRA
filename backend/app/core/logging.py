from contextvars import ContextVar
import logging
import sys

from app.core.config import get_settings

job_id_ctx: ContextVar[str] = ContextVar("job_id", default="-")


class ContextFormatter(logging.Formatter):
    """Structured single-line formatter with service name and job_id."""

    def __init__(self, service_name: str) -> None:
        super().__init__(
            fmt="%(asctime)s | %(levelname)s | service=%(service)s | job_id=%(job_id)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%SZ",
        )
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        record.service = self.service_name
        record.job_id = job_id_ctx.get()
        return super().format(record)


def setup_logging() -> None:
    settings = get_settings()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(ContextFormatter(settings.service_name))

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())
