import sqlite3
from uuid import uuid4

from ..api.schemas import (
    APIError,
    Filters,
    Metadata,
    Preview,
    Publish,
    Published,
    Retired,
    SourceList,
    Version,
)
from ..config import Settings, timestamp
from ..retrieval import vectors
from ..retrieval.ingest import Document
from . import usage


def save_draft(
    db: sqlite3.Connection,
    config: Settings,
    author: str,
    metadata: Metadata,
    document: Document,
) -> Version:
    now = config.now()
    if metadata.expires_at and metadata.expires_at <= now:
        raise APIError(422, "invalid_expiry", "Choose a future expiration date.", "expires_at")
    expires = timestamp(metadata.expires_at) if metadata.expires_at else None
    source_id = metadata.source_id or uuid4().hex
    version_id = uuid4().hex

    # Take the write lock only after extraction. A second writer must see the new revision.
    with db:
        db.execute("BEGIN IMMEDIATE")
        if metadata.source_id:
            source = db.execute("SELECT title FROM sources WHERE id=?", (source_id,)).fetchone()
            if not source:
                raise APIError(404, "source_not_found", "Source not found.")
            if source["title"] != metadata.title:
                raise APIError(
                    409, "title_conflict", "Keep the original title for a new revision.", "title"
                )
        else:
            db.execute(
                "INSERT INTO sources (id,title,created_at) VALUES (?,?,?)",
                (source_id, metadata.title, timestamp(now)),
            )
        revision = db.execute(
            "SELECT coalesce(max(revision),0) + 1 FROM source_versions WHERE source_id=?",
            (source_id,),
        ).fetchone()[0]
        db.execute(
            """INSERT INTO source_versions
               (id, source_id, revision, kind, content_hash, created_by, created_at, expires_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                version_id,
                source_id,
                revision,
                document.kind,
                document.digest,
                author,
                timestamp(now),
                expires,
            ),
        )
        db.executemany(
            "INSERT INTO passages (version_id, ordinal, section, body) VALUES (?,?,?,?)",
            (
                (version_id, n, section, body)
                for n, (section, body) in enumerate(document.passages, 1)
            ),
        )
    return Version(source_id=source_id, version_id=version_id, revision=revision, state="draft")


def list_sources(db: sqlite3.Connection, filters: Filters) -> SourceList:
    before = None
    if filters.cursor:
        last = db.execute(
            "SELECT rowid FROM source_versions WHERE id=?", (filters.cursor,)
        ).fetchone()
        if last is None:
            raise APIError(422, "invalid_cursor", "Choose a valid page cursor.", "cursor")
        before = last[0]
    rows = db.execute(
        """SELECT v.source_id, s.title, v.id AS version_id, v.revision, v.state, v.expires_at
           FROM source_versions v JOIN sources s ON v.source_id = s.id
           WHERE (:before IS NULL OR v.rowid < :before) AND (:state IS NULL OR v.state = :state)
           ORDER BY v.rowid DESC LIMIT :count""",
        {"before": before, "state": filters.state, "count": filters.limit + 1},
    ).fetchall()
    more = len(rows) > filters.limit
    return SourceList(
        items=[dict(row) for row in rows[: filters.limit]],
        next_cursor=rows[filters.limit - 1]["version_id"] if more else None,
    )


def preview(db: sqlite3.Connection, version_id: str) -> Preview:
    version = db.execute("SELECT state FROM source_versions WHERE id=?", (version_id,)).fetchone()
    if not version:
        raise APIError(404, "version_not_found", "Source version not found.")
    passages = db.execute(
        "SELECT id, section, body FROM passages WHERE version_id=? ORDER BY ordinal", (version_id,)
    )
    return Preview(
        version_id=version_id, state=version["state"], passages=[dict(p) for p in passages]
    )


def _candidate(db: sqlite3.Connection, version_id: str, revision: int, at: str) -> str:
    row = db.execute(
        """SELECT v.*, (SELECT max(revision) FROM source_versions WHERE source_id=v.source_id) AS latest
           FROM source_versions v WHERE v.id=?""",
        (version_id,),
    ).fetchone()
    if not row:
        raise APIError(404, "version_not_found", "Source version not found.")
    if row["state"] != "draft" or row["revision"] != revision or row["latest"] != revision:
        raise APIError(409, "stale_revision", "Review and approve the newest draft.")
    if row["expires_at"] and row["expires_at"] <= at:
        raise APIError(
            422, "expired", "This draft has expired. Create a new revision.", "expires_at"
        )
    return row["source_id"]


def _withdraw(db: sqlite3.Connection, version_id: str) -> None:
    # Keep the original passages and approval metadata for staff review.
    db.execute(
        "DELETE FROM passage_fts WHERE rowid IN (SELECT id FROM passages WHERE version_id=?)",
        (version_id,),
    )
    db.execute(
        "DELETE FROM passage_vectors WHERE passage_id IN (SELECT id FROM passages WHERE version_id=?)",
        (version_id,),
    )
    db.execute("UPDATE source_versions SET state='retired' WHERE id=?", (version_id,))


def publish(
    db: sqlite3.Connection, config: Settings, author: str, version_id: str, request: Publish
) -> Published:
    if not request.approved:
        raise APIError(422, "approval_required", "Review and approve the draft first.", "approved")
    _candidate(db, version_id, request.expected_revision, timestamp(config.now()))
    # Passage content is immutable. Run the expensive model outside the write lock.
    passages = db.execute(
        "SELECT id, section, body FROM passages WHERE version_id=? ORDER BY ordinal",
        (version_id,),
    ).fetchall()
    if not passages:
        raise APIError(422, "empty_version", "A draft must contain readable passages.")
    try:
        with usage.scope(db, config, version_id=version_id):
            matrix = vectors.embeddings([f"{p['section']}\n{p['body']}" for p in passages])
    except Exception as exc:
        raise APIError(
            503,
            "indexing_failed",
            "Could not build the search index. Check the local model and retry.",
        ) from exc

    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            at = timestamp(config.now())
            source = _candidate(db, version_id, request.expected_revision, at)
            previous = db.execute(
                "SELECT id FROM source_versions WHERE source_id=? AND state='published'", (source,)
            ).fetchone()
            if previous:
                _withdraw(db, previous["id"])
            db.executemany("INSERT INTO passage_fts(rowid, section, body) VALUES (?,?,?)", passages)
            db.executemany(
                """INSERT INTO passage_vectors(passage_id, model, dimensions, embedding)
                   VALUES (?,?,?,?)""",
                (
                    (p["id"], vectors.MODEL, vectors.DIMENSIONS, vector.tobytes())
                    for p, vector in zip(passages, matrix, strict=True)
                ),
            )
            db.execute(
                """UPDATE source_versions SET state='published', approved_by=?, published_at=?
                   WHERE id=?""",
                (author, at, version_id),
            )
    except sqlite3.Error as exc:
        raise APIError(
            503, "indexing_failed", "Publication failed. The search index is unchanged."
        ) from exc
    return Published(version_id=version_id, indexed=len(passages))


def retire(db: sqlite3.Connection, version_id: str) -> Retired:
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT state FROM source_versions WHERE id=?", (version_id,)).fetchone()
        if not row:
            raise APIError(404, "version_not_found", "Source version not found.")
        if row["state"] != "published":
            raise APIError(409, "not_published", "Only a published version can be retired.")
        _withdraw(db, version_id)
    return Retired(version_id=version_id)
