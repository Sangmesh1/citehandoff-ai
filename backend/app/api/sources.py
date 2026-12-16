from typing import Annotated

from fastapi import APIRouter, Form, Query

from ..auth import Admin
from ..db import Config, Database
from ..retrieval.ingest import extract, extract_faq
from ..services.sources import list_sources, preview, save_draft
from .schemas import FAQ, Filters, Preview, SourceList, Upload, Version

router = APIRouter(prefix="/sources", tags=["Sources"])


@router.post("/uploads", status_code=201)
def upload(
    staff: Admin,
    db: Database,
    config: Config,
    data: Annotated[Upload, Form(media_type="multipart/form-data")],
) -> Version:
    return save_draft(db, config, staff.id, data, extract(data.file))


@router.post("/faqs", status_code=201)
def create_faq(staff: Admin, db: Database, config: Config, data: FAQ) -> Version:
    return save_draft(db, config, staff.id, data, extract_faq(data))


@router.get("")
def sources(staff: Admin, db: Database, filters: Annotated[Filters, Query()]) -> SourceList:
    return list_sources(db, filters)


@router.get("/versions/{id}")
def version(id: str, staff: Admin, db: Database) -> Preview:
    return preview(db, id)
