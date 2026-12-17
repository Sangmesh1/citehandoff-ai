"""Rank candidate passages and decide whether evidence may proceed to verification."""

import math
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ..config import timestamp, utcnow
from . import bm25, vectors

# Frozen against tests/fixtures/calibration.json. A model change invalidates this threshold.
CALIBRATED_MODEL = "sentence-transformers/all-MiniLM-L6-v2@1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
THRESHOLD = 0.61 if vectors.MODEL == CALIBRATED_MODEL else None
PRICE = re.compile(r"(\$|£|€|₹|\bUSD|\bGBP|\bEUR|\bINR)\s*(\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
CURRENCIES = {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR"}
PRICE_PERIOD = re.compile(
    r"\b(?:per\s+|a\s+|/\s*)?(month|monthly|mo|year|yearly|annual|annually|yr|week|weekly|day|daily)\b",
    re.IGNORECASE,
)
PERIOD_CANON = {
    "month": "month",
    "monthly": "month",
    "mo": "month",
    "year": "year",
    "yearly": "year",
    "annual": "year",
    "annually": "year",
    "yr": "year",
    "week": "week",
    "weekly": "week",
    "day": "day",
    "daily": "day",
}
CLAUSE_SEP = re.compile(r"\s*(?:,|;|/|\||\b(?:or|and|while|whereas)\b)\s*", re.IGNORECASE)
_THRESHOLD_PREFIX = re.compile(
    r"\b(?:over|under|above|below|exceeding|at least|up to|minimum|worth|valued at|save|off)\s*$",
    re.IGNORECASE,
)
_PRICE_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "any",
        "are",
        "at",
        "be",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "get",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "per",
        "please",
        "tell",
        "that",
        "the",
        "their",
        "there",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
        "plan",
        "plans",
        "price",
        "prices",
        "pricing",
        "cost",
        "costs",
        "fee",
        "fees",
        "much",
        "billed",
        "pay",
        "paid",
        "charge",
        "charges",
        "rate",
        "rates",
        "about",
    ]
)
TIER_WORDS = frozenset(
    [
        "plus",
        "pro",
        "max",
        "lite",
        "basic",
        "starter",
        "enterprise",
        "premium",
        "vip",
        "team",
        "business",
        "standard",
        "express",
        "custom",
        "digital",
        "opened",
        "unopened",
        "used",
        "unused",
        "discount",
        "student",
        "senior",
        "nonprofit",
        "academic",
        "member",
        "bulk",
        "wholesale",
    ]
)


@dataclass(frozen=True)
class Hit:
    passage_id: int
    version_id: str
    section: str
    body: str
    score: float
    cosine: float | None


@dataclass(frozen=True)
class Retrieval:
    hits: list[Hit]
    confidence: float | None
    can_verify: bool


def fuse(keywords: list[int], semantic: list[int]) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranking in (keywords, semantic):
        seen = set()
        for rank, passage_id in enumerate(ranking[:10], start=1):
            if passage_id not in seen:
                scores[passage_id] = scores.get(passage_id, 0.0) + 1 / (60 + rank)
                seen.add(passage_id)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:5]


def confidence_gate(
    score: float | None,
    threshold: float | None,
    *,
    conflict: bool = False,
    covered: bool = True,
    stale: bool = False,
) -> bool:
    return (
        covered
        and not stale
        and not conflict
        and score is not None
        and threshold is not None
        and math.isfinite(score)
        and 0 <= threshold <= score <= 1
    )


def join_wrapped_lines(text: str) -> str:
    lines = text.splitlines()
    joined: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            joined.append("")
            continue
        if (
            joined
            and joined[-1]
            and not joined[-1].endswith((".", "!", "?", ";", ":"))
            and not re.match(r"^(?:[-*•#]|\d+[.)]\s)", stripped)
        ):
            joined[-1] = f"{joined[-1]} {stripped}"
        else:
            joined.append(stripped)
    return "\n".join(joined)


def _subject_tokens(text: str) -> frozenset[str]:
    cleaned = PRICE.sub(" ", text.casefold())
    tokens = []
    for word in re.findall(r"[^\W\d_]+", cleaned):
        if word in _PRICE_STOP or word in PERIOD_CANON:
            continue
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif len(word) > 3 and not word.endswith(("ss", "us", "is")):
            word = word.removesuffix("s")
        tokens.append(word)
    return frozenset(tokens)


def named_price_line(line: str) -> bool:
    """A price with its own subject, excluding thresholds and wrapped alternatives."""
    price = PRICE.search(line)
    if not price:
        return False
    prefix = line[: price.start()].strip()
    if _THRESHOLD_PREFIX.search(prefix) or re.match(
        r"^(?:and|or|but|if|for|with|plus tax|when|otherwise|then|billed|payable)\b",
        prefix,
        re.IGNORECASE,
    ):
        return False
    return bool(_subject_tokens(prefix))


def _price_mentions(hit: Hit) -> list[tuple[frozenset[str], str | None, tuple[str, Decimal]]]:
    entries: list[tuple[frozenset[str], str | None, tuple[str, Decimal]]] = []
    body = join_wrapped_lines(hit.body)
    sec_tokens = _subject_tokens(
        re.sub(r"^page\s+\d+(?:\s*·\s*)?", "", hit.section, flags=re.IGNORECASE)
    )
    for sentence in re.split(r"(?<=[.!?;])\s+|\n", body):
        matches = list(PRICE.finditer(sentence))
        if not matches:
            continue
        lead_subject = _subject_tokens(sentence[: matches[0].start()])
        for index, match in enumerate(matches):
            prev_end = matches[index - 1].end() if index > 0 else 0
            next_start = matches[index + 1].start() if index + 1 < len(matches) else len(sentence)
            before = sentence[prev_end : match.start()]
            if CLAUSE_SEP.search(before):
                before = CLAUSE_SEP.split(before)[-1]
            if _THRESHOLD_PREFIX.search(before):
                continue
            after = sentence[match.end() : next_start]
            if CLAUSE_SEP.search(after):
                after_local = CLAUSE_SEP.split(after)[0]
            else:
                after_local = after
            period_match = PRICE_PERIOD.search(after_local) or PRICE_PERIOD.search(before)
            period = PERIOD_CANON[period_match.group(1).casefold()] if period_match else None
            if period is None and index + 1 < len(matches):
                # Look ahead in cases like "$30 or $40 per month".
                tail = sentence[matches[-1].end() :]
                tail_sep = CLAUSE_SEP.split(tail)[0] if CLAUSE_SEP.search(tail) else tail
                tail_period = PRICE_PERIOD.search(tail_sep)
                if tail_period and not _subject_tokens(sentence[match.end() : matches[-1].start()]):
                    period = PERIOD_CANON[tail_period.group(1).casefold()]
            local_tokens = _subject_tokens(f"{before} {after_local}")
            subject = local_tokens or lead_subject or sec_tokens
            if not local_tokens and lead_subject:
                subject = lead_subject
            elif not subject & sec_tokens and sec_tokens and not lead_subject:
                subject = local_tokens | sec_tokens
            unit, amount = match.groups()
            price = (CURRENCIES.get(unit, unit.upper()), Decimal(amount.replace(",", "")))
            entries.append((subject, period, price))
    return entries


def price_conflict(hits: list[Hit], question: str = "") -> bool:
    """Detect genuinely conflicting prices for the same subject and period."""
    entries = [entry for hit in hits for entry in _price_mentions(hit)]
    if len(entries) < 2:
        return False
    q_tokens = _subject_tokens(question) if question.strip() else frozenset()
    if q_tokens:
        filtered = [entry for entry in entries if entry[0] & q_tokens]
        entries = filtered
    if len(entries) < 2:
        return False
    for index, (subj_a, period_a, price_a) in enumerate(entries):
        for subj_b, period_b, price_b in entries[index + 1 :]:
            if price_a == price_b:
                continue
            if period_a is not None and period_b is not None and period_a != period_b:
                continue
            if subj_a == subj_b:
                return True
            if (
                q_tokens
                and q_tokens <= subj_a
                and q_tokens <= subj_b
                and not ((subj_a ^ subj_b) & TIER_WORDS)
            ):
                return True
    return False


def retrieve(
    db: sqlite3.Connection,
    question: str,
    *,
    now: datetime | None = None,
    threshold: float | None = THRESHOLD,
    conflict: bool = False,
    covered: bool = True,
    stale: bool = False,
) -> Retrieval:
    if not question.strip():
        return Retrieval([], None, False)
    query = vectors.embeddings([question])[0]
    at = timestamp(now or utcnow())
    # Both rankings and the evidence text must describe one committed snapshot.
    db.execute("SAVEPOINT retrieve_evidence")
    try:
        keywords = dict(bm25.search(db, question, at))
        semantic = dict(vectors.search(db, query, at))
        ranking = fuse(list(keywords), list(semantic))
        hits = []
        for passage_id, score in ranking:
            row = db.execute(
                "SELECT version_id, section, body FROM approved_passages WHERE id=?",
                (passage_id,),
            ).fetchone()
            hits.append(
                Hit(
                    passage_id,
                    row["version_id"],
                    row["section"],
                    row["body"],
                    score,
                    semantic.get(passage_id),
                )
            )
    finally:
        db.execute("RELEASE retrieve_evidence")

    confidence = max((hit.cosine for hit in hits if hit.cosine is not None), default=None)
    allowed = confidence_gate(
        confidence,
        threshold,
        conflict=conflict or price_conflict(hits, question),
        covered=covered,
        stale=stale,
    )
    return Retrieval(hits, confidence, allowed)
