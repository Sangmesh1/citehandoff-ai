"""Provision isolated business databases without opening registration on an existing business."""

import sqlite3
from contextlib import closing
from uuid import uuid4

from .api.schemas import APIError, BusinessSession, Login, Role, Session, Signup
from .auth import issue_session, login, passwords
from .config import Settings, timestamp
from .db import connect, directory, migrate, workspace


def initialize(config: Settings) -> list[Settings]:
    """Keep the account directory separate from the versioned business schema."""
    index = directory(config.db_path)
    index.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(index)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS businesses (
                id TEXT PRIMARY KEY NOT NULL,
                region TEXT NOT NULL,
                plan TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS accounts (
                username TEXT PRIMARY KEY NOT NULL COLLATE NOCASE,
                email TEXT UNIQUE COLLATE NOCASE,
                business_id TEXT NOT NULL REFERENCES businesses(id)
            );
            CREATE TABLE IF NOT EXISTS staff_profiles (
                workspace_id TEXT NOT NULL,
                staff_id TEXT NOT NULL,
                display_name TEXT NOT NULL CHECK(length(display_name) BETWEEN 1 AND 100),
                PRIMARY KEY (workspace_id, staff_id)
            );
            CREATE TABLE IF NOT EXISTS deletion_requests (
                id TEXT PRIMARY KEY NOT NULL,
                workspace_id TEXT NOT NULL,
                requested_by TEXT NOT NULL,
                requested_at TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending','cancelled','completed'))
            );
            CREATE UNIQUE INDEX IF NOT EXISTS pending_workspace_deletion
                ON deletion_requests(workspace_id) WHERE status = 'pending';
        """)
        keys = db.execute("SELECT id FROM businesses WHERE id != 'default'").fetchall()
    return [workspace(config, key[0]) for key in keys if (index.parent / f"{key[0]}.db").is_file()]


def _duplicate() -> APIError:
    return APIError(409, "account_exists", "That username or email is already registered.")


def registered(config: Settings, name: str) -> sqlite3.Row | None:
    with closing(connect(directory(config.db_path))) as db:
        return db.execute(
            """SELECT username,business_id,region,plan FROM accounts
               JOIN businesses ON businesses.id = accounts.business_id
               WHERE username=? OR email=?""",
            (name, name),
        ).fetchone()


def sign_in(account: Login, root: sqlite3.Connection, config: Settings) -> Session:
    record = registered(config, account.username)
    if record is None:
        session = login(account, root, config)
        key = "default"
    else:
        key = record["business_id"]
        scoped = workspace(config, key)
        with closing(connect(scoped.db_path)) as db:
            session = login(account.model_copy(update={"username": record["username"]}), db, scoped)
        session = BusinessSession(
            **session.model_dump(),
            username=record["username"],
            workspace_id=key,
            region=record["region"],
            plan=record["plan"],
        )
    with closing(connect(directory(config.db_path))) as index:
        profile = index.execute(
            "SELECT display_name FROM staff_profiles WHERE workspace_id=? AND staff_id=?",
            (key, session.staff_id),
        ).fetchone()
    if profile:
        session.display_name = profile["display_name"]
    return session


def _insert(
    db: sqlite3.Connection,
    config: Settings,
    username: str,
    password_hash: str,
    role: Role,
    email: str | None = None,
) -> str:
    # An attached SQLite transaction covers the directory entry, staff and session.
    staff_id = uuid4().hex
    db.execute(
        "INSERT INTO registry.accounts(username,email,business_id) VALUES(?,?,?)",
        (username, email, config.workspace_id),
    )
    db.execute(
        "INSERT INTO staff(id,username,password_hash,role,created_at) VALUES(?,?,?,?,?)",
        (staff_id, username, password_hash, role, timestamp(config.now())),
    )
    return staff_id


def signup(data: Signup, root: sqlite3.Connection, config: Settings) -> BusinessSession:
    if root.execute(
        "SELECT 1 FROM staff WHERE username IN (?,?)", (data.username, data.email)
    ).fetchone():
        raise _duplicate()
    key = uuid4().hex
    index = directory(config.db_path)
    path = index.parent / f"{key}.db"
    hashed = passwords.hash(data.password)
    path.touch(exist_ok=False)
    committed = False
    try:
        migrate(path)
        scoped = workspace(config, key)
        with closing(connect(path)) as db, db:
            db.execute("ATTACH DATABASE ? AS registry", (str(index),))
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO registry.businesses VALUES(?,?,?)", (key, data.region, data.plan)
            )
            staff_id = _insert(db, scoped, data.username, hashed, "admin", data.email)
            session = issue_session(db, scoped, staff_id, "admin")
            result = BusinessSession(
                **session.model_dump(),
                username=data.username,
                workspace_id=key,
                region=data.region,
                plan=data.plan,
            )
        committed = True
        return result
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode in (
            sqlite3.SQLITE_CONSTRAINT_UNIQUE,
            sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY,
        ):
            raise _duplicate() from exc
        raise
    finally:
        if not committed:
            path.unlink(missing_ok=True)


def provision(config: Settings, key: str, account: Login, role: Role) -> None:
    """Local CLI only. A public signup cannot join another workspace."""
    scoped = workspace(config, key)
    if len(account.password.strip()) < 12 or "@" in account.username:
        raise ValueError("Use a username without @ and a password of at least 12 characters.")
    with closing(connect(config.db_path)) as root:
        if root.execute("SELECT 1 FROM staff WHERE username=?", (account.username,)).fetchone():
            raise _duplicate()
    with closing(connect(scoped.db_path)) as db, db:
        db.execute("ATTACH DATABASE ? AS registry", (str(directory(config.db_path)),))
        _insert(db, scoped, account.username, passwords.hash(account.password), role)
