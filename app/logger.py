import logging

from app.config import settings


def setup_logging() -> None:
    """Configure log level and format for the whole process."""
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
