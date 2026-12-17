import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request

from .api.schemas import APIError
from .config import Settings

MIGRATIONS = tuple(
    Path(__file__).with_name("migrations") / name
    for name in (
        "001_sources.sql",
        "002_search.sql",
        "003_chat_handoffs.sql",
        "004_leads.sql",
        "005_evals_usage.sql",
        "006_follow_up_offers.sql",
    )
)


def connect(path: Path) -> sqlite3.Connection:
    # A request owns its connection. FastAPI may resume it on a different worker thread.
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def migrate(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if not 0 <= version <= len(MIGRATIONS):
            raise RuntimeError("This database requires a different version of CiteHandoff.")
        for migration in MIGRATIONS[version:]:
            db.executescript(migration.read_text(encoding="utf-8"))


def directory(path: Path) -> Path:
    return path.with_name(path.name + ".workspaces") / "directory.db"


def workspace(config: Settings, key: str) -> Settings:
    # The public widget ID only locates a database. Every protected operation
    # still verifies the complete token digest and role in that database.
    if re.fullmatch(r"[0-9a-f]{32}", key):
        path = directory(config.db_path).parent / f"{key}.db"
        if path.is_file():
            return replace(config, db_path=path, workspace_id=key)
    raise APIError(404, "workspace_not_found", "This workspace is unavailable.")


def settings(request: Request) -> Settings:
    root = request.app.state.settings
    path = request.url.path.rstrip("/")
    if path in ("/api/v1/sessions", "/api/v1/auth/signup"):
        return root
    if path == "/api/v1/conversations":
        key = request.headers.get("X-CiteHandoff-Workspace")
        return workspace(root, key) if key is not None else root
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and "." in token:
        return workspace(root, token.partition(".")[0])
    return root


Config = Annotated[Settings, Depends(settings)]


def connection(config: Config) -> Iterator[sqlite3.Connection]:
    with closing(connect(config.db_path)) as db:
        yield db


Database = Annotated[sqlite3.Connection, Depends(connection)]
