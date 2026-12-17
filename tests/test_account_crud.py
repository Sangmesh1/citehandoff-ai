"""Account preferences, deletion receipts, session revocation and the exported settings UI."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from app.db import connect, directory, workspace
from app.main import create_app
from fastapi.testclient import TestClient
from playwright.sync_api import expect

ACCOUNT = "/api/v1/account"
DELETE = ACCOUNT + "/delete-request"
LOGIN = "/api/v1/sessions"


def bearer(session):
    return {"Authorization": "Bearer " + session["token"]}


def register(client, name):
    credentials = {"username": name, "password": secrets.token_urlsafe(24)}
    result = client.post(
        "/api/v1/auth/signup",
        json={
            **credentials,
            "email": f"{name}@example.org",
            "region": "US",
            "plan": "starter",
        },
    )
    assert result.status_code == 201
    return credentials, result.json()


def read(client, headers):
    response = client.get(ACCOUNT, headers=headers)
    assert (
        response.status_code == 200 and response.headers["cache-control"] == "no-store"
    )
    return response.json()


def test_account_profile(client, admin):
    credentials, session = register(client, "forest")
    assert read(client, bearer(session)) == {
        "username": "forest",
        "staff_id": session["staff_id"],
        "email": "forest@example.org",
        "role": "admin",
        "display_name": "forest",
        "region": "US",
        "currency": "USD",
        "plan": "starter",
        "workspace_id": session["workspace_id"],
        "deletion_request": None,
    }
    root = read(client, admin)
    assert root["email"] is None and root["username"] == "admin"
    assert (root["workspace_id"], root["region"], root["plan"]) == (
        "default",
        "IN",
        "free",
    )
    assert credentials["password"] not in str(root)


def test_update_persists_and_isolated(client, settings, admin):
    credentials, first = register(client, "river")
    _, other = register(client, "oak")
    auth = bearer(first)
    before = read(client, bearer(other))
    change = {
        "display_name": "  Renée Patel  ",
        "region": "GB",
        "currency": "GBP",
        "plan": "pro",
    }
    saved = client.patch(ACCOUNT, headers=auth, json=change)
    assert saved.status_code == 200
    assert saved.json()["display_name"] == "Renée Patel"
    assert saved.json() == read(client, auth)
    assert read(client, bearer(other)) == before
    assert read(client, admin)["region"] == "IN"
    with TestClient(create_app(settings)) as after:
        session = after.post(LOGIN, json=credentials).json()
        assert session["display_name"] == "Renée Patel"
        assert (session["region"], session["plan"]) == ("GB", "pro")
        assert read(after, bearer(session)) == saved.json()
        patch = after.patch(ACCOUNT, headers=auth, json={"currency": "EUR"}).json()
        assert patch == {**saved.json(), "currency": "EUR", "region": "EU"}


def test_operator_can_edit_own_name_only(client, admin, sign_in, settings):
    operator = sign_in("operator")
    changed = client.patch(ACCOUNT, headers=admin, json={"plan": "pro", "region": "US"})
    assert changed.status_code == 200
    result = client.patch(ACCOUNT, headers=operator, json={"display_name": "Kim"})
    assert result.status_code == 200
    body = result.json()
    assert (body["role"], body["display_name"], body["plan"], body["currency"]) == (
        "operator",
        "Kim",
        "pro",
        "USD",
    )
    for update in (
        {"region": "IN"},
        {"currency": "GBP"},
        {"plan": "free", "display_name": "invalid"},
    ):
        assert client.patch(ACCOUNT, headers=operator, json=update).status_code == 403
    with TestClient(create_app(settings)) as after:
        assert read(after, operator) == body
        assert read(after, admin)["display_name"] == "admin"


def test_reject_invalid_patch_without_changes(client, admin):
    old = read(client, admin)
    for invalid in (
        {},
        {"display_name": "  "},
        {"display_name": "\u200b"},
        {"display_name": "One\nTwo"},
        {"display_name": "a" * 101},
        {"display_name": True},
        {"display_name": None},
        {"plan": "enterprise"},
        {"plan": None},
        {"region": "UK"},
        {"currency": "XYZ"},
        {"currency": "USD", "region": "IN"},
        {"staff_id": "another"},
        {"workspace_id": "another"},
        {"role": "operator"},
        {"email": "new@example.org"},
        {"display_name": "Pat", "plan": 12},
    ):
        reply = client.patch(ACCOUNT, headers=admin, json=invalid)
        assert (
            reply.status_code == 422
            and reply.json()["error"]["code"] == "invalid_field"
        )
    assert client.patch(ACCOUNT, headers=admin, content="{}").status_code == 415
    assert old == read(client, admin)


def test_account_requires_staff(client, sign_in, password):
    visitor = client.post("/api/v1/conversations", json={}).json()
    for auth in ({}, bearer(visitor), {"Authorization": "Bearer invalid"}):
        assert client.get(ACCOUNT, headers=auth).status_code == 401
        assert (
            client.patch(
                ACCOUNT, headers=auth, json={"display_name": "Pat"}
            ).status_code
            == 401
        )
        assert (
            client.post(
                DELETE, headers=auth, json={"password": password, "confirmed": True}
            ).status_code
            == 401
        )
    operator = sign_in("operator")
    assert (
        client.post(
            DELETE, headers=operator, json={"password": password, "confirmed": True}
        ).status_code
        == 403
    )
    assert read(client, operator)["deletion_request"] is None


def test_require_confirmation_and_password(client, admin, password):
    for fields in (
        {"password": password},
        {"confirmed": True},
        {"confirmed": True, "password": ""},
        *({"password": password, "confirmed": v} for v in (False, 1, "true", None)),
        {"password": password, "confirmed": True, "workspace_id": "default"},
    ):
        reply = client.post(DELETE, headers=admin, json=fields)
        assert reply.status_code == 422 and password not in reply.text
    wrong = secrets.token_urlsafe(24)
    reply = client.post(
        DELETE, headers=admin, json={"password": wrong, "confirmed": True}
    )
    assert (
        reply.status_code == 403 and reply.json()["error"]["code"] == "invalid_password"
    )
    assert wrong not in reply.text and read(client, admin)["deletion_request"] is None
    assert client.post(DELETE, headers=admin, json={}).status_code == 422
    assert client.post(DELETE, headers=admin, json={}).status_code == 429


def test_deletion_audited_and_sessions_revoked(client, settings, admin):
    credentials, user = register(client, "meadow")
    _, other = register(client, "trees")
    auth = bearer(user)
    second = bearer(client.post(LOGIN, json=credentials).json())
    before = read(client, bearer(other))
    faq = {"title": "Hours", "question": "Opening time?", "answer": "Open at 10 am."}
    assert (
        client.post("/api/v1/sources/faqs", headers=auth, json=faq).status_code == 201
    )
    payload = {"password": credentials["password"], "confirmed": True}
    response = client.post(DELETE, headers=auth, json=payload)
    assert (
        response.status_code == 202 and response.headers["cache-control"] == "no-store"
    )
    receipt = response.json()
    assert receipt["status"] == "pending" and payload["password"] not in response.text
    for active in (auth, second):
        assert client.get(ACCOUNT, headers=active).status_code == 401
        assert client.get("/api/v1/sources", headers=active).status_code == 401
    assert read(client, bearer(other)) == before
    assert read(client, admin)["deletion_request"] is None
    with TestClient(create_app(settings)) as after:
        new = bearer(after.post(LOGIN, json=credentials).json())
        assert read(after, new)["deletion_request"] == receipt
        assert after.post(DELETE, headers=new, json=payload).status_code == 409
        assert len(after.get("/api/v1/sources", headers=new).json()["items"]) == 1
    with closing(connect(directory(settings.db_path))) as index:
        (row,) = index.execute("SELECT * FROM deletion_requests").fetchall()
        assert dict(row) == {
            "id": receipt["request_id"],
            "requested_by": user["staff_id"],
            "workspace_id": user["workspace_id"],
            "requested_at": receipt["requested_at"],
            "status": "pending",
        }
    with closing(connect(workspace(settings, user["workspace_id"]).db_path)) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_deletion_rollback_on_revocation_failure(client, admin, db, password):
    db.executescript("""CREATE TRIGGER deny_revoke BEFORE DELETE ON staff_sessions
                         BEGIN SELECT * FROM unavailable_table; END;""")
    result = client.post(
        DELETE, headers=admin, json={"confirmed": True, "password": password}
    )
    assert result.status_code == 503
    assert read(client, admin)["deletion_request"] is None


def test_concurrent_requests_do_not_duplicate(
    client, admin, sign_in, password, settings
):
    operator = sign_in("operator")

    def send(_):
        return client.post(
            DELETE, headers=admin, json={"password": password, "confirmed": True}
        )

    with ThreadPoolExecutor(2) as workers:
        replies = list(workers.map(send, range(2)))
    assert sorted(r.status_code for r in replies) == [202, 401]
    assert read(client, operator)["deletion_request"]["status"] == "pending"
    with closing(connect(directory(settings.db_path))) as index:
        assert (
            index.execute("SELECT COUNT(*) FROM deletion_requests").fetchone()[0] == 1
        )


def login_page(page, name, password):
    # The landing page also contains a compact sign-in form with a level-two heading.
    expect(page.get_by_role("heading", name="Staff sign in", level=1)).to_be_visible()
    page.get_by_label("Username").fill(name)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()


def test_settings_and_deletion_in_browser(page, password):
    page.goto("/")
    page.get_by_label("Workspace menu").click()
    page.locator(".masthead details").get_by_role(
        "link", name="Account settings"
    ).click()
    login_page(page, "admin", password)
    expect(page.get_by_label("Display name")).to_have_value("admin")
    page.get_by_label("Display name").fill("Asha Rao")
    page.get_by_label("Region and currency").select_option("GB")
    page.get_by_label("Plan preference").select_option("pro")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Changes saved.")).to_be_visible()
    page.get_by_role("link", name="Back to sources").click()
    expect(page.locator("header .account")).to_contain_text("Asha Rao")
    expect(page.get_by_role("heading", name="Sources", exact=True)).to_be_visible()
    page.get_by_role("link", name="Account settings").click()
    expect(page.get_by_label("Display name")).to_have_value("Asha Rao")
    expect(page.get_by_label("Region and currency")).to_have_value("GB")
    expect(page.get_by_label("Plan preference")).to_have_value("pro")
    calls = []
    page.on(
        "request",
        lambda req: calls.append(req.url) if req.url.endswith(DELETE) else None,
    )
    open_dialog = page.get_by_role("button", name="Request deletion")
    open_dialog.click()
    modal = page.get_by_role("dialog")
    submit = modal.get_by_role("button", name="Submit request")
    modal.get_by_label("Current password").fill(password)
    phrase = modal.get_by_label("Type DELETE WORKSPACE to confirm")
    phrase.fill("DELETE")
    expect(submit).to_be_disabled()
    modal.get_by_role("button", name="Cancel").click()
    expect(modal).not_to_be_visible()
    assert calls == []
    page.set_viewport_size({"width": 375, "height": 740})
    open_dialog.click()
    expect(phrase).to_have_value("")
    expect(modal.get_by_label("Current password")).to_have_value("")
    modal.get_by_label("Current password").fill(secrets.token_urlsafe(20))
    phrase.fill("DELETE WORKSPACE")
    submit.click()
    expect(modal.get_by_role("alert")).to_contain_text("current password")
    expect(modal.get_by_label("Current password")).to_have_value("")
    modal.get_by_label("Current password").fill(password)
    submit.click()
    expect(
        page.get_by_role("heading", name="Deletion request submitted")
    ).to_be_visible()
    assert len(calls) == 2
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="Sign in to check status").click()
    login_page(page, "admin", password)
    expect(page.get_by_role("heading", name="Deletion pending review")).to_be_visible()
    expect(open_dialog).to_have_count(0)


def test_operator_settings_on_mobile(page, password):
    page.set_viewport_size({"width": 375, "height": 760})
    page.goto("/login/")
    login_page(page, "operator", password)
    expect(page.get_by_role("heading", name="Handoffs", exact=True)).to_be_visible()
    page.get_by_role("link", name="Account settings").click()
    expect(page.get_by_label("Region and currency")).to_be_disabled()
    expect(page.get_by_label("Plan preference")).to_be_disabled()
    expect(page.get_by_role("button", name="Request deletion")).to_have_count(0)
    page.get_by_label("Display name").fill("Alex")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Changes saved.")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Staff sign in")).to_be_visible()


def test_staff_role_routes_and_explicit_sign_out(page, live_site, password):
    # Login via an incompatible return URL, then navigate in-app to keep the session.
    page.goto("/login/?next=/operator/leads/")
    for role, wrong, home in [
        ("admin", "Handoff queue", "/admin/sources/"),
        ("operator", "Admin sources", "/operator/handoffs/"),
    ]:
        login_page(page, role, password)
        expect(page).to_have_url(live_site + home)
        page.locator(".wordmark").click()
        page.locator("#staff").get_by_role("link", name=wrong).click()
        expect(page).to_have_url(live_site + home)
        page.get_by_role("link", name="Account settings").click()
        expect(page.get_by_label("Display name")).to_have_value(role)
        page.get_by_role("button", name="Sign out").click()
        expect(page).to_have_url(live_site + "/login/")


def test_pricing_ignores_forwarded_aborts_but_shows_real_failures(page):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""
        const original = window.fetch;
        window.fetch = async (url, options) => {
            const region = String(url).split("/pricing?region=")[1];
            if (region === "US") throw { name: "AbortError" };
            if (region === "GB") throw Error("signal is aborted without reason");
            if (region === "EU") throw new DOMException("Request timed out", "TimeoutError");
            return original(url, options);
        };
    """)
    page.goto("/")
    pricing = page.locator("#pricing")
    expect(pricing).to_contain_text("Free Pilot")
    selector = pricing.get_by_label("Pricing region")
    for region in ("US", "GB"):
        selector.select_option(region)
        expect(pricing).to_contain_text("Loading prices")
        # Let the failed promise and the next React render finish.
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
        expect(pricing).not_to_contain_text("Pricing unavailable")
    selector.select_option("EU")
    expect(pricing).to_contain_text("Pricing unavailable")
    selector.select_option("IN")
    expect(pricing).to_contain_text("Free Pilot")
    assert not errors


def test_abort_cleanup_leaves_no_unhandled_rejections_or_errors(
    page, live_site, password
):
    unhandled = []
    page_errors = []
    console_errors = []

    # Simulate a browser fetch hook that branches off window.fetch without .catch(),
    # plus record any unhandled rejections or runtime errors across rapid aborts.
    page.add_init_script(
        """
        window.__unhandledRejections = [];
        window.addEventListener("unhandledrejection", (event) => {
            window.__unhandledRejections.push(String(event.reason));
        });
        const origFetch = window.fetch;
        window.fetch = (...args) => {
            const pending = origFetch(...args);
            pending.then(() => {});
            return pending;
        };
        """
    )
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    page.on(
        "console",
        lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
    )

    def delay_api(route):
        if (
            "/api/v1/pricing" in route.request.url
            or "/api/v1/sources" in route.request.url
            or "/api/v1/account" in route.request.url
        ):
            import time

            time.sleep(0.15)
        route.continue_()

    page.route(live_site + "/api/v1/**", delay_api)

    page.goto(live_site + "/")
    pricing = page.locator("#pricing")
    select = pricing.get_by_label("Pricing region")
    select.select_option("US")
    select.select_option("GB")
    select.select_option("EU")
    expect(pricing).to_contain_text("€29", timeout=15000)

    # Sign in and exercise SourceManager + SourcePreview + SettingsPage under delayed fetches.
    page.goto(live_site + "/login/?next=/admin/sources/")
    login_page(page, "admin", password)
    expect(page.get_by_role("heading", name="Sources", exact=True)).to_be_visible(
        timeout=15000
    )
    page.get_by_role("button", name="Write FAQ").click()
    library = page.get_by_role("region", name="Source library")
    for title, question, answer in [
        ("Hours FAQ", "Saturday hours?", "Open 9 am to noon."),
        ("Refund FAQ", "Refund rule?", "Refunds within 14 days."),
    ]:
        page.get_by_label("Source title").fill(title)
        page.get_by_label("Question", exact=True).fill(question)
        page.get_by_label("Answer", exact=True).fill(answer)
        page.get_by_role("button", name="Save draft").click()
        expect(library.get_by_role("button", name=title, exact=False)).to_be_visible(
            timeout=15000
        )
    library.get_by_role("button", name="Hours FAQ", exact=False).click()
    library.get_by_role("button", name="Refund FAQ", exact=False).click()

    # Trigger quick transitions across Sources -> Settings while fetches are delayed
    page.get_by_role("link", name="Account settings").click()
    expect(page.get_by_label("Display name")).to_have_value("admin", timeout=15000)
    page.get_by_role("link", name="Back to sources").click()
    expect(page.get_by_role("heading", name="Sources", exact=True)).to_be_visible(
        timeout=15000
    )
    expect(page.locator(".error")).to_have_count(0)

    unhandled = page.evaluate("window.__unhandledRejections")
    assert unhandled == []
    assert page_errors == []
    assert console_errors == []
