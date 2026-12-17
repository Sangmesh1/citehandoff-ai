"""Public plans, isolated signup, existing staff sessions and the exported UI."""

import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from unittest.mock import patch

import pytest
from app import accounts
from app.api.schemas import Login
from app.auth import token_digest
from app.db import connect, directory, workspace
from app.pricing import pricing
from playwright.sync_api import expect

ROOT = "/api/v1"
REGISTER = ROOT + "/auth/signup"
SESSIONS = ROOT + "/sessions"
SOURCES = ROOT + "/sources"


def account(name="owner"):
    return {
        "username": name,
        "email": f"{name}@example.org",
        "password": secrets.token_urlsafe(24),
    }


def auth(session):
    return {"Authorization": "Bearer " + session["token"]}


def create(client, data):
    reply = client.post(REGISTER, json=data)
    assert reply.status_code == 201, reply.text
    assert reply.headers["cache-control"] == "no-store"
    return reply.json()


@pytest.mark.parametrize(
    "region,currency,symbol,prices",
    [
        ("IN", "INR", "₹", [0, 1499, 4999]),
        ("US", "USD", "$", [0, 29, 99]),
        ("GB", "GBP", "£", [0, 24, 79]),
        ("EU", "EUR", "€", [0, 29, 89]),
    ],
)
def test_pricing(client, region, currency, symbol, prices):
    result = client.get(ROOT + "/pricing", params={"region": region})
    data = result.json()
    assert result.status_code == 200 and data == pricing(region)
    assert (data["region"], data["currency"], data["symbol"]) == (
        region,
        currency,
        symbol,
    )
    assert [p["id"] for p in data["plans"]] == ["free", "starter", "pro"]
    assert [p["monthly_price"] for p in data["plans"]] == prices
    assert client.get(ROOT + "/pricing").json() == pricing("IN")
    assert client.get(ROOT + "/pricing?region=XX").status_code == 422
    assert client.get(ROOT + "/pricing?region=US&region=IN").status_code == 422


def test_signup_session_and_duplicates(client, settings, admin):
    data = account("Business123")
    created = create(client, data)
    assert (created["role"], created["region"], created["plan"]) == (
        "admin",
        "IN",
        "free",
    )
    assert (
        datetime.fromisoformat(created["expires_at"])
        == settings.now() + settings.session_lifetime
    )
    assert "email" not in created and data["password"] not in str(created)
    with closing(connect(workspace(settings, created["workspace_id"]).db_path)) as db:
        row = db.execute("SELECT * FROM staff").fetchone()
        assert (
            row["password_hash"].startswith("$argon2id$")
            and row["id"] == created["staff_id"]
        )
        assert db.execute("SELECT token_hash FROM staff_sessions").fetchone()[
            0
        ] == token_digest(created["token"])
    for change in (
        {"username": "business123"},
        {"email": data["email"].upper()},
        {"username": "admin"},
    ):
        response = client.post(REGISTER, json={**account("other"), **change})
        assert (
            response.status_code == 409
            and response.json()["error"]["code"] == "account_exists"
        )
    assert client.get(SOURCES, headers=auth(created)).status_code == 200
    for path in ("/handoffs", "/leads", "/evals/runs"):
        assert client.get(ROOT + path, headers=auth(created)).status_code == 403
    assert (
        client.delete(SESSIONS + "/current", headers=auth(created)).status_code == 204
    )
    assert client.get(SOURCES, headers=auth(created)).status_code == 401
    for name in (data["email"], data["username"]):
        logged = client.post(
            SESSIONS, json={"username": name, "password": data["password"]}
        )
        assert (
            logged.status_code == 201
            and logged.json()["workspace_id"] == created["workspace_id"]
        )
    assert client.get(SOURCES, headers=admin).status_code == 200


def test_strict_signup_validation(client, settings):
    data = account()
    for change in (
        {"username": " "},
        {"username": "bad name"},
        {"email": "oops"},
        {"password": ""},
        {"password": " " * 14},
        {"password": "short"},
        {"role": "operator"},
        {"region": "XX"},
        {"plan": "enterprise"},
        {"workspace_id": "other"},
    ):
        reply = client.post(REGISTER, json={**data, **change})
        assert (
            reply.status_code == 422
            and reply.json()["error"]["code"] == "invalid_field"
        )
        assert data["password"] not in reply.text
    assert client.post(REGISTER, content="{}").status_code == 415
    with closing(connect(directory(settings.db_path))) as db:
        assert db.execute("SELECT COUNT(*) FROM businesses").fetchone()[0] == 0
    assert client.post(REGISTER, json={}).status_code == 422
    assert client.post(REGISTER, json={}).status_code == 429


def test_signup_atomicity_and_concurrent_duplicate(client, settings):
    data = account()
    with patch.object(
        accounts, "issue_session", side_effect=sqlite3.OperationalError()
    ):
        assert client.post(REGISTER, json=data).status_code == 503
    with ThreadPoolExecutor(2) as pool:
        statuses = sorted(
            pool.map(lambda _: client.post(REGISTER, json=data).status_code, range(2))
        )
    assert statuses == [201, 409]
    index = directory(settings.db_path)
    with closing(connect(index)) as db:
        for table in ("businesses", "accounts"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1
    assert len(list(index.parent.glob("*.db"))) == 2


def test_workspace_separation_and_operator(client, settings, admin, offline_search):
    first = create(client, {**account("first"), "region": "GB", "plan": "starter"})
    other = create(client, account("second"))
    faq = {"title": "Shop", "question": "Sail hours", "answer": "Sail opens at 10 am."}
    draft = client.post(SOURCES + "/faqs", headers=auth(first), json=faq).json()
    version = SOURCES + "/versions/" + draft["version_id"]
    approved = {"approved": True, "expected_revision": 1}
    for headers in [admin, auth(other)]:
        assert client.get(SOURCES, headers=headers).json()["items"] == []
        assert client.get(version, headers=headers).status_code == 404
        assert (
            client.post(
                version + "/publish", headers=headers, json=approved
            ).status_code
            == 404
        )
    forged = first["token"].replace(first["workspace_id"], other["workspace_id"])
    assert (
        client.get(SOURCES, headers={"Authorization": "Bearer " + forged}).status_code
        == 401
    )
    assert (
        client.post(
            version + "/publish", headers=auth(first), json=approved
        ).status_code
        == 200
    )

    def ask(key, message):
        session = client.post(
            ROOT + "/conversations", headers={"X-CiteHandoff-Workspace": key}, json={}
        ).json()
        return client.post(
            ROOT + "/chat",
            headers=auth(session),
            json={
                "conversation_id": session["conversation_id"],
                "message": message,
                "request_id": "ask",
            },
        ).json()

    question = "What time does Sail open?"
    assert ask(first["workspace_id"], question)["outcome"] == "answer"
    assert ask(other["workspace_id"], question)["outcome"] == "handoff"
    case = ask(first["workspace_id"], "Talk to a person")
    operator = Login(username="support", password=secrets.token_urlsafe(24))
    accounts.provision(settings, first["workspace_id"], operator, "operator")
    token = auth(client.post(SESSIONS, json=operator.model_dump()).json())
    assert client.get(SOURCES, headers=token).status_code == 403
    assert [
        r["id"] for r in client.get(ROOT + "/handoffs", headers=token).json()["items"]
    ] == [case["handoff_id"]]
    assert (
        client.post(
            ROOT + "/conversations", json={}, headers={"X-CiteHandoff-Workspace": "../"}
        ).status_code
        == 404
    )


def test_public_pricing_signup_and_login(page):
    page.goto("/")
    expect(
        page.get_by_role("heading", name="AI support that", exact=False)
    ).to_be_visible()
    page.get_by_role("button", name="Returns policy").click()
    expect(page.get_by_role("dialog", name="Example source")).to_contain_text("30 days")
    page.get_by_label("Close example").click()
    page.get_by_role("button", name="Try live chat").click()
    expect(page.get_by_label("Your question")).to_be_focused()
    page.get_by_label("Your question").fill("Talk to a person")
    page.get_by_role("button", name="Send message").click()
    expect(page.get_by_role("log")).to_contain_text("Case #")
    pricing = page.locator("#pricing")
    expect(pricing).to_contain_text("₹1,499")
    for region, price in (("GB", "£24"), ("EU", "€29"), ("US", "$29")):
        pricing.get_by_label("Pricing region").select_option(region)
        expect(pricing).to_contain_text(price)
    pricing.get_by_role("link", name="Choose Starter Growth").click()
    expect(page.get_by_label("Pricing region")).to_have_value("US")
    expect(page.get_by_label("Plan", exact=True)).to_have_value("starter")
    data = account("sunrise")
    for label, key in [
        ("Username", "username"),
        ("Work email", "email"),
        ("Password", "password"),
    ]:
        page.get_by_label(label, exact=True).fill(data[key])
    with page.expect_response("**/auth/signup") as sent:
        page.get_by_role("button", name="Create workspace").click()
    created = sent.value.json()
    assert (created["region"], created["plan"]) == ("US", "starter")
    expect(page.get_by_role("heading", name="Sources", exact=True)).to_be_visible(
        timeout=15000
    )
    assert created["workspace_id"] in page.get_by_text(
        "Open your live widget"
    ).get_attribute("href")
    assert (
        page.evaluate("JSON.stringify(localStorage)") == '{"citehandoff-region":"US"}'
    )
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Staff sign in")).to_be_visible()
    page.get_by_label("Username").fill(data["username"])
    page.get_by_label("Password", exact=True).fill(data["password"])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Sources", exact=True)).to_be_visible(
        timeout=15000
    )


def test_mobile_signup_duplicate(page, client):
    data = account("repeat")
    create(client, data)
    page.set_viewport_size({"width": 375, "height": 780})
    page.goto("/")
    expect(page.locator("#pricing")).to_contain_text("Free Pilot")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_label("Workspace menu").click()
    menu = page.locator(".masthead details")
    for label, href in [
        ("Staff login", "/login/"),
        ("Admin sources", "/admin/sources/"),
        ("Handoff queue", "/operator/handoffs/"),
        ("Lead inbox", "/operator/leads/"),
        ("Evaluation dashboard", "/operator/dashboard/"),
    ]:
        entry = menu.get_by_role("link", name=label)
        expect(entry).to_be_visible()
        expect(entry).to_have_attribute("href", href)
    menu.get_by_role("link", name="Pricing").click()
    expect(page.locator("#pricing")).to_be_in_viewport()
    page.locator(".entry").get_by_role("link", name="Sign up").click()
    expect(page.get_by_label("Plan", exact=True)).to_have_value("free")
    for label, key in [
        ("Username", "username"),
        ("Work email", "email"),
        ("Password", "password"),
    ]:
        page.get_by_label(label, exact=True).fill(data[key])
    page.get_by_role("button", name="Create workspace").click()
    expect(page.locator("form").get_by_role("alert")).to_contain_text(
        "already registered"
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
