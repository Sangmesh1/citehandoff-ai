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


def _price_conflict(hits: list[Hit]) -> bool:
    # Be conservative about different explicit prices. Later claim verification
    # must still check the product, terms, exceptions and non-price contradictions.
    amounts = set()
    for hit in hits:
        for unit, amount in PRICE.findall(hit.body):
            amounts.add((CURRENCIES.get(unit, unit.upper()), Decimal(amount.replace(",", ""))))
    return len(amounts) > 1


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
        conflict=conflict or _price_conflict(hits),
        covered=covered,
        stale=stale,
    )
    return Retrieval(hits, confidence, allowed)
