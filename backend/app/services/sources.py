import sqlite3
from uuid import uuid4

from ..api.schemas import APIError, Filters, Metadata, Preview, SourceList, Version
from ..config import Settings, timestamp
from ..retrieval.ingest import Document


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
