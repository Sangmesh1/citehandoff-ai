from fastapi import APIRouter

from ..auth import Visitor
from ..config import timestamp
from ..db import Config, Database
from ..services import chat, citations
from .schemas import APIError, ChatInput, ChatReply, CitedPassage

router = APIRouter(prefix="/chat", tags=["Visitor"])


@router.post("")
def message(data: ChatInput, conversation: Visitor, db: Database, config: Config) -> ChatReply:
    if conversation != data.conversation_id:
        raise APIError(404, "conversation_not_found", "Conversation not found.")
    return chat.respond(db, config, data)


@router.get("/{turn_id}/passages/{passage_id}")
def evidence(
    turn_id: str, passage_id: int, conversation: Visitor, db: Database, config: Config
) -> CitedPassage:
    return citations.open_passage(db, conversation, turn_id, passage_id, timestamp(config.now()))
