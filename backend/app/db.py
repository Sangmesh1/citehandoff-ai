import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request

from .config import Settings

MIGRATION = Path(__file__).with_name("migrations") / "001_sources.sql"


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
        if version == 0:
            db.executescript(MIGRATION.read_text(encoding="utf-8"))
        elif version != 1:
            raise RuntimeError("This database requires a different version of CiteHandoff.")


def settings(request: Request) -> Settings:
    return request.app.state.settings


Config = Annotated[Settings, Depends(settings)]


def connection(config: Config) -> Iterator[sqlite3.Connection]:
    with closing(connect(config.db_path)) as db:
        yield db


Database = Annotated[sqlite3.Connection, Depends(connection)]
