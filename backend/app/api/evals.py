from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import Field

from ..auth import Operator
from ..db import Config, Database
from ..services import evals
from .schemas import Input, Text

router = APIRouter(prefix="/evals/runs", tags=["Operator"])


class StartRun(Input):
    suite: Literal["support-v1"]


class RunFilters(Input):
    status: Literal["queued", "running", "completed", "failed"] | None = None
    cursor: Annotated[Text, Field(max_length=100)] | None = None
    limit: int = Field(default=25, ge=1, le=100)


@router.post("", status_code=202)
def start(data: StartRun, staff: Operator, db: Database, config: Config, request: Request) -> dict:
    return evals.enqueue(db, config, staff.id, request.app.state.eval_worker)


@router.get("")
def runs(staff: Operator, db: Database, filters: Annotated[RunFilters, Query()]) -> dict:
    return evals.list_runs(db, filters)


@router.get("/{id}")
def detail(id: str, staff: Operator, db: Database) -> dict:
    return evals.report(db, id)
