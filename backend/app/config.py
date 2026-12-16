import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

BACKEND = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 5 * 1024 * 1024


def utcnow() -> datetime:
    return datetime.now(UTC)


def timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def widget_origins() -> tuple[str, ...]:
    origins = []
    for raw in os.getenv("CITEHANDOFF_WIDGET_ORIGINS", "").split(","):
        origin = raw.strip().rstrip("/")
        if not origin:
            continue
        url = urlsplit(origin)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or any(c in origin for c in " ;*'\t\n\r")
            or url.path
            or url.query
            or url.fragment
        ):
            raise ValueError("Each widget origin must be a complete HTTP(S) origin.")
        origins.append(origin)
    return tuple(origins)


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(
        default_factory=lambda: Path(os.getenv("CITEHANDOFF_DB", BACKEND / "data/citehandoff.db"))
    )
    web_root: Path = BACKEND.parent / "frontend/out"
    session_lifetime: timedelta = timedelta(hours=8)
    visitor_lifetime: timedelta = timedelta(hours=1)
    widget_origins: tuple[str, ...] = field(default_factory=widget_origins)
    # The optional llama.cpp selector is loopback-only.
    chat_model_port: int | None = field(
        default_factory=lambda: int(os.getenv("CITEHANDOFF_QWEN_PORT", "0")) or None
    )
    now: Callable[[], datetime] = utcnow
