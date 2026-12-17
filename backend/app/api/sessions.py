import secrets
from uuid import uuid4

from fastapi import APIRouter, Response

from .. import accounts
from ..auth import SignedIn, token_digest
from ..config import timestamp
from ..db import Config, Database
from ..pricing import Region, pricing
from .schemas import BusinessSession, Conversation, Input, Login, Session, Signup

router = APIRouter(tags=["Sessions"])


@router.get("/pricing")
def prices(region: Region = "IN") -> dict:
    return pricing(region)


@router.post("/auth/signup", status_code=201, response_model_exclude_none=True)
def signup(data: Signup, db: Database, config: Config) -> BusinessSession:
    return accounts.signup(data, db, config)


@router.post("/sessions", status_code=201, response_model_exclude_none=True)
def sign_in(account: Login, db: Database, config: Config) -> BusinessSession | Session:
    return accounts.sign_in(account, db, config)


@router.delete("/sessions/current", status_code=204)
def sign_out(staff: SignedIn, db: Database) -> Response:
    with db:
        db.execute("DELETE FROM staff_sessions WHERE token_hash = ?", (staff.token_hash,))
    return Response(status_code=204)


@router.post("/conversations", status_code=201)
def start_conversation(data: Input, db: Database, config: Config) -> Conversation:
    now = config.now()
    token = secrets.token_urlsafe(32)
    if config.workspace_id:
        token = f"{config.workspace_id}.{token}"
    visitor = Conversation(
        conversation_id=uuid4().hex,
        token=token,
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
