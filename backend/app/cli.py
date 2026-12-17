"""Local schema, staff and search setup."""

import argparse
import os
import sqlite3
from contextlib import closing
from getpass import getpass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from . import accounts
from .api.schemas import APIError, Login
from .auth import create_staff
from .config import Settings
from .db import MIGRATIONS, connect, migrate


def _cipher() -> Fernet:
    key = os.getenv("CITEHANDOFF_BACKUP_KEY")
    if not key:
        raise ValueError("Set CITEHANDOFF_BACKUP_KEY to a Fernet key.")
    return Fernet(key)


def _validate(db: sqlite3.Connection) -> None:
    # Version 5 has the same columns as 6 and a stricter turn constraint.
    # Keep existing snapshots recoverable. Startup migrates the restored copy.
    if (
        db.execute("PRAGMA user_version").fetchone()[0] not in (5, len(MIGRATIONS))
        or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
        or db.execute("PRAGMA foreign_key_check").fetchone() is not None
    ):
        raise ValueError("Snapshot integrity, schema version or foreign keys failed verification.")
    db.execute("SELECT proposed_tool FROM turns LIMIT 0")
    for table in ("source_versions", "citations", "leads", "eval_runs", "usage_events"):
        db.execute(f"SELECT 1 FROM {table} LIMIT 0")


def _write_new(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        path.unlink(missing_ok=True)
        raise


def backup(database: Path, destination: Path) -> None:
    cipher = _cipher()
    # SQLite's online backup includes committed WAL changes. Encrypt before writing to disk.
    with (
        closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as live,
        closing(sqlite3.connect(":memory:")) as snapshot,
    ):
        live.backup(snapshot)
        _validate(snapshot)
        _write_new(destination, cipher.encrypt(snapshot.serialize()))


def restore(source: Path, database: Path) -> None:
    if any(Path(str(database) + suffix).exists() for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Restore requires an unused database path.")
    data = _cipher().decrypt(source.read_bytes())
    # A snapshot taken in WAL mode needs a file-backed SQLite connection.
    # The online backup already includes committed pages, so validation needs no sidecars.
    _write_new(database, data)
    try:
        uri = database.resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as restored:
            _validate(restored)
    except (ValueError, OSError, sqlite3.Error):
        database.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage the CiteHandoff staff database.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("prepare-search")
    commands.add_parser("backup").add_argument("snapshot", type=Path)
    restore_parser = commands.add_parser("restore")
    restore_parser.add_argument("snapshot", type=Path)
    restore_parser.add_argument("destination", type=Path)
    provision = commands.add_parser("create-staff")
    provision.add_argument("username")
    provision.add_argument("--role", choices=["admin", "operator"], required=True)
    provision.add_argument("--workspace", help="Public ID of a registered business")
    args = parser.parse_args()
    if args.command == "prepare-search":
        from .retrieval.vectors import prepare_model

        prepare_model()
        print("MiniLM files verified. Search can run offline.")
        return
    if args.command in ("backup", "restore"):
        try:
            if args.command == "backup":
                backup(Settings().db_path, args.snapshot)
                print("Encrypted backup verified and saved.")
            else:
                restore(args.snapshot, args.destination)
                print("Snapshot verified and restored to a new database.")
        except (ValueError, InvalidToken, OSError, sqlite3.Error) as exc:
            parser.error(str(exc) or "Snapshot authentication failed. Check the file and key.")
        return
    config = Settings()
    path = config.db_path
    migrate(path)
    if args.command == "migrate":
        print("Database is up to date.")
        return

    password = getpass("Password (at least 12 characters): ")
    if password != getpass("Repeat password: "):
        parser.error("Passwords do not match.")
    with closing(connect(path)) as db:
        try:
            accounts.initialize(config)
            account = Login(username=args.username, password=password)
            if args.workspace:
                accounts.provision(config, args.workspace, account, args.role)
            elif accounts.registered(config, account.username):
                parser.error("That username is already in use.")
            else:
                create_staff(db, args.username, password, args.role)
        except APIError as exc:
            parser.error(exc.message)
        except sqlite3.IntegrityError:
            parser.error("That username is already in use.")
        except ValueError:
            parser.error(
                "Use a nonblank username up to 100 characters and a 12–1024 character password."
            )
    print(f"Created {args.role} account.")


if __name__ == "__main__":
    main()
