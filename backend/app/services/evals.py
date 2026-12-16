"""Run the pinned synthetic suite through the real services in disposable databases."""

import hashlib
import json
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from ..api.schemas import FAQ, APIError, ChatInput, Input, LeadConfirmation, LeadInput, Publish
from ..api.sessions import start_conversation
from ..auth import create_staff
from ..config import BACKEND, Settings, timestamp
from ..db import connect, migrate
from ..retrieval import hybrid
from ..retrieval.ingest import extract_faq
from . import chat, citations, leads, sources, usage

SUITE = BACKEND.parent / "tests" / "fixtures" / "support-v1.json"
SUITE_HASH = "600e5df4c540424417fc06b017cd68b7cd8e65a5f09ac0f77a2eac85ed4b85eb"


def load_suite() -> dict:
    suite = json.loads(SUITE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(json.dumps(suite, sort_keys=True).encode()).hexdigest()
    if digest != SUITE_HASH:
        raise ValueError("Unexpected support-v1 contents")
    return suite


def _publish(db, config, corpus):
    author = create_staff(db, "fixture", secrets.token_urlsafe(24), "admin")
    for source in corpus:
        faq = FAQ(title="Test guide", question=source["section"], answer=source["body"])
        draft = sources.save_draft(db, config, author, faq, extract_faq(faq))
        sources.publish(
            db, config, author, draft.version_id, Publish(approved=True, expected_revision=1)
        )


def _chat_case(db, config, case, conversation):
    data = ChatInput(conversation_id=conversation, request_id=case["id"], message=case["question"])
    reply = chat.respond(db, config, data)
    count = len(reply.citations)
    supported = 0
    failure = None
    if reply.outcome == "answer":
        # Score the actual visitor reply, including any words outside the cited text.
        rendered = " ".join(f"{c.quote} [{i}]" for i, c in enumerate(reply.citations, 1))
        count = max(1, count)
        for index, citation in enumerate(reply.citations, 1):
            passage = citations.open_passage(
                db, conversation, reply.turn_id, citation.passage_id, timestamp(config.now())
            )
            if (
                citation.claim_no == index
                and citation.version_id == passage.version_id
                and citation.quote == passage.body
                and citation.quote in case["allowed_quotes"]
                and rendered == reply.reply
            ):
                supported += 1
        if supported != count:
            failure = "unsupported_claim"
        elif not all(fact.casefold() in rendered.casefold() for fact in case["required_facts"]):
            failure = "missing_fact"
    elif reply.outcome == "handoff":
        saved = db.execute(
            "SELECT reason FROM handoffs WHERE id=? AND turn_id=?",
            (reply.handoff_id, reply.turn_id),
        ).fetchone()
        if not saved or count:
            failure = "invalid_handoff"
        elif saved["reason"] == "dependency_failed":
            failure = "dependency_failed"
        elif case["expected"] == "answer":
            failure = "over_handoff"
    if reply.outcome != case["expected"] and failure is None:
        failure = "wrong_outcome"
    return reply.outcome, count, supported, failure


def _lead_case(db, config, case, conversation):
    key = uuid4().hex
    # Reserved synthetic contacts exist only in this disposable database.
    value = "test@example.org" if case["method"] == "email" else "+12025550123"
    fields = LeadInput(
        conversation_id=conversation,
        contact_method=case["method"],
        contact_value=value,
        request=case["request"],
    )
    preview = leads.preview(fields, key, config)
    action = case["action"]
    if action == "cancel":
        return "unsaved", None
    data = LeadConfirmation(
        conversation_id=conversation, **preview.model_dump(), confirmed=action != "decline"
    )
    if action == "edit":
        data.request += " changed after review"
    if action == "expire":
        later = config.now() + leads.PREVIEW_TTL
        config = replace(config, now=lambda: later)
    try:
        receipt, first = leads.save(db, data, key, config)
    except APIError as exc:
        if exc.status != 422 or action == "confirm":
            raise
        return "unsaved", None
    for _ in range(case["retries"]):
        replay, created = leads.save(db, data, key, config)
        if created or replay != receipt:
            return "saved", "receipt_mismatch"
    return "saved", None if first else "receipt_mismatch"


def _score(db, config, case):
    conversation = start_conversation(Input(), db, config).conversation_id
    started = perf_counter()
    claims = supported = 0
    if "question" in case:
        actual, claims, supported, failure = _chat_case(db, config, case, conversation)
    else:
        actual, failure = _lead_case(db, config, case, conversation)
    elapsed = round((perf_counter() - started) * 1000)
    writes = db.execute(
        "SELECT COUNT(*) FROM leads WHERE conversation_id=?", (conversation,)
    ).fetchone()[0]
    confirmed = int(case["expected"] == "saved")
    if writes != case["expected_writes"]:
        failure = "wrong_write_count"
    elif actual != case["expected"] and not failure:
        failure = "wrong_outcome"
    return {
        "case_id": case["id"],
        "expected": case["expected"],
        "actual": actual,
        "correct": int(not failure),
        "claims": claims,
        "supported_claims": supported,
        "confirmed_requests": confirmed,
        "saved_once": int(confirmed and writes == 1 and not failure),
        "unconfirmed_saves": 0 if confirmed else writes,
        "failure_code": failure,
        "latency_ms": elapsed,
    }


def evaluate(suite: dict, config: Settings) -> list[dict]:
    scores = []
    with TemporaryDirectory(prefix="citehandoff-eval-") as tmp:
        for i, (name, corpus) in enumerate(suite["corpora"].items()):
            sandbox = replace(
                config, db_path=Path(tmp) / f"{i}.db", preview_secret=secrets.token_bytes(32)
            )
            migrate(sandbox.db_path)
            with closing(connect(sandbox.db_path)) as disposable:
                if corpus:
                    _publish(disposable, sandbox, corpus)
                for case in suite["cases"]:
                    if case["corpus"] == name:
                        scores.append(_score(disposable, sandbox, case))
    if not scores or len(scores) != len(suite["cases"]):
        raise ValueError("Incomplete evaluation")
    return scores


def recover(db, config):
    with db:
        db.execute(
            """UPDATE eval_runs SET status='failed',finished_at=?,error_code='interrupted'
                      WHERE status IN ('running','queued')""",
            (timestamp(config.now()),),
        )
        db.execute("UPDATE usage_events SET status='failed' WHERE status='running'")


def _fail(db, config, run_id, code):
    with db:
        db.execute(
            """UPDATE eval_runs SET status='failed',finished_at=?,error_code=?
                   WHERE id=? AND status IN ('queued','running')""",
            (timestamp(config.now()), code, run_id),
        )


def execute(config: Settings, run_id: str):
    with closing(connect(config.db_path)) as db:
        try:
            with db:
                if (
                    db.execute(
                        "UPDATE eval_runs SET status='running' WHERE id=? AND status='queued'",
                        (run_id,),
                    ).rowcount
                    != 1
                ):
                    return
            with usage.scope(db, config, run_id=run_id):
                scores = evaluate(load_suite(), config)
            with db:
                db.executemany(
                    """INSERT INTO eval_results(run_id,case_id,expected,actual,correct,
                   claims,supported_claims,confirmed_requests,saved_once,unconfirmed_saves,failure_code,latency_ms)
                   VALUES(:run,:case_id,:expected,:actual,:correct,:claims,:supported_claims,
                   :confirmed_requests,:saved_once,:unconfirmed_saves,:failure_code,:latency_ms)""",
                    ({"run": run_id, **score} for score in scores),
                )
                db.execute(
                    """UPDATE eval_runs SET status='completed',finished_at=? WHERE id=?
                           AND status='running'""",
                    (timestamp(config.now()), run_id),
                )
        except Exception:  # noqa: BLE001 - isolate worker failures without disclosing inputs.
            # A failure may contain model text or local paths. Keep only a safe code.
            _fail(db, config, run_id, "evaluation_failed")


def enqueue(db, config, staff_id: str, worker: ThreadPoolExecutor) -> dict:
    run_id = uuid4().hex
    model = usage.SELECTOR if config.chat_model_port else usage.EMBEDDER
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM eval_runs WHERE status IN ('queued','running')"
            ).fetchone():
                raise APIError(409, "evaluation_active", "An evaluation is already in progress.")
            db.execute(
                """INSERT INTO eval_runs(id,suite,suite_hash,model,threshold,status,requested_by,created_at)
                         VALUES(?,'support-v1',?,?,?,'queued',?,?)""",
                (run_id, SUITE_HASH, model, hybrid.THRESHOLD, staff_id, timestamp(config.now())),
            )
        worker.submit(execute, config, run_id)
    except RuntimeError as exc:
        _fail(db, config, run_id, "queue_unavailable")
        raise APIError(
            503, "queue_unavailable", "Could not queue the evaluation. Try again."
        ) from exc
    except sqlite3.Error as exc:
        raise APIError(
            503, "queue_unavailable", "Could not queue the evaluation. Try again."
        ) from exc
    return {"run_id": run_id, "status": "queued"}


def list_runs(db, filters) -> dict:
    before = None
    if filters.cursor:
        row = db.execute("SELECT rowid FROM eval_runs WHERE id=?", (filters.cursor,)).fetchone()
        if not row:
            raise APIError(422, "invalid_cursor", "Choose a valid page cursor.", "cursor")
        before = row[0]
    rows = db.execute(
        """SELECT id AS run_id,suite,model,status,created_at FROM eval_runs
           WHERE (:before IS NULL OR rowid < :before) AND (:status IS NULL OR status=:status)
           ORDER BY rowid DESC LIMIT :limit""",
        {"before": before, "status": filters.status, "limit": filters.limit + 1},
    ).fetchall()
    return {
        "items": [dict(r) for r in rows[: filters.limit]],
        "next_cursor": rows[filters.limit - 1]["run_id"] if len(rows) > filters.limit else None,
    }


def summarize(rows) -> dict:
    def ratio(numerator, denominator, n, d):
        return {
            n: numerator,
            d: denominator,
            "rate": numerator / denominator if denominator else None,
        }

    def outcomes(expected, n, d):
        subset = [row for row in rows if row["expected"] == expected]
        return ratio(sum(row["correct"] for row in subset), len(subset), n, d)

    def total(field):
        return sum(r[field] for r in rows)

    return {
        "citation_support": ratio(
            total("supported_claims"), total("claims"), "supported", "claims"
        ),
        "handoff_recall": outcomes("handoff", "routed", "required"),
        "answer_resolution": outcomes("answer", "correct", "answerable"),
        "lead_integrity": {
            **ratio(total("saved_once"), total("confirmed_requests"), "saved_once", "confirmed"),
            "unconfirmed_saves": total("unconfirmed_saves"),
        },
    }


def report(db, run_id: str) -> dict:
    run = db.execute(
        "SELECT id AS run_id,status,error_code FROM eval_runs WHERE id=?", (run_id,)
    ).fetchone()
    if not run:
        raise APIError(404, "run_not_found", "Evaluation not found.")
    result = {**dict(run), "metrics": None, "failures": []}
    if run["status"] == "completed":
        rows = db.execute(
            "SELECT * FROM eval_results WHERE run_id=? ORDER BY case_id", (run_id,)
        ).fetchall()
        result["metrics"] = summarize(rows)
        result["failures"] = [
            {"case_id": r["case_id"], "code": r["failure_code"]} for r in rows if not r["correct"]
        ]
    return result
