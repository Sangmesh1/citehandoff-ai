"""Queue writes share the caller's transaction with chat. Claims use a short write lock."""

import sqlite3
from uuid import uuid4

from ..api.schemas import APIError, CaseDetail, CaseList, CaseState, HandoffUpdate, QueueFilters
from ..contacts import redact_contacts
from .leads import public_exchange


def enqueue(db: sqlite3.Connection, turn_id: str, reason: str, at: str) -> str:
    case_id = uuid4().hex
    db.execute(
        "INSERT INTO handoffs(id,turn_id,reason,created_at) VALUES (?,?,?,?)",
        (case_id, turn_id, reason, at),
    )
    return case_id


def list_cases(db: sqlite3.Connection, filters: QueueFilters) -> CaseList:
    after = 0
    if filters.cursor:
        cursor = db.execute("SELECT rowid FROM handoffs WHERE id=?", (filters.cursor,)).fetchone()
        if not cursor:
            raise APIError(422, "invalid_cursor", "Choose a valid page cursor.", "cursor")
        after = cursor[0]
    rows = db.execute(
        """SELECT id,turn_id,status,reason,assignee_id FROM handoffs
           WHERE rowid > :after AND (:status IS NULL OR status = :status)
           ORDER BY rowid LIMIT :limit""",
        {"after": after, "status": filters.status, "limit": filters.limit + 1},
    ).fetchall()
    return CaseList(
        items=[dict(r) for r in rows[: filters.limit]],
        next_cursor=rows[filters.limit - 1]["id"] if len(rows) > filters.limit else None,
    )


def _case(db: sqlite3.Connection, case_id: str) -> sqlite3.Row:
    case = db.execute("SELECT * FROM handoffs WHERE id=?", (case_id,)).fetchone()
    if not case:
        raise APIError(404, "case_not_found", "Case not found.")
    return case


def detail(db: sqlite3.Connection, case_id: str) -> CaseDetail:
    case = _case(db, case_id)
    history = db.execute(
        """SELECT t.id,t.question,t.reply FROM turns t JOIN turns target
           ON t.conversation_id=target.conversation_id AND t.rowid<=target.rowid
           WHERE target.id=? ORDER BY t.rowid""",
        (case["turn_id"],),
    ).fetchall()
    # A direct escalation performs no new search. Show the preceding turn's evidence.
    evidence_turn = (
        history[-2]["id"] if case["reason"] == "requested" and len(history) > 1 else case["turn_id"]
    )
    hits = db.execute(
        """SELECT h.passage_id,p.section,p.body FROM retrieval_hits h
           JOIN passages p ON p.id=h.passage_id WHERE h.turn_id=? ORDER BY h.rank""",
        (evidence_turn,),
    )
    # Older rows may predate Unicode masking. Apply the same rule on reads.
    fields = dict(case)
    if fields["resolution"]:
        fields["resolution"] = redact_contacts(fields["resolution"])
    return CaseDetail(
        **fields,
        history=[public_exchange(r["question"], r["reply"]) for r in history],
        hits=[
            {
                "passage_id": r["passage_id"],
                "section": redact_contacts(r["section"]),
                "body": redact_contacts(r["body"]),
            }
            for r in hits
        ],
    )


def update(
    db: sqlite3.Connection,
    case_id: str,
    operator: str,
    data: HandoffUpdate,
    at: str,
) -> CaseState:
    with db:
        db.execute("BEGIN IMMEDIATE")
        case = _case(db, case_id)
        if case["status"] != data.expected_status:
            raise APIError(409, "stale_case", "This case has changed. Refresh the queue.")
        transition = (data.expected_status, data.status)
        if transition == ("open", "in_progress"):
            if data.resolution is not None:
                raise APIError(422, "unexpected_resolution", "Claim the case first.", "resolution")
            db.execute(
                "UPDATE handoffs SET status='in_progress', assignee_id=? WHERE id=?",
                (operator, case_id),
            )
        elif transition == ("in_progress", "resolved"):
            if case["assignee_id"] != operator:
                raise APIError(
                    403, "not_assigned", "Only the assigned operator can resolve this case."
                )
            if not data.resolution:
                raise APIError(422, "note_required", "Add a resolution note.", "resolution")
            db.execute(
                "UPDATE handoffs SET status='resolved',resolution=?,resolved_at=? WHERE id=?",
                (redact_contacts(data.resolution), at, case_id),
            )
        else:
            raise APIError(409, "invalid_transition", "Claim an open case before resolving it.")
        result = CaseState(**dict(_case(db, case_id)))
    return result
