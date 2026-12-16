"""Literal keyword search over the published FTS5 index."""

import re
import sqlite3


def search(db: sqlite3.Connection, question: str, at: str) -> list[tuple[int, float]]:
    # Quote terms separately. Search input must never become an FTS expression.
    terms = dict.fromkeys(re.findall(r"[^\W_]+", question, re.UNICODE))
    if not terms:
        return []
    match = " OR ".join(f'"{term}"' for term in terms)
    rows = db.execute(
        """SELECT p.id, bm25(passage_fts) AS score
           FROM passage_fts JOIN approved_passages p ON p.id = passage_fts.rowid
           WHERE passage_fts MATCH ? AND (p.expires_at IS NULL OR p.expires_at > ?)
           ORDER BY score ASC, p.id ASC LIMIT 10""",
        (match, at),
    )
    return [(row["id"], row["score"]) for row in rows]
