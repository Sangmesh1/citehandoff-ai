"""Only exact, visible evidence can become a visitor-facing claim."""

import re
import sqlite3
import unicodedata
from dataclasses import dataclass

from ..api.schemas import APIError, Citation, CitedPassage
from ..contacts import CONTACT, redact_contacts
from ..retrieval.hybrid import PRICE, THRESHOLD, Hit, confidence_gate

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
_FILLER = (
    "a an and any are at be by can could did do does for from get have how i if in include includes "
    "is it its me my of on or our please tell that the their there this to was what when where which "
    "who will with would you your plan about"
)
STOP_WORDS = frozenset(_FILLER.split())

# Keep the evidence check narrower than the vocabulary used for candidate selection.
# Only equivalent forms may stand in for a requested detail.
_FORMS = {
    word: concept
    for concept, variants in {
        "price": "cost costs price pricing much fee fees",
        "year": "annually annual yearly year",
        "month": "monthly month",
        "week": "weekly week",
        "day": "daily day",
        "support": "help coverage support",
        "ship": "ship ships shipped shipping delivery delivered deliver",
        "refund": "refund refunds refunded refundable refunding",
        "cancel": "cancel cancellation canceling cancelling",
        "exchange": "exchange exchanged exchanges",
        "renew": "renew renewal renewals",
        "publish": "publish publishes published",
        "cover": "cover covered covers",
        "include": "include included includes including exclude excluded excludes",
        "allow": "allow allows allowed permit permits permitted prohibit prohibits prohibited",
        "available": "available unavailable",
        "meet": "meets meeting meet",
        "minimum": "minimum least",
        "maximum": "maximum most",
    }.items()
    for word in variants.split()
}
_QUESTION_FILLER = (STOP_WORDS - {"include", "includes"}) | {
    "as",
    "should",
    "find",
    "use",
    "provides",
    "far",
    "long",
    "quickly",
    "per",
    "each",
    "many",
    "kept",
    "all",
    "time",
    "policy",
}
_NEGATIVE = re.compile(
    r"\b(?:no|not|never|cannot|unavailable|closed|exclud(?:e|es|ed)|prohibit(?:s|ed)?)\b"
)
_INDEPENDENT = re.compile(
    r"\s+(?:and|or)\s+(?=(?:how|what|where|when|which|who|can|does|do|is|are)\b)"
)
_DURATION = re.compile(r"\b(?:minutes?|hours?|days?|weeks?|months?|years?|immediately|same-day)\b")
_CLOCK = re.compile(r"\b(?:noon|midnight|hours?|am|pm)\b|\d:\d\d|\d\s*[ap]\.?m\b")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n")
_PRODUCT = re.compile(r"\b([\w-]+)\s+(?:plan|membership|package|tier|subscription|bundle)\b")
_PERIODS = {"day", "week", "month", "year"}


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


def _base(word: str) -> str:
    if word in _FORMS:
        return _FORMS[word]
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and not word.endswith(("ss", "us", "is")):
        return word.removesuffix("s")
    return word


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\bcan['’]t\b", "cannot", text)
    text = re.sub(r"n['’]t\b", " not", text)
    text = re.sub(r"\buntil\b", "before", text)
    text = re.sub(r"\byears? old\b", "years age", text)
    text = re.sub(r"\bmeeting point\b", "meet", text)
    text = re.sub(r"\bcoupon code\b", "code", text)
    text = re.sub(r"\bfile formats?\b", "files", text)
    return re.sub(r"\bnon[- ]?(?=refundable\b)", "not ", text)


def _concepts(text: str) -> set[str]:
    return {_base(word) for word in re.findall(r"[\w-]+", text) if word not in _QUESTION_FILLER}


def product_names(text: str) -> set[str]:
    """Preserve product names literally, without stemming a trailing 's' or a code."""
    return {
        word
        for word in _PRODUCT.findall(text.casefold())
        if word not in STOP_WORDS and word not in _FORMS
    }


def conflicting(question: str, hits: list[Hit]) -> bool:
    """Compare policies across all candidates, even if the selector picks only one."""
    requested = _concepts(_normalize(question))
    seen = {}
    polarities = set()
    for hit in hits:
        for sentence in _SENTENCE.split(_normalize(hit.body)):
            negative = bool(_NEGATIVE.search(sentence))
            sentence = re.sub(r"\b(?:closed|open)\b", "available", sentence)
            numbers = tuple(re.findall(r"\d+(?:[.:]\d+)?", sentence))
            subject = frozenset(
                _base(w)
                for w in re.findall(r"[^\W\d_]+", sentence)
                if w not in _QUESTION_FILLER and w not in {"no", "not", "never", "cannot"}
            )
            if not requested.intersection(subject):
                continue
            # A qualification such as "after payment" must not hide an
            # opposing rule for the same requested subject.
            if requested <= subject:
                polarities.add(negative)
                if len(polarities) > 1:
                    return True
            # Word order and the active/passive voice do not distinguish policies.
            if subject in seen and seen[subject] != (negative, numbers):
                return True
            seen[subject] = (negative, numbers)
    return False


def _supports(clause: str, sentence: str) -> bool:
    """Require a complete subject and its qualifications together in one sentence."""
    requested = _concepts(clause)
    names = product_names(clause)
    if names and not names <= (product_names(sentence) or set(re.findall(r"[\w-]+", sentence))):
        return False
    supported = _concepts(sentence)
    if "price" in requested:
        if not PRICE.search(sentence) and not re.search(
            r"\b(?:free|no charge|no cost)\b", sentence
        ):
            return False
        # A monthly price on a one-year contract does not give the annual price.
        if requested & _PERIODS and requested & _PERIODS != supported & _PERIODS:
            return False
        supported.add("price")
    if "weekend" in requested and {"saturday", "sunday"} <= supported:
        supported.add("weekend")
    if re.search(r"\bhow (?:long|quickly|far in advance)\b", clause) and not _DURATION.search(
        sentence
    ):
        return False
    if re.search(r"\bwhat time\b", clause) and not _CLOCK.search(sentence):
        return False
    return bool(requested) and requested <= supported


def _covers(question: str, hits: list[Hit]) -> bool:
    # Independent questions can use separate citations. Never assemble one claim
    # from unrelated products, or accept an extra quote on a different subject.
    clauses = _INDEPENDENT.split(_normalize(question))
    sentences = {h.passage_id: _SENTENCE.split(_normalize(h.body)) for h in hits}
    covered = set()
    for clause in clauses:
        matches = {
            pid for pid, parts in sentences.items() if any(_supports(clause, s) for s in parts)
        }
        if not matches:
            return False
        covered.update(matches)
    return covered == sentences.keys()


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
            or CONTACT.search(hit.body)
            or CONTACT.search(hit.section)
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
    if not row or CONTACT.search(row["body"]) or CONTACT.search(row["section"]):
        raise APIError(404, "citation_unavailable", "This citation is no longer available.")
    return CitedPassage(**{**row, "title": redact_contacts(row["title"])})
