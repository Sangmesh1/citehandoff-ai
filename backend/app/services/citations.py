"""Only exact, visible evidence can become a visitor-facing claim."""

import re
import sqlite3
import unicodedata
from dataclasses import dataclass

from ..api.schemas import APIError, Citation, CitedPassage
from ..contacts import CONTACT, redact_contacts
from ..retrieval.hybrid import (
    CLAUSE_SEP,
    PERIOD_CANON,
    PRICE,
    PRICE_PERIOD,
    THRESHOLD,
    TIER_WORDS,
    Hit,
    confidence_gate,
    join_wrapped_lines,
)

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
        "price": "cost costs price prices pricing much fee fees",
        "year": "annually annual yearly year yr",
        "month": "monthly month mo",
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
    "provide",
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
_NO_FEE = re.compile(
    r"\bno\s+(?:extra\s+|additional\s+|hidden\s+)?(?:charge|charges|cost|costs|fee|fees)\b"
)
_INDEPENDENT = re.compile(
    r"\s+(?:and|or)\s+(?=(?:how|what|where|when|which|who|can|does|do|is|are)\b)"
)
_DURATION = re.compile(r"\b(?:minutes?|hours?|days?|weeks?|months?|years?|immediately|same-day)\b")
_CLOCK_TIME = re.compile(r"\b(?:noon|midnight|am|pm)\b|\d:\d\d|\d\s*[ap]\.?m\b")
_CLOCK = re.compile(r"\b(?:noon|midnight|hours?|am|pm)\b|\d:\d\d|\d\s*[ap]\.?m\b")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n")
_PRODUCT = re.compile(r"\b([\w-]+)\s+(?:plan|membership|package|tier|subscription|bundle)\b")
_LABEL_NUM = re.compile(r"\b(tier|step|phase|option|plan|level|version|stage|part|page)\s+(\d+)\b")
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
        {"cost", "costs", "price", "prices", "pricing", "much", "fee", "fees"},
        {"help", "support", "coverage"},
        {"refund", "refunds", "refunded", "refundable", "return", "returns", "returned"},
        {"invoice", "invoices"},
        {"hour", "hours", "time", "open", "opens", "opening", "close", "closes"},
        {"cancel", "cancellation", "canceling", "cancelling", "cancelled", "canceled"},
        {"ship", "ships", "shipped", "shipping", "delivery", "deliver", "delivered", "deliveries"},
        {"exchange", "exchanges", "exchanged"},
        {"allow", "allows", "allowed", "permit", "permits", "permitted"},
        {"month", "months", "monthly", "mo"},
        {"year", "years", "yearly", "annual", "annually", "yr"},
        {"week", "weeks", "weekly"},
        {"day", "days", "daily"},
        {"weekend", "saturday", "sunday"},
        {"renew", "renewal", "renewals", "renews"},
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


def _priced_periods(sentence: str) -> set[str]:
    matches = list(PRICE.finditer(sentence))
    if not matches:
        return _concepts(sentence) & _PERIODS
    periods: set[str] = set()
    for index, match in enumerate(matches):
        prev_end = matches[index - 1].end() if index > 0 else 0
        next_start = matches[index + 1].start() if index + 1 < len(matches) else len(sentence)
        before = CLAUSE_SEP.split(sentence[prev_end : match.start()])[-1]
        after = CLAUSE_SEP.split(sentence[match.end() : next_start])[0]
        period_match = PRICE_PERIOD.search(after) or PRICE_PERIOD.search(before)
        if period_match:
            periods.add(PERIOD_CANON[period_match.group(1).casefold()])
    return periods


def conflicting(question: str, hits: list[Hit]) -> bool:
    """Compare policies across all candidates, even if the selector picks only one."""
    requested = _concepts(_normalize(question))
    records: list[tuple[int, frozenset[str], bool, tuple[str, ...], set[str]]] = []
    for hit in hits:
        for sentence in _SENTENCE.split(join_wrapped_lines(_normalize(hit.body))):
            negative = bool(_NEGATIVE.search(_NO_FEE.sub(" ", sentence)))
            normalized = re.sub(r"\b(?:closed|open)\b", "available", sentence)
            labeled = _LABEL_NUM.sub(r"\1_\2", normalized)
            numbers = tuple(re.findall(r"\d+(?:[.:]\d+)?", normalized))
            products = product_names(sentence)
            subject = frozenset(
                _base(w)
                for w in re.findall(r"[^\W\d_]+(?:_\d+)?", labeled)
                if w not in _QUESTION_FILLER and w not in {"no", "not", "never", "cannot"}
            )
            if not requested.intersection(subject):
                continue
            for prev_pid, prev_subj, prev_neg, prev_nums, prev_prods in records:
                if products and prev_prods and products != prev_prods:
                    continue
                if subject == prev_subj and (negative, numbers) != (prev_neg, prev_nums):
                    return True
                if (
                    prev_pid != hit.passage_id
                    and (subject < prev_subj or prev_subj < subject)
                    and negative != prev_neg
                    and requested <= (subject & prev_subj)
                    and not ((subject ^ prev_subj) & TIER_WORDS)
                ):
                    return True
            records.append((hit.passage_id, subject, negative, numbers, products))
    return False


def _supports(clause: str, sentence: str, section: str = "") -> bool:
    """Require a complete subject and its qualifications together in one sentence."""
    requested = _concepts(clause)
    names = product_names(clause)
    sent_names = product_names(sentence)
    sec_names = product_names(section) if section else set()
    if names:
        avail_names = sent_names or (set(re.findall(r"[\w-]+", sentence)) | sec_names)
        if not names <= avail_names:
            return False
    supported = _concepts(sentence)
    if section:
        clean_sec = re.sub(r"^page\s+\d+(?:\s*·\s*)?", "", section)
        supported |= _concepts(clean_sec) - _PERIODS - {"price"}
    if "price" in requested:
        if not PRICE.search(sentence) and not re.search(
            r"\b(?:free|no charge|no cost)\b", sentence
        ):
            return False
        # A monthly price on a one-year contract does not give the annual price.
        req_periods = requested & _PERIODS
        if req_periods and not req_periods <= _priced_periods(sentence):
            return False
        supported.add("price")
    if "weekend" in requested and {"saturday", "sunday"} <= supported:
        supported.add("weekend")
    if "hour" in requested and _CLOCK_TIME.search(sentence):
        supported.add("hour")
    if (
        ("open" in requested or "available" in requested)
        and "closed" in supported
        and not _CLOCK.search(clause)
    ):
        supported |= {"open", "available"}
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
    sentences = {
        h.passage_id: (
            _SENTENCE.split(join_wrapped_lines(_normalize(h.body))),
            _normalize(h.section),
        )
        for h in hits
    }
    covered = set()
    for clause in clauses:
        matches = {
            pid
            for pid, (parts, section) in sentences.items()
            if any(_supports(clause, s, section) for s in parts)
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
