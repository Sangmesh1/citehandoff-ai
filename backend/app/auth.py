import hashlib
import secrets
import sqlite3
from dataclasses import dataclass
from typing import Annotated
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .api.schemas import APIError, Login, Role, Session
from .config import Settings, timestamp, utcnow
from .db import Config, Database

passwords = PasswordHasher()
# Unknown accounts take the same password verification path.
_dummy_hash = passwords.hash(secrets.token_urlsafe())
bearer = HTTPBearer(auto_error=False)


def create_staff(db: sqlite3.Connection, username: str, password: str, role: Role) -> str:
    account = Login(username=username, password=password)
    if len(password) < 12 or not password.strip():
        raise ValueError("Use a password of at least 12 characters.")
    staff_id = uuid4().hex
    with db:
        db.execute(
            "INSERT INTO staff (id, username, password_hash, role, created_at) VALUES (?,?,?,?,?)",
            (staff_id, account.username, passwords.hash(password), role, timestamp(utcnow())),
        )
    return staff_id


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(account: Login, db: sqlite3.Connection, config: Settings) -> Session:
    row = db.execute(
        "SELECT id, password_hash, role FROM staff WHERE username = ? AND active = 1",
        (account.username,),
    ).fetchone()
    try:
        passwords.verify(row["password_hash"] if row else _dummy_hash, account.password)
    except VerificationError:
        row = None
    if row is None:
        raise APIError(401, "invalid_credentials", "Check your username and password.")
    with db:
        return issue_session(db, config, row["id"], row["role"])


def issue_session(db: sqlite3.Connection, config: Settings, staff_id: str, role: Role) -> Session:
    """Caller owns the transaction, including account creation on signup."""
    now = config.now()
    token = secrets.token_urlsafe(32)
    if config.workspace_id:
        token = f"{config.workspace_id}.{token}"
    expires_at = timestamp(now + config.session_lifetime)
    db.execute("DELETE FROM staff_sessions WHERE expires_at <= ?", (timestamp(now),))
    db.execute(
        "INSERT INTO staff_sessions (token_hash, staff_id, expires_at) VALUES (?,?,?)",
        (token_digest(token), staff_id, expires_at),
    )
    return Session(token=token, role=role, expires_at=expires_at, staff_id=staff_id)


@dataclass(frozen=True)
class Staff:
    id: str
    role: Role
    token_hash: str


def current_staff(
    db: Database,
    config: Config,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Staff:
    if credentials:
        return verify_session(db, config, token_digest(credentials.credentials))
    raise APIError(401, "unauthorized", "Sign in to continue.")


def verify_session(db: sqlite3.Connection, config: Settings, digest: str) -> Staff:
    row = db.execute(
        """SELECT s.id, s.role FROM staff s JOIN staff_sessions t ON t.staff_id = s.id
           WHERE s.active = 1 AND t.token_hash = ? AND t.expires_at > ?""",
        (digest, timestamp(config.now())),
    ).fetchone()
    if row:
        return Staff(row["id"], row["role"], digest)
    raise APIError(401, "unauthorized", "Sign in to continue.")


SignedIn = Annotated[Staff, Depends(current_staff)]


def require_admin(staff: SignedIn) -> Staff:
    if staff.role != "admin":
        raise APIError(403, "admin_required", "Only administrators can manage sources.")
    return staff


Admin = Annotated[Staff, Depends(require_admin)]


def require_operator(staff: SignedIn) -> Staff:
    if staff.role != "operator":
        raise APIError(403, "operator_required", "Operator access is required.")
    return staff


Operator = Annotated[Staff, Depends(require_operator)]


def visitor_conversation(
    db: Database,
    config: Config,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials:
        row = db.execute(
            "SELECT id FROM conversations WHERE token_hash=? AND expires_at>?",
            (token_digest(credentials.credentials), timestamp(config.now())),
        ).fetchone()
        if row:
            return row["id"]
    raise APIError(401, "visitor_unauthorized", "Start a new conversation to continue.")


Visitor = Annotated[str, Depends(visitor_conversation)]


def inbox_operator(
    db: Database,
    config: Config,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Staff:
    try:
        staff = current_staff(db, config, credentials)
    except APIError:
        # An authenticated visitor has no inbox rights. Unknown tokens still get 401.
        visitor_conversation(db, config, credentials)
        raise APIError(403, "operator_required", "Operator access is required.") from None
    return require_operator(staff)


InboxOperator = Annotated[Staff, Depends(inbox_operator)]
