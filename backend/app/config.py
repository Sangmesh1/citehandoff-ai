import json
import os
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

BACKEND = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 5 * 1024 * 1024
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WeeklyHours = dict[str, tuple[tuple[int, int], ...]]


def business_hours() -> WeeklyHours:
    raw = os.getenv("CITEHANDOFF_BUSINESS_HOURS")
    schedule = json.loads(raw) if raw is not None else {day: ["09:00-17:00"] for day in WEEK[:5]}
    if not isinstance(schedule, dict) or schedule.keys() - set(WEEK):
        raise ValueError("Use weekday keys mon through sun for business hours.")
    hours = {}
    for day, ranges in schedule.items():
        if not isinstance(ranges, list):
            raise TypeError("Each day needs a list of opening intervals.")
        intervals = []
        for interval in ranges:
            if not isinstance(interval, str) or not re.fullmatch(
                r"(?:[01]\d|2[0-3]):[0-5]\d-(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)", interval
            ):
                raise ValueError("Use 24-hour intervals such as 09:00-17:00.")
            start, end = (int(t[:2]) * 60 + int(t[3:]) for t in interval.split("-"))
            if start >= end:
                raise ValueError("Split overnight hours at midnight.")
            intervals.append((start, end))
        hours[day] = tuple(intervals)
    return hours


def preview_secret() -> bytes:
    secret = os.getenv("CITEHANDOFF_PREVIEW_SECRET")
    if secret is None:
        return secrets.token_bytes(32)
    if len(secret.encode()) < 32:
        raise ValueError("CITEHANDOFF_PREVIEW_SECRET must be at least 32 bytes.")
    return secret.encode()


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
    workspace_id: str | None = None
    web_root: Path = BACKEND.parent / "frontend/out"
    session_lifetime: timedelta = timedelta(hours=8)
    visitor_lifetime: timedelta = timedelta(hours=1)
    business_timezone: ZoneInfo = field(
        default_factory=lambda: ZoneInfo(os.getenv("CITEHANDOFF_BUSINESS_TIMEZONE", "UTC"))
    )
    business_hours: WeeklyHours = field(default_factory=business_hours)
    preview_secret: bytes = field(default_factory=preview_secret, repr=False)
    widget_origins: tuple[str, ...] = field(default_factory=widget_origins)
    # The optional llama.cpp selector is loopback-only.
    chat_model_port: int | None = field(
        default_factory=lambda: int(os.getenv("CITEHANDOFF_QWEN_PORT", "0")) or None
    )
    now: Callable[[], datetime] = utcnow
