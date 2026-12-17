"""M4. Consent, replay, privacy, and the visitor-to-operator workflow."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from app.config import Settings
from app.services import leads, models
from playwright.sync_api import expect

BASE = "/api/v1"
LEADS = BASE + "/leads"
PREVIEW = LEADS + "/preview"
EMAIL = "pat+studio@example.org"
PHONE = "+1 (202) 555-0143"
REQUEST = "Email about Studio"
CLOSING = datetime(2026, 12, 17, 11, 30, tzinfo=UTC)  # Thursday 17:00 in Kolkata.


@pytest.fixture
def clock():
    return [CLOSING]


@pytest.fixture
def settings(settings, clock, monkeypatch):
    monkeypatch.setenv("CITEHANDOFF_BUSINESS_TIMEZONE", "Asia/Kolkata")
    monkeypatch.setenv(
        "CITEHANDOFF_BUSINESS_HOURS", '{"thu":["09:00-12:00","13:00-17:00"]}'
    )
    return Settings(
        db_path=settings.db_path, now=lambda: clock[0], chat_model_port=None
    )


def start(client):
    response = client.post(BASE + "/conversations", json={})
    assert response.status_code == 201
    data = response.json()
    return (
        {"Authorization": "Bearer " + data["token"], "Idempotency-Key": str(uuid4())},
        {
            "conversation_id": data["conversation_id"],
            "contact_method": "email",
            "contact_value": EMAIL,
            "request": REQUEST,
        },
    )


def reviewed(client, auth, data):
    response = client.post(PREVIEW, headers=auth, json=data)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    preview = response.json()
    assert set(preview) == {
        "contact_method",
        "contact_value",
        "request",
        "preview_token",
    }
    assert data["contact_value"] not in preview["preview_token"]
    return {"conversation_id": data["conversation_id"], **preview, "confirmed": True}


def count(db):
    return db.execute("SELECT count(*) FROM leads").fetchone()[0]


def test_preview_has_no_side_effect(client, db, clock, monkeypatch):
    auth, data = start(client)
    other_auth, other = start(client)
    # Exercise the configured model boundary without a network connection.
    settings = client.app.state.settings
    client.app.state.settings = replace(settings, chat_model_port=8081)
    proposals = []

    def propose(instructions, payload, schema, port):
        proposals.append(payload)
        return {"tool": "prepare_lead"}

    monkeypatch.setattr(models, "_complete", propose)
    turn = {
        "conversation_id": data["conversation_id"],
        "request_id": "1",
        "message": f"Please email me at {EMAIL} about Studio",
    }
    result = client.post(BASE + "/chat", headers=auth, json=turn).json()
    assert result["proposed_tool"] == "prepare_lead" and result["outcome"] == "clarify"
    assert client.post(BASE + "/chat", headers=auth, json=turn).json() == result
    assert len(proposals) == 1 and EMAIL not in str(proposals)
    monkeypatch.setattr(
        models, "_complete", lambda *_: {"tool": "save_lead", "confirmed": True}
    )
    blocked = client.post(
        BASE + "/chat", headers=auth, json={**turn, "request_id": "2"}
    ).json()
    assert "proposed_tool" not in blocked and blocked["outcome"] == "handoff"
    assert count(db) == 0

    for fields in (
        {"contact_method": "sms"},
        {"contact_value": "bad@"},
        {"request": "   "},
        {"contact_method": "phone", "contact_value": "1234"},
        {"contact_method": "phone", "contact_value": "555-0123 ext 4"},
        {"confirmed": True},
        {"request": "a" * 2001},
    ):
        assert (
            client.post(PREVIEW, headers=auth, json={**data, **fields}).status_code
            == 422
        )
    assert client.post(PREVIEW, headers=other_auth, json=data).status_code == 404
    submitted = reviewed(
        client,
        auth,
        {
            **data,
            "request": " " + REQUEST + "  ",
            "contact_value": " pat+studio@EXAMPLE.ORG ",
        },
    )
    assert submitted["contact_value"] == EMAIL and submitted["request"] == REQUEST
    assert count(db) == 0
    assert client.post(LEADS, headers=auth, json=data).status_code == 422
    for edit in (
        {"confirmed": False},
        {"confirmed": "true"},
        {"confirmed": 1},
        {"contact_value": "edited@example.org"},
        {"request": "Changed"},
        {"preview_token": submitted["preview_token"] + "x"},
        {"preview_token": "invalid"},
        {"off_hours": False},
        {"role": "operator"},
    ):
        assert (
            client.post(LEADS, headers=auth, json={**submitted, **edit}).status_code
            == 422
        )
    assert client.post(LEADS, headers=other_auth, json=submitted).status_code == 404
    changed_key = {**auth, "Idempotency-Key": str(uuid4())}
    assert client.post(LEADS, headers=changed_key, json=submitted).status_code == 422
    other_auth["Idempotency-Key"] = auth["Idempotency-Key"]
    assert (
        client.post(
            LEADS,
            headers=other_auth,
            json={**submitted, "conversation_id": other["conversation_id"]},
        ).status_code
        == 422
    )
    clock[0] += timedelta(minutes=10)
    assert client.post(LEADS, headers=auth, json=submitted).status_code == 422
    assert count(db) == 0


def test_key_replay_and_conflict(client, db, clock):
    auth, data = start(client)
    reviewed_data = reviewed(client, auth, data)
    for path, body in ((LEADS, reviewed_data), (PREVIEW, data)):
        assert (
            client.post(
                path, headers={"Authorization": auth["Authorization"]}, json=body
            ).status_code
            == 400
        )
        assert (
            client.post(
                path, headers={**auth, "Idempotency-Key": "a,b"}, json=body
            ).status_code
            == 400
        )
    with db:
        db.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON leads
                    BEGIN SELECT RAISE(ABORT,'unable to save'); END""")
    failed = client.post(LEADS, headers=auth, json=reviewed_data)
    assert failed.status_code == 503 and failed.json()["error"]["retryable"]
    assert "lead_id" not in failed.text and count(db) == 0
    with db:
        db.execute("DROP TRIGGER unavailable")
    clock[0] += timedelta(minutes=9, seconds=59)
    first = client.post(LEADS, headers=auth, json=reviewed_data)
    assert first.status_code == 201 and first.json()["status"] == "saved"
    assert set(first.json()) == {"lead_id", "status"}
    clock[0] += timedelta(minutes=10)
    retry = client.post(LEADS, headers=auth, json=reviewed_data)
    assert retry.status_code == 200 and first.json() == retry.json()
    for update in ({"request": "different"}, {"contact_value": "other@example.org"}):
        assert (
            client.post(
                LEADS, headers=auth, json={**reviewed_data, **update}
            ).status_code
            == 409
        )
    assert (
        client.post(
            LEADS, headers=auth, json={**reviewed_data, "confirmed": False}
        ).status_code
        == 422
    )
    assert count(db) == 1
    other_auth, other_data = start(client)
    other_auth["Idempotency-Key"] = auth["Idempotency-Key"]
    second = reviewed(client, other_auth, other_data)
    assert client.post(LEADS, headers=other_auth, json=second).status_code == 201
    assert count(db) == 2


def test_concurrent_confirmations(client, db):
    auth, data = start(client)
    confirmed = reviewed(client, auth, data)
    barrier = Barrier(2)

    def save(_):
        barrier.wait(timeout=5)
        return client.post(LEADS, headers=auth, json=confirmed)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(save, range(2)))
    assert sorted(r.status_code for r in results) == [200, 201]
    assert results[0].json() == results[1].json()
    assert count(db) == 1
    assert (
        db.execute("SELECT id FROM leads").fetchone()[0] == results[0].json()["lead_id"]
    )
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_off_hours_and_privacy(
    client, db, admin, sign_in, clock, settings, caplog, monkeypatch
):
    caplog.set_level(logging.INFO)
    clock[0] -= timedelta(seconds=1)
    operator = sign_in("operator")
    auth, data = start(client)
    before = reviewed(client, auth, data)
    assert client.post(LEADS, headers=auth, json=before).status_code == 201
    new_key = {**auth, "Idempotency-Key": str(uuid4())}
    phone = reviewed(
        client, new_key, {**data, "contact_method": "phone", "contact_value": PHONE}
    )
    assert phone["contact_value"] == "+12025550143"
    clock[0] = CLOSING
    at_close = client.post(LEADS, headers=new_key, json=phone)
    assert at_close.status_code == 201 and PHONE not in at_close.text
    assert not leads.off_hours(CLOSING - timedelta(hours=8), settings)
    assert leads.off_hours(CLOSING - timedelta(hours=5), settings)
    assert leads.off_hours(CLOSING + timedelta(hours=20), settings)
    for headers, status in (({}, 401), (auth, 403), (admin, 403)):
        denied = client.get(LEADS, headers=headers)
        assert denied.status_code == status and EMAIL not in denied.text
    for params in (
        {"off_hours": "maybe"},
        {"cursor": "bad"},
        {"limit": 101},
        {"secret": "bad"},
    ):
        assert client.get(LEADS, headers=operator, params=params).status_code == 422
    first = client.get(LEADS, headers=operator, params={"limit": 1})
    assert first.headers["cache-control"] == "no-store"
    latest = first.json()["items"][0]
    assert latest == {
        "lead_id": at_close.json()["lead_id"],
        "request": REQUEST,
        "off_hours": True,
        "contact_method": "phone",
        "contact_value": phone["contact_value"],
        "created_at": "2026-12-17T11:30:00.000000Z",
    }
    assert client.get(LEADS, headers=operator, params={"off_hours": "true"}).json()[
        "items"
    ] == [latest]
    older = client.get(
        LEADS, headers=operator, params={"cursor": first.json()["next_cursor"]}
    ).json()
    assert older["next_cursor"] is None and older["items"][0]["contact_value"] == EMAIL
    assert (
        client.get(LEADS, headers=operator, params={"off_hours": "false"}).json()
        == older
    )

    message = f"Talk to a person about {EMAIL} or {PHONE}"
    case = client.post(
        BASE + "/chat",
        headers=auth,
        json={
            "message": message,
            "request_id": "private",
            "conversation_id": data["conversation_id"],
        },
    ).json()
    history = client.get(
        BASE + "/handoffs/" + case["handoff_id"], headers=operator
    ).json()["history"]
    example = leads.public_exchange(message, "Ask for " + phone["contact_value"])
    # The live browser server disables propagation. Capture the filtered record directly.
    access = logging.getLogger("uvicorn.access")
    caplog.set_level(logging.INFO, logger=access.name)
    monkeypatch.setattr(access, "handlers", [caplog.handler])
    access.info(
        '%s - "%s %s HTTP/%s" %d',
        "localhost",
        "GET",
        "/api/v1/leads?unexpected=" + EMAIL,
        "1.1",
        422,
    )
    assert "GET /api/v1/leads HTTP/" in caplog.text
    saved = db.execute("SELECT question FROM turns").fetchone()[0]
    assert saved.count("[contact removed]") == 2
    for value in (EMAIL, PHONE, phone["contact_value"]):
        assert value not in str([history, example, saved, caplog.text])


def test_confirmation_in_browser(page, live_site, client, db, password, sign_in):
    operator = sign_in("operator")
    page.set_viewport_size({"width": 395, "height": 620})
    page.goto(live_site + "/widget/")
    previews, saves = [], []

    def observe(request):
        if request.method == "POST" and request.url in (
            live_site + PREVIEW,
            live_site + LEADS,
        ):
            record = (request.headers["idempotency-key"], request.post_data_json)
            (previews if request.url.endswith("/preview") else saves).append(record)

    page.on("request", observe)
    page.get_by_role("button", name="Request follow-up").click()
    form = page.get_by_role("dialog", name="Follow-up request", exact=True)
    form.get_by_role("button", name="Phone", exact=True).click()
    form.get_by_label("Phone number").fill(PHONE)
    form.get_by_label("Your request").fill("Call about pricing")
    form.get_by_role("button", name="Review request").click()
    expect(form.get_by_text("+12025550143", exact=True)).to_be_visible()
    form.get_by_role("button", name="Cancel").click()
    expect(form).to_have_count(0)
    assert client.get(LEADS, headers=operator).json()["items"] == []
    assert not saves

    page.get_by_label("Your question").fill(f"Please email me at {EMAIL}")
    page.get_by_role("button", name="Send message").click()
    expect(form.get_by_label("Email address")).to_have_value("")
    expect(page.get_by_role("log")).not_to_contain_text(EMAIL)
    form.get_by_label("Email address").fill(EMAIL)
    form.get_by_label("Your request").fill("Original")
    form.get_by_role("button", name="Review request").click()
    form.get_by_role("button", name="Edit").click()
    form.get_by_label("Your request").fill(REQUEST)
    form.get_by_role("button", name="Review request").click()
    expect(form.get_by_text(REQUEST, exact=True)).to_be_visible()
    assert count(db) == 0 and len(previews) == 3
    assert previews[0][0] != previews[1][0] == previews[2][0]
    with db:
        db.execute("""CREATE TRIGGER busy_leads BEFORE INSERT ON leads
                      BEGIN SELECT RAISE(ABORT,'write failure'); END""")
    form.get_by_role("button", name="Confirm and save").click()
    expect(form.get_by_role("alert")).to_contain_text("couldn't verify")
    expect(form.get_by_text("Request saved")).to_have_count(0)
    assert count(db) == 0
    with db:
        db.execute("DROP TRIGGER busy_leads")

    # Lose the next response AFTER the service commits, then recover the original receipt.
    def drop_receipt(route):
        response = route.fetch()
        assert response.status == 201
        route.abort()

    page.route(live_site + LEADS, drop_receipt, times=1)
    with page.expect_event(
        "requestfailed", predicate=lambda req: req.url == live_site + LEADS
    ):
        form.get_by_role("button", name="Retry").click()
    expect(form.get_by_role("alert")).to_be_visible()
    expect(form.get_by_text("Request saved")).to_have_count(0)
    assert count(db) == 1
    form.get_by_role("button", name="Retry").click()
    expect(form.get_by_text("Request saved", exact=True)).to_be_visible()
    assert len(saves) == 3 and saves[0] == saves[1] == saves[2]
    assert saves[0][0] == previews[2][0]
    assert count(db) == 1
    form.get_by_role("button", name="Done").click()
    expect(page.get_by_role("log")).not_to_contain_text(EMAIL)
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0

    page.set_viewport_size({"width": 1440, "height": 900})
    missing_pages = []
    page.on(
        "response",
        lambda response: (
            missing_pages.append(response.url)
            if response.status == 404 and "/operator/" in response.url
            else None
        ),
    )
    page.goto(live_site + "/")
    page.get_by_label("Username").fill("operator")
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("link", name="Lead inbox").click()
    row = page.get_by_role("article")
    expect(row).to_have_count(1, timeout=15000)
    for value in (EMAIL, REQUEST, "Off-hours"):
        expect(row).to_contain_text(value)
    page.get_by_role("button", name="Business hours", exact=True).click()
    expect(page.get_by_text("No matching requests")).to_be_visible()
    page.get_by_role("button", name="Off-hours", exact=True).click()
    expect(row).to_have_count(1)
    page.set_viewport_size({"width": 375, "height": 720})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_role("link", name="Handoffs").click()
    expect(page.get_by_role("heading", name="Handoffs", exact=True)).to_be_visible()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Staff sign in")).to_be_visible()
    assert not missing_pages
