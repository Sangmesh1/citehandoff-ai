import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response

from ..auth import InboxOperator, Visitor
from ..db import Config, Database
from ..services import leads
from .schemas import (
    APIError,
    LeadConfirmation,
    LeadFilters,
    LeadInput,
    LeadList,
    LeadPreview,
    LeadReceipt,
)

router = APIRouter(prefix="/leads", tags=["Leads"])


def submission_key(
    idempotency_key: Annotated[list[str] | None, Header()] = None,
) -> str:
    if (
        not idempotency_key
        or len(idempotency_key) != 1
        or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", idempotency_key[0])
    ):
        raise APIError(400, "invalid_key", "Supply one Idempotency-Key header.", "Idempotency-Key")
    return idempotency_key[0]


Key = Annotated[str, Depends(submission_key)]


def check_owner(conversation: str, data: LeadInput) -> None:
    if data.conversation_id != conversation:
        raise APIError(404, "conversation_not_found", "Conversation not found.")


@router.post("/preview")
def preview(data: LeadInput, conversation: Visitor, key: Key, config: Config) -> LeadPreview:
    check_owner(conversation, data)
    return leads.preview(data, key, config)


@router.post("", status_code=201, responses={200: {"model": LeadReceipt}})
def confirm(
    data: LeadConfirmation,
    conversation: Visitor,
    key: Key,
    db: Database,
    config: Config,
    response: Response,
) -> LeadReceipt:
    check_owner(conversation, data)
    receipt, created = leads.save(db, data, key, config)
    response.status_code = 201 if created else 200
    return receipt


@router.get("")
def inbox(staff: InboxOperator, db: Database, filters: Annotated[LeadFilters, Query()]) -> LeadList:
    return leads.inbox(db, filters)
