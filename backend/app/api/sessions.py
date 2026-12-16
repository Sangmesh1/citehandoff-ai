import secrets
from uuid import uuid4

from fastapi import APIRouter, Response

from ..auth import SignedIn, login, token_digest
from ..config import timestamp
from ..db import Config, Database
from .schemas import Conversation, Input, Login, Session

router = APIRouter(tags=["Sessions"])


@router.post("/sessions", status_code=201)
def sign_in(account: Login, db: Database, config: Config) -> Session:
    return login(account, db, config)


@router.delete("/sessions/current", status_code=204)
def sign_out(staff: SignedIn, db: Database) -> Response:
    with db:
        db.execute("DELETE FROM staff_sessions WHERE token_hash = ?", (staff.token_hash,))
    return Response(status_code=204)


@router.post("/conversations", status_code=201)
def start_conversation(data: Input, db: Database, config: Config) -> Conversation:
    now = config.now()
    visitor = Conversation(
        conversation_id=uuid4().hex,
        token=secrets.token_urlsafe(32),
        expires_at=timestamp(now + config.visitor_lifetime),
    )
    with db:
        db.execute(
            "INSERT INTO conversations(id, token_hash, expires_at, created_at) VALUES (?,?,?,?)",
            (
                visitor.conversation_id,
                token_digest(visitor.token),
                visitor.expires_at,
                timestamp(now),
            ),
        )
    return visitor
