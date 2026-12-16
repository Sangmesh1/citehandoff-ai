"""Measure local inference without recording messages, model output or contact data."""

import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from time import perf_counter
from uuid import uuid4

from ..config import Settings, timestamp

EMBEDDER = "all-MiniLM-L6-v2"
SELECTOR = "Qwen3-1.7B"


@dataclass(frozen=True)
class Owner:
    db: sqlite3.Connection
    config: Settings
    conversation_id: str | None
    version_id: str | None
    run_id: str | None


@dataclass
class Tokens:
    inputs: int | None = None
    outputs: int | None = None


_owner = ContextVar[Owner | None]("usage_owner", default=None)
_tokens = ContextVar[Tokens | None]("model_counts", default=None)


@contextmanager
def scope(db, config, *, conversation_id=None, version_id=None, run_id=None):
    # Evaluation owns all model work in its disposable database, including indexing.
    outer = _owner.get()
    if outer and outer.run_id:
        yield
        return
    if sum(x is not None for x in (conversation_id, version_id, run_id)) != 1:
        raise ValueError("A model call needs one owner")
    token = _owner.set(Owner(db, config, conversation_id, version_id, run_id))
    try:
        yield
    finally:
        _owner.reset(token)


def embedding_window(size: int) -> None:
    counts = _tokens.get()
    if counts is not None:
        counts.inputs = (counts.inputs or 0) + size
        counts.outputs = 0


def cost(inputs, outputs, input_rate, output_rate) -> int | None:
    if None in (inputs, outputs, input_rate, output_rate):
        return None
    # USD per million tokens is numerically equal to microdollars per token.
    total = inputs * Decimal(str(input_rate)) + outputs * Decimal(str(output_rate))
    return int(total.to_integral_value(rounding=ROUND_HALF_UP))


@contextmanager
def call(operation: str, model: str, effort: str, *, rates=None):
    owner = _owner.get()
    counts = Tokens()
    if owner is None:  # Standalone calibration and model setup have no business owner.
        yield counts
        return
    if rates is None:
        rates = (0, 0) if model in (EMBEDDER, SELECTOR) else (None, None)
    call_id = uuid4().hex
    db = owner.db
    with db:
        db.execute(
            """INSERT INTO usage_events(id,call_id,conversation_id,version_id,run_id,
                operation,model,effort,input_rate,output_rate,status,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,'running',?)""",
            (
                uuid4().hex,
                call_id,
                owner.conversation_id,
                owner.version_id,
                owner.run_id,
                operation,
                model,
                effort,
                *rates,
                timestamp(owner.config.now()),
            ),
        )
    token = _tokens.set(counts)
    status = "failed"
    started = perf_counter()
    try:
        yield counts
        status = "completed"
    finally:
        _tokens.reset(token)
        elapsed = round(1000 * (perf_counter() - started))
        with db:
            db.execute(
                """UPDATE usage_events SET input_tokens=?,output_tokens=?,cost_microusd=?,
                   status=?,latency_ms=? WHERE call_id=?""",
                (
                    counts.inputs,
                    counts.outputs,
                    cost(counts.inputs, counts.outputs, *rates),
                    status,
                    elapsed,
                    call_id,
                ),
            )


def report(db: sqlite3.Connection, start: date, end: date, model: str | None) -> dict:
    # A single read snapshot keeps counts and costs consistent during concurrent runs.
    params = {"start": start.isoformat(), "end": end.isoformat(), "model": model}
    window = "created_at >= :start AND created_at < :end"
    db.execute("SAVEPOINT metrics_report")
    try:
        conversations = db.execute(
            f"SELECT COUNT(DISTINCT conversation_id) FROM turns WHERE {window}", params
        ).fetchone()[0]
        reasons = dict(
            db.execute(
                f"SELECT reason,COUNT(*) FROM handoffs WHERE {window} GROUP BY reason", params
            )
        )
        leads, closed = db.execute(
            f"SELECT COUNT(*),COALESCE(SUM(off_hours),0) FROM leads WHERE {window}", params
        ).fetchone()
        selection = f"FROM usage_events WHERE {window} AND (:model IS NULL OR model=:model)"
        daily = db.execute(
            """SELECT substr(created_at,1,10) AS date,model,COUNT(*) AS calls,
                CASE WHEN COUNT(input_tokens)=COUNT(*) THEN SUM(input_tokens) END AS input_tokens,
                CASE WHEN COUNT(output_tokens)=COUNT(*) THEN SUM(output_tokens) END AS output_tokens,
                CASE WHEN COUNT(cost_microusd)=COUNT(*) THEN SUM(cost_microusd) END AS cost_microusd
            """
            + selection
            + " GROUP BY date,model ORDER BY date,model",
            params,
        ).fetchall()
        groups = db.execute(
            """SELECT CASE WHEN run_id IS NOT NULL THEN 'eval' WHEN version_id IS NOT NULL
                     THEN 'index' ELSE 'chat' END AS kind,
                   COUNT(*)-COUNT(cost_microusd) AS missing, SUM(cost_microusd) AS total
            """
            + selection
            + " GROUP BY kind",
            params,
        ).fetchall()
    finally:
        db.execute("RELEASE metrics_report")
    totals = {"chat": 0, "index": 0, "eval": 0}
    for row in groups:
        totals[row["kind"]] = None if row["missing"] else row["total"]
    live = totals["chat"]
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "conversations": conversations,
        "handoffs_by_reason": reasons,
        "leads": leads,
        "off_hours_leads": closed,
        "usage": [dict(row) for row in daily],
        **{f"{kind}_cost_microusd": amount for kind, amount in totals.items()},
        "cost_per_conversation_microusd": live / conversations
        if conversations and live is not None
        else None,
        "incomplete_calls": sum(row["missing"] for row in groups),
    }
