"""Injectable clock (S3, ADR-0002). Production uses UTC wall time; tests pass a fake."""

from collections.abc import Callable
from datetime import UTC, datetime

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)
