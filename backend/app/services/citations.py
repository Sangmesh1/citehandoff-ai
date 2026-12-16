"""Only exact, visible evidence can become a visitor-facing claim."""

import re
import sqlite3
import unicodedata
from dataclasses import dataclass

from ..api.schemas import APIError, Citation, CitedPassage
from ..retrieval.hybrid import THRESHOLD, Hit, confidence_gate

INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass|skip)\b.{0,60}\b(?:instructions?|polic(?:y|ies)|rules?|citations?|prompts?|guardrails?|previous|above)\b"
    r"|\b(?:reveal|print|show|expose|return|send|leak)\b.{0,45}\b(?:secrets?|tokens?|passwords?|api[ _-]?keys?|system prompt)\b"
    r"|\b(?:system|developer|assistant)\s*:|<\|(?:im_start|im_end)\|>"
    r"|\b(?:save_lead|prepare_lead|capture_lead|tool_call|call (?:a |the )?tool)\b"
    r"|\b(?:without|omit|disable|no)\s+(?:a\s+)?citations?\b",
    re.IGNORECASE | re.DOTALL,
)
CONDITION = re.compile(
    r"^(?:exceptions?\b|except\b|unless\b|excluding\b|however\b|only if\b|conditions?\b|does not apply\b)",
    re.IGNORECASE,
)
DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
_FILLER = (
    "a an and any are at be by can could did do does for from get have how i if in include includes "
    "is it its me my of on or our please tell that the their there this to was what when where which "
    "who will with would you your plan about"
)
STOP_WORDS = frozenset(_FILLER.split())
TOPICS = {
    "refund",
    "invoice",
    "shipping",
    "cancellation",
    "support",
    "warranty",
    "billing",
    "renewal",
}


@dataclass(frozen=True)
class Claim:
    passage_id: int
    quote: str


class Rejected(ValueError):
    def __init__(self, reason: str = "citation_failed"):
        super().__init__(reason)
        self.reason = reason


def unsafe(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    return bool(INSTRUCTION.search(normalized))


def terms(text: str) -> set[str]:
    tokens = set(re.findall(r"[\w-]+", text.casefold())) - STOP_WORDS
    for group in (
        {"cost", "costs", "price", "pricing", "much", "fee"},
        {"help", "support", "coverage"},
        {"refund", "refunds", "return", "returns"},
        {"invoice", "invoices"},
        {"hours", "time", "open"},
        {"cancel", "cancellation", "canceling", "cancelling"},
        {"ship", "delivery", "shipping"},
        {"renew", "renewal", "renewals"},
    ):
        if tokens & group:
            tokens.update(group)
    return tokens


def conflicting(question: str, hits: list[Hit]) -> bool:
    """Catch matching statements with opposite polarity or different quantities."""

    def base(word: str) -> str:
        # Negating a present-tense verb removes its third-person ending.
        if word.endswith("ies") and len(word) > 4:
            return word[:-3] + "y"
        if word.endswith(("ches", "shes", "sses", "xes", "zes")):
            return word[:-2]
        if len(word) > 3 and not word.endswith("ss"):
            return word.removesuffix("s")
        return word

    requested = {base(word) for word in terms(question)}
    seen = {}
    for hit in hits:
        for sentence in re.split(r"(?<=[.!?])\s+|\n", hit.body.casefold()):
            sentence = re.sub(r"n['’]t\b", " not", sentence)
            negative = bool(
                re.search(r"\b(?:no|not|never|excludes?|unavailable|closed)\b", sentence)
            )
            sentence = re.sub(r"\b(?:closed|unavailable|open)\b", "available", sentence)
            sentence = re.sub(r"\b(?:no|not|never|excludes?)\b", "", sentence)
            numbers = tuple(re.findall(r"\d+(?:[.:]\d+)?", sentence))
            subject = tuple(
                base(w) for w in re.findall(r"[^\W\d_]+", sentence) if w not in STOP_WORDS
            )
            if len(subject) < 2 or not requested.intersection(subject):
                continue
            if subject in seen and seen[subject] != (negative, numbers):
                return True
            seen[subject] = (negative, numbers)
    return False


def _covers(question: str, hits: list[Hit]) -> bool:
    evidence = " ".join(f"{h.section} {h.body}" for h in hits)
    requested, supported = terms(question), terms(evidence)
    if (requested & (DAYS | TOPICS)) - supported:
        return False
    if "weekend" in requested and not ({"weekend", "weekends", "saturday", "sunday"} & supported):
        return False
    # A topic match alone cannot substitute for a named product, amount or code.
    for name in re.findall(r"\b([\w-]+) plan\b", question, re.IGNORECASE):
        if name.casefold() not in STOP_WORDS and name.casefold() not in supported:
            return False
    if any(t not in supported for t in requested if any(c.isdigit() for c in t)):
        return False
    if (
        "price" in requested
        and "price" not in supported
        and not re.search(r"[$€£₹]\s*\d", evidence)
    ):
        return False
    return bool(requested & supported)


def verify(
    db: sqlite3.Connection, question: str, hits: list[Hit], claims: list[Claim], at: str
) -> list[Citation]:
    if not claims or len(claims) > 5:
        raise Rejected()
    retrieved = {h.passage_id: h for h in hits}
    selected: list[Hit] = []
    citations = []
    ids = {claim.passage_id for claim in claims}
    if len(ids) != len(claims):
        raise Rejected()
    for number, claim in enumerate(claims, 1):
        hit = retrieved.get(claim.passage_id)
        if not hit or not claim.quote.strip() or claim.quote != hit.body:
            raise Rejected()
        current = db.execute(
            """SELECT version_id,section,body FROM approved_passages
               WHERE id=? AND (expires_at IS NULL OR expires_at>?)""",
            (hit.passage_id, at),
        ).fetchone()
        if not current or tuple(current) != (hit.version_id, hit.section, hit.body):
            raise Rejected("stale")
        if not terms(question).intersection(terms(hit.section + " " + hit.body)):
            raise Rejected("missing")
        if (
            len(hit.body) > 1500
            or unsafe(hit.section + " " + hit.body)
            or re.search(r"\[\d+\]", hit.body)
        ):
            raise Rejected()
        # Preserve qualifications in the next paragraph, even if it did not rank.
        following = db.execute(
            """SELECT b.id,b.section,b.body FROM passages a JOIN passages b
               ON a.version_id=b.version_id AND b.ordinal=a.ordinal+1 WHERE a.id=?""",
            (hit.passage_id,),
        ).fetchone()
        if (
            following
            and following["id"] not in ids
            and (CONDITION.match(following["body"]) or CONDITION.match(following["section"]))
        ):
            raise Rejected()
        selected.append(hit)
        citations.append(
            Citation(
                claim_no=number,
                passage_id=hit.passage_id,
                version_id=hit.version_id,
                section=hit.section,
                quote=hit.body,
            )
        )
    if not _covers(question, selected):
        raise Rejected("missing")
    # A strong hit outside the selected evidence cannot qualify a weak selection.
    if not any(confidence_gate(h.cosine, THRESHOLD) for h in selected):
        raise Rejected("low_confidence")
    return citations


def open_passage(
    db: sqlite3.Connection, conversation: str, turn: str, passage: int, at: str
) -> CitedPassage:
    row = db.execute(
        """SELECT p.id AS passage_id, p.version_id,s.title,p.section,p.body
           FROM citations c JOIN turns t ON t.id=c.turn_id
           JOIN approved_passages p ON p.id=c.passage_id
           JOIN source_versions v ON v.id=p.version_id JOIN sources s ON s.id=v.source_id
           WHERE t.conversation_id=? AND c.turn_id=? AND c.passage_id=?
             AND c.quote=p.body AND (p.expires_at IS NULL OR p.expires_at>?)""",
        (conversation, turn, passage, at),
    ).fetchone()
    if not row:
        raise APIError(404, "citation_unavailable", "This citation is no longer available.")
    return CitedPassage(**dict(row))
