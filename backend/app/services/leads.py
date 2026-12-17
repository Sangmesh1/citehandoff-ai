"""A proposal, a signed preview and a confirmed write are separate operations."""

import hashlib
import hmac
import json
import logging
import re
import sqlite3
from datetime import datetime, timedelta
from uuid import uuid4

from ..api.schemas import (
    APIError,
    LeadConfirmation,
    LeadFilters,
    LeadInput,
    LeadList,
    LeadPreview,
    LeadReceipt,
)
from ..config import WEEK, Settings, timestamp
from ..contacts import redact_contacts

PREVIEW_TTL = timedelta(minutes=10)
FOLLOW_UP = re.compile(
    r"\b(?:call|email|phone|contact|ring|text) me\b|\b(?:get in touch|follow up|reach out) with me\b"
    r"|\b(?:request|want|need|arrange|schedule|like|book|get) (?:a )?(?:call[ -]?back|follow[ -]?up)\b",
    re.IGNORECASE,
)


def support_question(message: str, request: re.Match[str]) -> str:
    """Remove just the contact request from an already redacted visitor message."""
    before = re.sub(
        r"\b(?:and\s+)?(?:(?:can|could|would|will) you\s+|i(?: would|['’]d)?\s+)?"
        r"(?:(?:please|kindly)\s*)?$",
        "",
        message[: request.start()],
        flags=re.IGNORECASE,
    ).strip(" \t\n,;.-")
    after = re.sub(
        r"^\s*(?:(?:at|on|via|using)\s+)?\[contact removed\]",
        "",
        message[request.end() :],
        flags=re.IGNORECASE,
    ).strip(" \t\n,;.?!-")
    after = re.sub(r"^(?:and|please)\b\s*", "", after, flags=re.IGNORECASE)
    # A topic or time on its own is still a simple callback request.
    if (
        not before
        and re.fullmatch(
            r"(?:(?:about|regarding|for) [^.!?\n]+|today|tomorrow|later|back|asap)",
            after,
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(?:how|what|when|where|why|which|whether|can you|do you)\b", after, re.IGNORECASE
        )
    ):
        return ""
    return " ".join(part for part in (before, after) if part)


def public_exchange(question: str, reply: str) -> dict[str, str]:
    """Only the redacted conversation fields may enter history or an evaluation example."""
    return {"question": redact_contacts(question), "reply": redact_contacts(reply)}


class AccessLogFilter(logging.Filter):
    """Keep query strings (including rejected inputs) out of Uvicorn access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, url, protocol, status = record.args
            record.args = (
                client,
                method,
                redact_contacts(str(url).partition("?")[0]),
                protocol,
                status,
            )
        return True


access_log_filter = AccessLogFilter()


def off_hours(now: datetime, config: Settings) -> bool:
    local = now.astimezone(config.business_timezone)
    minute = local.hour * 60 + local.minute
    intervals = config.business_hours.get(WEEK[local.weekday()], ())
    return not any(start <= minute < end for start, end in intervals)


def _digest(data: LeadInput) -> str:
    fields = [data.contact_method, data.contact_value, data.request]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def _signature(config: Settings, conversation: str, key: str, digest: str, expires: str) -> str:
    message = json.dumps(["lead-v1", conversation, key, digest, expires]).encode()
    return hmac.new(config.preview_secret, message, hashlib.sha256).hexdigest()


def preview(data: LeadInput, key: str, config: Settings) -> LeadPreview:
    expires = timestamp(config.now() + PREVIEW_TTL)
    signature = _signature(config, data.conversation_id, key, _digest(data), expires)
    return LeadPreview(
        contact_method=data.contact_method,
        contact_value=data.contact_value,
        request=data.request,
        preview_token=f"{expires}.{signature}",
    )


def _verify(data: LeadConfirmation, key: str, digest: str, config: Settings, at: str) -> None:
    expires, _, signature = data.preview_token.rpartition(".")
    expected = _signature(config, data.conversation_id, key, digest, expires)
    if not signature.isascii() or not hmac.compare_digest(signature, expected) or expires <= at:
        raise APIError(
            422, "invalid_preview", "Review your details again before confirming.", "preview_token"
        )


def save(
    db: sqlite3.Connection, data: LeadConfirmation, key: str, config: Settings
) -> tuple[LeadReceipt, bool]:
    if data.confirmed is not True:
        raise APIError(
            422, "confirmation_required", "Confirm the reviewed request first.", "confirmed"
        )
    digest = _digest(data)
    try:
        with db:
            # Serialize the lookup and insert. A waiting retry sees the committed receipt.
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id,payload_hash FROM leads WHERE conversation_id=? AND idempotency_key=?",
                (data.conversation_id, key),
            ).fetchone()
            if existing:
                if existing["payload_hash"] != digest:
                    raise APIError(
                        409, "lead_conflict", "This key already belongs to a different request."
                    )
                # The original write already verified consent. A dropped reply may outlive its preview.
                return LeadReceipt(lead_id=existing["id"]), False

            now = config.now()
            at = timestamp(now)
            _verify(data, key, digest, config, at)
            lead_id = uuid4().hex
            row = db.execute(
                """INSERT INTO leads(id,conversation_id,idempotency_key,payload_hash,contact_method,
                    contact_value,request_text,confirmed_at,created_at,off_hours)
                   VALUES (?,?,?,?,?,?,?,?,?,?) RETURNING id""",
                (
                    lead_id,
                    data.conversation_id,
                    key,
                    digest,
                    data.contact_method,
                    data.contact_value,
                    data.request,
                    at,
                    at,
                    off_hours(now, config),
                ),
            ).fetchone()
            if not row or row["id"] != lead_id:
                raise sqlite3.IntegrityError("Lead write did not return a receipt")
    except (sqlite3.Error, OSError) as exc:
        raise APIError(
            503, "lead_unavailable", "We couldn't verify the save. Retry this request."
        ) from exc
    return LeadReceipt(lead_id=lead_id), True


def inbox(db: sqlite3.Connection, filters: LeadFilters) -> LeadList:
    before = None
    if filters.cursor:
        cursor = db.execute("SELECT rowid FROM leads WHERE id=?", (filters.cursor,)).fetchone()
        if not cursor:
            raise APIError(422, "invalid_cursor", "Choose a valid page cursor.", "cursor")
        before = cursor[0]
    hours = None if filters.off_hours is None else int(filters.off_hours == "true")
    rows = db.execute(
        """SELECT id AS lead_id,contact_method,contact_value,request_text AS request,
                  off_hours,created_at FROM leads
           WHERE (:before IS NULL OR rowid < :before) AND (:hours IS NULL OR off_hours = :hours)
           ORDER BY rowid DESC LIMIT :limit""",
        {"before": before, "hours": hours, "limit": filters.limit + 1},
    ).fetchall()
    return LeadList(
        items=[dict(row) for row in rows[: filters.limit]],
        next_cursor=rows[filters.limit - 1]["lead_id"] if len(rows) > filters.limit else None,
    )
