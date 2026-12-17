"""Plan a turn outside the write lock. Commit only verified text or a safe status."""

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from uuid import uuid4

from ..api.schemas import APIError, ChatInput, ChatReply, Citation
from ..config import Settings, timestamp
from ..contacts import CONTACT, redact_contacts
from ..retrieval import hybrid
from . import citations, handoffs, leads, models, usage

PERSON = re.compile(
    r"\b(?:human|live agent|real person|"
    r"(?:(?:speak|talk|chat|connect me) (?:to|with)|need|want|request) "
    r"(?:(?:a|an) )?(?:person|agent|representative|someone))\b",
    re.IGNORECASE,
)
REASONS = {
    "ambiguous": "I still need more detail to verify that.",
    "missing": "I couldn't find a source that covers your question.",
    "conflict": "I found conflicting information.",
    "stale": "The source changed while I was checking it.",
    "low_confidence": "I couldn't find a close enough match.",
    "citation_failed": "I couldn't verify every part of the answer.",
    "dependency_failed": "I couldn't complete the source check.",
}


@dataclass
class Decision:
    question: str
    hits: list[hybrid.Hit] = field(default_factory=list)
    confidence: float | None = None
    claims: list[citations.Claim] = field(default_factory=list)
    reason: str | None = None
    clarify: bool = False
    offer_form: bool = False


def _needs_plan(question: str, hits: list[hybrid.Hit]) -> bool:
    if not re.search(
        r"\b(?:plan|subscription|price|pricing|cost|how much)\b", question, re.IGNORECASE
    ):
        return False
    names = set()
    for hit in hits:
        names.update(
            n.casefold()
            for n in re.findall(
                r"\b([A-Z][\w-]+)\s+(?:[Pp]lan|costs|includes|is priced)",
                hit.section + " " + hit.body,
            )
            if n.casefold() not in citations.STOP_WORDS
        )
    if names:
        # An explicit, unknown plan needs verification, not another request for its name.
        if citations.product_names(question):
            return False
        return not (names & citations.terms(question))
    return bool(
        re.search(
            r"\b(?:the|a|my|this|which) plan\b|how much (?:is it|does it cost)",
            question,
            re.IGNORECASE,
        )
    )


def _decide(db: sqlite3.Connection, config: Settings, data: ChatInput, question: str) -> Decision:
    if PERSON.search(question):
        return Decision(question, reason="requested")
    if citations.unsafe(question):
        return Decision(question, reason="citation_failed")
    last = db.execute(
        """SELECT question,outcome,proposed_tool FROM turns
           WHERE conversation_id=? ORDER BY rowid DESC LIMIT 1""",
        (data.conversation_id,),
    ).fetchone()
    following = last is not None and last["outcome"] == "clarify" and not last["proposed_tool"]
    decision = Decision(question)
    try:
        request = leads.FOLLOW_UP.search(question)
        if request and not re.search(r"\b(?:no|not|never|don['’]t)\b", question, re.IGNORECASE):
            decision.offer_form = models.propose_follow_up(question, config.chat_model_port)
            support = leads.support_question(question, request)
            if not support:
                if decision.offer_form:
                    return Decision(question, clarify=True, offer_form=True)
                return Decision(question, reason="ambiguous")
            decision.question = support
        if following:
            decision.question = f"{redact_contacts(last['question'])}\n{decision.question}"
        query = decision.question
        result = hybrid.retrieve(db, query, now=config.now())
        decision.hits, decision.confidence = result.hits, result.confidence
        if any(citations.unsafe(h.section + " " + h.body) for h in result.hits):
            decision.reason = "citation_failed"
        elif not result.hits:
            decision.reason = "missing"
        elif _needs_plan(query, result.hits):
            if following or request:
                decision.reason = "ambiguous"
            else:
                decision.clarify = True
        elif hybrid.price_conflict(result.hits, query) or citations.conflicting(query, result.hits):
            decision.reason = "conflict"
        elif not result.can_verify:
            decision.reason = "low_confidence"
        else:
            decision.claims = models.select(query, result.hits, config.chat_model_port)
    except citations.Rejected as rejected:
        decision.reason = rejected.reason
    except Exception:  # noqa: BLE001 - isolate the model and search failure boundary.
        # Inference/search failures must still reach a person without exposing internals.
        decision.reason = "dependency_failed"
    return decision


def _replay(db: sqlite3.Connection, data: ChatInput, digest: str, at: str) -> ChatReply | None:
    saved = db.execute(
        """SELECT t.id,t.request_hash,t.outcome,t.reply,t.proposed_tool,h.id AS handoff_id
           FROM turns t LEFT JOIN handoffs h ON h.turn_id=t.id
           WHERE t.conversation_id=? AND t.request_id=?""",
        (data.conversation_id, data.request_id),
    ).fetchone()
    if not saved:
        return None
    if saved["request_hash"] != digest:
        raise APIError(409, "request_conflict", "This request ID was used for a different message.")
    rows = db.execute(
        """SELECT c.claim_no,c.passage_id,c.quote,p.version_id,p.section FROM citations c
           LEFT JOIN approved_passages p ON p.id=c.passage_id AND c.quote=p.body
                AND (p.expires_at IS NULL OR p.expires_at>?)
           WHERE c.turn_id=? ORDER BY c.claim_no""",
        (at, saved["id"]),
    ).fetchall()
    if (
        any(
            r["version_id"] is None or CONTACT.search(r["section"]) or CONTACT.search(r["quote"])
            for r in rows
        )
        or (saved["outcome"] == "answer" and not rows)
        or CONTACT.search(saved["reply"])
    ):
        raise APIError(409, "stale_evidence", "The evidence changed. Ask again for a fresh check.")
    return ChatReply(
        turn_id=saved["id"],
        outcome=saved["outcome"],
        reply=saved["reply"],
        citations=[Citation(**dict(r)) for r in rows],
        handoff_id=saved["handoff_id"],
        proposed_tool=saved["proposed_tool"],
    )


def _commit(
    db: sqlite3.Connection, data: ChatInput, digest: str, question: str, decision: Decision, at: str
) -> ChatReply:
    turn_id = uuid4().hex
    verified = []
    reason = decision.reason
    proposed_tool = "prepare_lead" if decision.offer_form else None
    if not reason and not decision.clarify:
        try:
            verified = citations.verify(db, decision.question, decision.hits, decision.claims, at)
            if not verified:
                raise citations.Rejected()
        except citations.Rejected as rejected:
            reason = rejected.reason
        except Exception:  # noqa: BLE001 - never serve a reply if verification fails.
            reason = "dependency_failed"
    if reason:
        outcome = "handoff"
        reply = (
            "I saved your request and conversation for our support team."
            if reason == "requested"
            else REASONS[reason] + " I saved your question for a person to review."
        )
    elif decision.clarify and decision.offer_form:
        outcome, reply = (
            "clarify",
            "How should we reach you? Review and confirm your follow-up request in the form.",
        )
    elif decision.clarify:
        outcome, reply = "clarify", "Which plan do you mean?"
    else:
        outcome = "answer"
        reply = " ".join(f"{c.quote} [{c.claim_no}]" for c in verified)

    db.execute(
        """INSERT INTO turns(id,conversation_id,request_id,request_hash,question,outcome,
           reply,confidence,created_at,proposed_tool) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (
            turn_id,
            data.conversation_id,
            data.request_id,
            digest,
            question,
            outcome,
            reply,
            decision.confidence,
            at,
            proposed_tool,
        ),
    )
    db.executemany(
        "INSERT INTO retrieval_hits(turn_id,passage_id,rank,score) VALUES (?,?,?,?)",
        ((turn_id, h.passage_id, i, h.score) for i, h in enumerate(decision.hits, 1)),
    )
    db.executemany(
        "INSERT INTO citations(turn_id,claim_no,passage_id,quote) VALUES (?,?,?,?)",
        ((turn_id, c.claim_no, c.passage_id, c.quote) for c in verified),
    )
    case = handoffs.enqueue(db, turn_id, reason, at) if reason else None
    return ChatReply(
        turn_id=turn_id,
        outcome=outcome,
        reply=reply,
        citations=verified,
        handoff_id=case,
        proposed_tool=proposed_tool,
    )


def respond(db: sqlite3.Connection, config: Settings, data: ChatInput) -> ChatReply:
    digest = hashlib.sha256(data.message.encode()).hexdigest()
    question = redact_contacts(data.message.strip())
    cached = _replay(db, data, digest, timestamp(config.now()))
    if cached:
        return cached
    with usage.scope(db, config, conversation_id=data.conversation_id):
        decision = _decide(db, config, data, question)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            at = timestamp(config.now())
            # Another request with the same ID may have finished during inference.
            result = _replay(db, data, digest, at) or _commit(
                db, data, digest, question, decision, at
            )
    except (sqlite3.Error, OSError, RuntimeError) as exc:
        raise APIError(
            503, "handoff_unavailable", "We could not save your request. Please retry."
        ) from exc
    return result
