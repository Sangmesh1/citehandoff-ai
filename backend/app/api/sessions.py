from fastapi import APIRouter, Response

from ..auth import SignedIn, login
from ..db import Config, Database
from .schemas import Login, Session

router = APIRouter(prefix="/sessions", tags=["Staff"])


@router.post("", status_code=201)
def sign_in(account: Login, db: Database, config: Config) -> Session:
    return login(account, db, config)


@router.delete("/current", status_code=204)
def sign_out(staff: SignedIn, db: Database) -> Response:
    with db:
        db.execute("DELETE FROM staff_sessions WHERE token_hash = ?", (staff.token_hash,))
    return Response(status_code=204)
