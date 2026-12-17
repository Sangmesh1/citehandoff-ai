import sqlite3
from contextlib import closing
from io import BytesIO

import pytest
from app.config import MAX_FILE_BYTES
from app.db import MIGRATIONS, connect, migrate
from app.retrieval.ingest import _pdf_blocks
from PIL import Image
from playwright.sync_api import expect
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

SESSIONS = "/api/v1/sessions"
SOURCES = "/api/v1/sources"
FAQ = {"title": "Studio", "question": "Open Sundays?", "answer": "Closed on Sundays."}


def upload(client, auth, name="notes.txt", data=b"Guide", mime="text/plain", **fields):
    return client.post(
        f"{SOURCES}/uploads",
        headers=auth,
        files={"file": (name, data, mime)},
        data={"title": "Guide", **fields},
    )


def pdf(*pages):
    buffer = BytesIO()
    canvas = Canvas(buffer)
    for page in pages:
        if page:
            canvas.drawString(20, 700, page)
        else:
            canvas.drawImage(ImageReader(Image.new("RGB", (30, 30), "blue")), 20, 700)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def check_error(response, status):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "retryable", "request_id", "field"}
    assert error["code"] and error["message"] and error["request_id"]
    assert error["retryable"] is (status in (429, 503))
    assert response.headers["cache-control"] == "no-store"


def test_migrate_twice_and_check_foreign_keys(settings):
    # Start from an existing M1 database with data, then repeat the full upgrade.
    with closing(connect(settings.db_path)) as db:
        db.executescript(MIGRATIONS[0].read_text(encoding="utf-8"))
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        with db:
            db.execute(
                "INSERT INTO sources VALUES ('original','First guide','2026-01-01T00:00:00Z')"
            )
    for _ in range(2):
        migrate(settings.db_path)
        with closing(connect(settings.db_path)) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 6
            assert (
                db.execute("SELECT title FROM sources WHERE id='original'").fetchone()[
                    0
                ]
                == "First guide"
            )
            assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'passage_fts_*'"
                )
            } == {
                "staff",
                "staff_sessions",
                "sources",
                "source_versions",
                "passages",
                "passage_fts",
                "passage_vectors",
                "conversations",
                "turns",
                "retrieval_hits",
                "citations",
                "handoffs",
                "leads",
                "eval_runs",
                "eval_results",
                "usage_events",
            }
            with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
                db.execute(
                    "INSERT INTO passages(version_id,ordinal,section,body) VALUES ('absent',1,'a','b')"
                )


def test_staff_access_matrix(client, db, sign_in, password):
    check_error(upload(client, {}), 401)
    check_error(
        client.post(SESSIONS, json={"username": "admin", "password": password + "!"}),
        401,
    )
    check_error(
        client.post(
            SESSIONS, json={"username": "admin", "password": password, "role": "admin"}
        ),
        422,
    )
    expired = sign_in()
    with db:
        db.execute("UPDATE staff_sessions SET expires_at='2026-12-16T09:00:00Z'")
    check_error(upload(client, expired), 401)
    operator = sign_in("operator")
    check_error(upload(client, operator), 403)
    check_error(client.get(SOURCES, headers=operator), 403)
    check_error(client.post(f"{SOURCES}/faqs", headers=operator, json=FAQ), 403)
    admin = sign_in()
    stored = db.execute(
        "SELECT password_hash FROM staff WHERE role='admin'"
    ).fetchone()[0]
    assert stored.startswith("$argon2id$") and password not in stored
    token = admin["Authorization"].split()[1]
    assert not db.execute(
        "SELECT 1 FROM staff_sessions WHERE token_hash=?", (token,)
    ).fetchone()
    created = upload(client, admin)
    assert created.status_code == 201
    check_error(
        client.get(
            f"{SOURCES}/versions/{created.json()['version_id']}", headers=operator
        ),
        403,
    )
    with db:
        db.execute("UPDATE staff SET active=0 WHERE role='operator'")
    check_error(client.get(SOURCES, headers=operator), 401)
    logout = client.delete(f"{SESSIONS}/current", headers=admin)
    assert logout.status_code == 204 and not logout.content
    check_error(upload(client, admin), 401)
    check_error(client.delete(f"{SESSIONS}/current", headers=admin), 401)
    for _ in range(12):
        limited = client.post(SESSIONS, json={})
    check_error(limited, 429)
    assert limited.headers["retry-after"] == "60"


def test_upload_and_preview_draft(client, admin, db):
    cases = [
        (
            upload(client, admin, data="Café\n\nSecond".encode()),
            [("Document", "Café"), ("Document", "Second")],
        ),
        (
            upload(
                client,
                admin,
                "file.md",
                b"# Hours\nWeekdays\n## Price\nFree",
                "text/markdown",
            ),
            [("Hours", "Weekdays"), ("Price", "Free")],
        ),
        (
            upload(
                client,
                admin,
                "guide.pdf",
                pdf("Page one", "Page two"),
                "application/pdf",
            ),
            [("Page 1", "Page one"), ("Page 2", "Page two")],
        ),
        (
            client.post(f"{SOURCES}/faqs", headers=admin, json=FAQ),
            [(FAQ["question"], FAQ["answer"])],
        ),
    ]
    for response, expected in cases:
        assert response.status_code == 201, response.text
        record = response.json()
        assert record["revision"] == 1 and record["state"] == "draft"
        preview = client.get(
            f"{SOURCES}/versions/{record['version_id']}", headers=admin
        ).json()
        assert (
            preview["version_id"] == record["version_id"]
            and preview["state"] == "draft"
        )
        assert [(p["section"], p["body"]) for p in preview["passages"]] == expected
    assert (
        db.execute(
            "SELECT count(*) FROM source_versions WHERE published_at IS NULL AND approved_by IS NULL"
        ).fetchone()[0]
        == 4
    )
    original = cases[-1][0].json()
    revision = client.post(
        f"{SOURCES}/faqs",
        headers=admin,
        json={
            **FAQ,
            "source_id": original["source_id"],
            "answer": "Updated.",
            "expires_at": "2030-01-01T12:00:00+02:00",
        },
    )
    assert revision.json()["revision"] == 2
    assert revision.json()["source_id"] == original["source_id"]
    page1 = client.get(
        SOURCES, headers=admin, params={"limit": 1, "state": "draft"}
    ).json()
    assert page1["items"][0]["expires_at"] == "2030-01-01T10:00:00.000000Z"
    page2 = client.get(
        SOURCES, headers=admin, params={"cursor": page1["next_cursor"]}
    ).json()
    assert len(page2["items"]) == 4 and page2["next_cursor"] is None
    assert page2["items"][0]["version_id"] == original["version_id"]
    assert (
        client.get(SOURCES, headers=admin, params={"state": "published"}).json()[
            "items"
        ]
        == []
    )
    assert upload(client, admin, data=b"a" * MAX_FILE_BYTES).status_code == 201


def test_reject_bad_upload_without_rows(client, admin, db):
    check_error(upload(client, admin, data=b"a" * (MAX_FILE_BYTES + 1)), 413)
    check_error(
        upload(client, admin, "file.exe", b"MZ", "application/octet-stream"), 415
    )
    check_error(upload(client, admin, data=b"MZ\x00binary"), 415)
    check_error(upload(client, admin, "wrong.pdf", b"text", "application/pdf"), 415)
    check_error(
        upload(client, admin, "broken.pdf", b"%PDF-1.7\ninvalid", "application/pdf"),
        422,
    )
    check_error(upload(client, admin, "scan.pdf", pdf(None), "application/pdf"), 422)
    check_error(upload(client, admin, data=b"bad\xff"), 422)
    check_error(upload(client, admin, data=b"   "), 422)
    check_error(upload(client, admin, title="   "), 422)
    check_error(upload(client, admin, state="published"), 422)
    check_error(upload(client, admin, source_id="unknown"), 404)
    for invalid in (
        {"answer": " "},
        {"question": ""},
        {"title": ""},
        {"state": "published"},
        {"expires_at": "yesterday"},
        {"expires_at": "2000-01-01T00:00:00Z"},
    ):
        check_error(
            client.post(f"{SOURCES}/faqs", headers=admin, json={**FAQ, **invalid}), 422
        )
    check_error(client.post(f"{SOURCES}/faqs", headers=admin, content="hello"), 415)
    check_error(
        client.post(
            f"{SOURCES}/faqs",
            headers={**admin, "Content-Type": "application/json"},
            content="{",
        ),
        400,
    )
    for query in (
        "limit=101",
        "state=unknown",
        "cursor=bad",
        "extra=1",
        "limit=1&limit=2",
    ):
        check_error(client.get(f"{SOURCES}?{query}", headers=admin), 422)
    check_error(client.get(f"{SOURCES}/versions/unknown", headers=admin), 404)
    check_error(client.get(f"{SOURCES}/unknown", headers=admin), 404)
    # Force a write failure *after* the parent records have been inserted.
    with db:
        db.execute("""CREATE TRIGGER fail_write BEFORE INSERT ON passages BEGIN
                      SELECT missing_function(); END""")
    check_error(upload(client, admin), 503)
    for table in ("sources", "source_versions", "passages"):
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_admin_preview_in_browser(page, password):
    page.goto("/")
    page.get_by_label("Username").fill("admin")
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Sources", exact=True)).to_be_visible(
        timeout=15000
    )
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    page.get_by_label("Source title").fill("Studio guide")
    literal = "<strong>Saturday only</strong>"
    page.get_by_label("Choose file").set_input_files(
        {
            "name": "guide.md",
            "mimeType": "text/markdown",
            "buffer": f"# Support hours\n{literal}\n\n# Exceptions\nClosed on holidays.".encode(),
        }
    )
    page.get_by_role("button", name="Save draft").click()
    preview = page.get_by_role("region", name="Draft preview")
    expect(preview.get_by_role("status")).to_contain_text("private draft")
    expect(preview.get_by_role("heading", name="Support hours")).to_be_visible()
    expect(preview.get_by_text(literal, exact=True)).to_be_visible()
    expect(preview.locator("article strong")).to_have_count(0)
    expect(preview.locator("article h4")).to_have_text(["Support hours", "Exceptions"])
    page.get_by_role("button", name="Write FAQ").click()
    page.get_by_label("Source title").fill("Plans")
    page.get_by_label("Question", exact=True).fill(FAQ["question"])
    page.get_by_label("Answer", exact=True).fill(FAQ["answer"])
    page.get_by_role("button", name="Save draft").click()
    expect(preview.get_by_text(FAQ["answer"], exact=True)).to_be_visible()
    page.get_by_role("button", name="Studio guide", exact=False).click()
    expect(preview.get_by_text(literal, exact=True)).to_be_visible()
    page.get_by_role("button", name="New revision").click()
    page.get_by_label("Choose file").set_input_files(
        {"name": "v2.txt", "mimeType": "text/plain", "buffer": b"Updated coverage."}
    )
    page.get_by_role("button", name="Save draft").click()
    expect(preview.get_by_text("Updated coverage.")).to_be_visible()
    expect(preview).to_contain_text("Revision 2")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible()
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto("/admin/sources/")
    expect(page.get_by_role("button", name="Sign in")).to_be_visible()


def test_pdf_price_boundaries_keep_wrapped_terms_and_qa():
    rows = [
        "Pricing",
        "Starter: ₹499 per month\nor ₹4,999 per year.\nOnly if orders exceed ₹100.",
        "Pro: INR 999 per month.",
        "Blue mug – €12",
        "Green mug £14",
        "Q: What are the choices?\nA: Basic $5\nPremium $10",
    ]
    assert _pdf_blocks("\n".join(rows)) == rows


def test_pdf_and_text_chunking_keeps_sections_and_limits(client, admin):
    buffer = BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(40, 760, "Pricing & Plans")
    canvas.drawString(40, 735, "Starter plan costs $29 per month or $290 per year.")
    canvas.drawString(40, 715, "Pro plan costs $99 per month or $990 per year.")
    canvas.drawString(40, 675, "Refund Policy")
    canvas.drawString(40, 650, "Unopened items are refundable within 30 days.")
    canvas.drawString(40, 632, "Opened items are not refundable.")
    canvas.showPage()
    long_line = "Detailed policy rule number one applies cleanly. " * 40
    canvas.drawString(40, 760, long_line[:900])
    canvas.drawString(40, 735, long_line[900:1800])
    canvas.showPage()
    canvas.save()

    pdf_resp = upload(
        client, admin, "handbook.pdf", buffer.getvalue(), "application/pdf"
    )
    assert pdf_resp.status_code == 201, pdf_resp.text
    pdf_preview = client.get(
        f"{SOURCES}/versions/{pdf_resp.json()['version_id']}", headers=admin
    ).json()
    passages = pdf_preview["passages"]
    assert all(len(p["body"]) <= 1200 for p in passages)
    assert [
        p["body"] for p in passages if p["section"] == "Page 1 · Pricing & Plans"
    ] == [
        "Starter plan costs $29 per month or $290 per year.",
        "Pro plan costs $99 per month or $990 per year.",
    ]
    assert any(
        p["section"] == "Page 1 · Refund Policy" and "Unopened items" in p["body"]
        for p in passages
    )
    assert len([p for p in passages if p["section"] == "Page 2"]) >= 2

    faq_txt = (
        b"Q: What is the monthly price of the Atlas plan?\n"
        b"A: $30 per month.\n"
        b"Q: What is the support email?\n"
        b"A: Use the chat widget."
    )
    txt_resp = upload(client, admin, "faqs.txt", faq_txt, "text/plain")
    assert txt_resp.status_code == 201, txt_resp.text
    txt_preview = client.get(
        f"{SOURCES}/versions/{txt_resp.json()['version_id']}", headers=admin
    ).json()
    assert [(p["section"], p["body"]) for p in txt_preview["passages"]] == [
        ("What is the monthly price of the Atlas plan?", "$30 per month."),
        ("What is the support email?", "Use the chat widget."),
    ]
