from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import Field, field_validator

from ..auth import Operator
from ..db import Database
from ..services import usage
from .schemas import APIError, Input, Text

router = APIRouter(tags=["Operator"])


class Window(Input):
    start: date = Field(alias="from")
    to: date
    model: Annotated[Text, Field(max_length=150)] | None = None

    @field_validator("start", "to", mode="before")
    @classmethod
    def iso_date(cls, value):
        if (
            not isinstance(value, str)
            or len(value) != 10
            or date.fromisoformat(value).isoformat() != value
        ):
            raise ValueError("Expected a UTC calendar date")
        return value


@router.get("/metrics")
def metrics(staff: Operator, db: Database, filters: Annotated[Window, Query()]) -> dict:
    if filters.start >= filters.to:
        raise APIError(422, "invalid_window", "Choose an end date after the start date.", "to")
    return usage.report(db, filters.start, filters.to, filters.model)
