from typing import Annotated

from fastapi import APIRouter, Query

from ..auth import Operator
from ..config import timestamp
from ..db import Config, Database
from ..services import handoffs
from .schemas import CaseDetail, CaseList, CaseState, HandoffUpdate, QueueFilters

router = APIRouter(prefix="/handoffs", tags=["Operator"])


@router.get("")
def queue(staff: Operator, db: Database, filters: Annotated[QueueFilters, Query()]) -> CaseList:
    return handoffs.list_cases(db, filters)


@router.get("/{id}")
def case(id: str, staff: Operator, db: Database) -> CaseDetail:
    return handoffs.detail(db, id)


@router.patch("/{id}")
def change(
    id: str, staff: Operator, db: Database, config: Config, data: HandoffUpdate
) -> CaseState:
    return handoffs.update(db, id, staff.id, data, timestamp(config.now()))
