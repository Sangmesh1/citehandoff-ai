import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 5 * 1024 * 1024


def utcnow() -> datetime:
    return datetime.now(UTC)


def timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(
        default_factory=lambda: Path(os.getenv("CITEHANDOFF_DB", BACKEND / "data/citehandoff.db"))
    )
    web_root: Path = BACKEND.parent / "frontend/out"
    session_lifetime: timedelta = timedelta(hours=8)
    now: Callable[[], datetime] = utcnow
