"""Account changes use the authenticated business database and its attached directory."""

import sqlite3
from uuid import uuid4

from argon2.exceptions import VerificationError

from ..api.schemas import APIError, DeletionReceipt, Profile, ProfileUpdate
from ..auth import Staff, passwords, verify_session
from ..config import Settings, timestamp
from ..pricing import PRICES


def profile(db: sqlite3.Connection, config: Settings, staff: Staff) -> Profile:
    key = config.workspace_id or "default"
    row = db.execute(
        """SELECT s.username, a.email, coalesce(p.display_name,s.username) AS display_name,
                  coalesce(b.region,'IN') AS region, coalesce(b.plan,'free') AS plan,
                  d.id AS request_id, d.requested_at
           FROM staff s
           LEFT JOIN registry.staff_profiles p ON p.workspace_id=:key AND p.staff_id=s.id
           LEFT JOIN registry.accounts a ON a.business_id=:key AND a.username=s.username
           LEFT JOIN registry.businesses b ON b.id=:key
           LEFT JOIN registry.deletion_requests d ON d.workspace_id=:key AND d.status='pending'
           WHERE s.id=:staff""",
        {"key": key, "staff": staff.id},
    ).fetchone()
    receipt = None
    if row["request_id"]:
        receipt = DeletionReceipt(request_id=row["request_id"], requested_at=row["requested_at"])
    return Profile(
        staff_id=staff.id,
        role=staff.role,
        workspace_id=key,
        username=row["username"],
        email=row["email"],
        display_name=row["display_name"],
        region=row["region"],
        currency=PRICES[row["region"]][0],
        plan=row["plan"],
        deletion_request=receipt,
    )


def update(db: sqlite3.Connection, config: Settings, staff: Staff, data: ProfileUpdate) -> Profile:
    key = config.workspace_id or "default"
    # Only a workspace admin may change preferences shared by other staff.
    with db:
        db.execute("BEGIN IMMEDIATE")
        staff = verify_session(db, config, staff.token_hash)
        if data.region or data.currency or data.plan:
            if staff.role != "admin":
                raise APIError(
                    403, "admin_required", "Only admins can change workspace preferences."
                )
            region = data.region
            if data.currency:
                region = next(k for k, prices in PRICES.items() if prices[0] == data.currency)
            if not config.workspace_id:
                # The original CLI business has no directory entry until its first edit.
                db.execute("""INSERT OR IGNORE INTO registry.businesses(id,region,plan)
                              VALUES('default','IN','free')""")
            changed = db.execute(
                """UPDATE registry.businesses SET region=coalesce(?,region), plan=coalesce(?,plan)
                   WHERE id=?""",
                (region, data.plan, key),
            )
            if changed.rowcount != 1:
                raise APIError(404, "workspace_not_found", "This workspace is unavailable.")
        if data.display_name is not None:
            db.execute(
                """INSERT INTO registry.staff_profiles(workspace_id,staff_id,display_name)
                   VALUES(?,?,?) ON CONFLICT(workspace_id,staff_id)
                   DO UPDATE SET display_name=excluded.display_name""",
                (key, staff.id, data.display_name),
            )
        return profile(db, config, staff)


def request_deletion(
    db: sqlite3.Connection, config: Settings, staff: Staff, password: str
) -> DeletionReceipt:
    # Run Argon2 before taking the shared directory's write lock.
    password_hash = db.execute(
        "SELECT password_hash FROM staff WHERE id=?", (staff.id,)
    ).fetchone()[0]
    try:
        passwords.verify(password_hash, password)
    except VerificationError as exc:
        raise APIError(403, "invalid_password", "Check your current password.", "password") from exc

    with db:
        db.execute("BEGIN IMMEDIATE")
        current = verify_session(db, config, staff.token_hash)
        if (
            current != staff
            or current.role != "admin"
            or not db.execute(
                "SELECT 1 FROM staff WHERE id=? AND password_hash=?", (staff.id, password_hash)
            ).fetchone()
        ):
            raise APIError(403, "admin_required", "Administrator verification failed.")
        receipt = DeletionReceipt(request_id=uuid4().hex, requested_at=timestamp(config.now()))
        inserted = db.execute(
            """INSERT INTO registry.deletion_requests(id,workspace_id,requested_by,requested_at,status)
               VALUES(?,?,?,?,'pending')
               ON CONFLICT(workspace_id) WHERE status='pending' DO NOTHING""",
            (receipt.request_id, config.workspace_id or "default", staff.id, receipt.requested_at),
        )
        if not inserted.rowcount:
            raise APIError(409, "deletion_pending", "A deletion request is already pending.")
        db.execute("DELETE FROM staff_sessions WHERE staff_id=?", (staff.id,))
        return receipt
