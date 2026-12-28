"""Injectable clock (idle-session-timeout/D2). Production uses UTC wall time; tests pass a fake."""

from collections.abc import Callable
from datetime import UTC, datetime

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)
