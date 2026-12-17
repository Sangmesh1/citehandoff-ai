from fastapi import APIRouter, Request

from ..auth import Admin, SignedIn
from ..db import Config, Database, directory
from ..services import account
from .schemas import DeleteRequest, DeletionReceipt, Profile, ProfileUpdate

router = APIRouter(prefix="/account", tags=["Account"])


def attach_directory(request: Request, db: Database) -> None:
    path = directory(request.app.state.settings.db_path)
    db.execute("ATTACH DATABASE ? AS registry", (str(path),))


@router.get("")
def read_profile(staff: SignedIn, db: Database, config: Config, request: Request) -> Profile:
    attach_directory(request, db)
    return account.profile(db, config, staff)


@router.patch("")
def update_profile(
    data: ProfileUpdate, staff: SignedIn, db: Database, config: Config, request: Request
) -> Profile:
    attach_directory(request, db)
    return account.update(db, config, staff, data)


@router.post("/delete-request", status_code=202)
def delete_request(
    data: DeleteRequest, staff: Admin, db: Database, config: Config, request: Request
) -> DeletionReceipt:
    attach_directory(request, db)
    return account.request_deletion(db, config, staff, data.password)
