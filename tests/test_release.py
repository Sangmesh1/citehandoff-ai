"""Local deployment rehearsal using the built Next.js export and real SQLite snapshots."""

import sys
from contextlib import closing
from dataclasses import replace

import pytest
from app import cli
from app.db import MIGRATIONS, connect
from app.main import create_app
from app.services import usage
from cryptography.fernet import Fernet, InvalidToken
from fastapi.testclient import TestClient
from playwright.sync_api import expect


def test_static_build_and_dashboard_in_browser(
    page, live_site, client, settings, db, password, offline_search, sign_in
):
    for path in [
        "/",
        "/widget/",
        "/admin/sources/",
        "/operator/handoffs/",
        "/operator/leads/",
        "/operator/dashboard/",
    ]:
        response = page.goto(live_site + path, wait_until="commit")
        assert (
            response.status == 200 and "text/html" in response.headers["content-type"]
        )
        if path != "/":
            assert client.get(path.rstrip("/")).status_code == 200
        if path not in ("/", "/widget/"):
            expect(page.get_by_role("heading", name="Staff sign in")).to_be_visible(
                timeout=15000
            )
    assert client.get("/embed.js").status_code == 200
    assert client.get("/tests/fixtures/support-v1.json").status_code == 404
    assert client.get("/api/v1/no-such-route").json()["error"]["code"] == "not_found"
    assert client.get("/operator/unknown/").status_code == 404
    cid = client.post("/api/v1/conversations", json={}).json()["conversation_id"]
    with (
        usage.scope(db, settings, conversation_id=cid),
        usage.call("select_passages", usage.SELECTOR, "low"),
    ):
        pass
    page.get_by_label("Username").fill("operator")
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("link", name="Dashboard").click()
    quality = page.get_by_role("region", name="Evaluation results")
    costs = page.get_by_role("region", name="Usage and costs")
    expect(quality).to_contain_text("No evaluation runs yet", timeout=15000)
    costs.get_by_label("From", exact=True).fill("2026-12-16")
    costs.get_by_label("To (exclusive)").fill("2026-12-17")
    apply = costs.get_by_role("button", name="Apply filters")
    apply.click()
    expect(costs.get_by_role("table")).to_contain_text(usage.SELECTOR)
    expect(costs.locator("dl")).to_contain_text("Unavailable")
    quality.get_by_role("button", name="Run evaluation").click()
    expect(quality.locator(".badge")).to_have_text("completed", timeout=30000)
    expect(quality).to_contain_text("5 / 5 confirmed")
    # The workflow double gives every passage the same embedding. Verify the dashboard
    # reports the resulting failures faithfully. Only the separate real-model gate grades quality.
    auth = sign_in("operator")
    run = client.get("/api/v1/evals/runs", headers=auth).json()["items"][0]
    report = client.get("/api/v1/evals/runs/" + run["run_id"], headers=auth).json()
    recall = report["metrics"]["handoff_recall"]
    assert recall["required"] == 10
    expect(quality).to_contain_text(f"{recall['routed']} / 10 required")
    for failure in report["failures"]:
        expect(quality).to_contain_text(failure["case_id"])
    expect(quality).to_contain_text("Unconfirmed saves 0")
    expect(quality.get_by_role("article")).to_have_count(4)
    table = costs.get_by_role("table")
    expect(table).to_contain_text(usage.EMBEDDER, timeout=12000)
    expect(table).to_contain_text(usage.SELECTOR)
    costs.get_by_role("combobox", name="Model", exact=True).select_option(
        usage.EMBEDDER
    )
    apply.click()
    expect(table).to_contain_text(usage.EMBEDDER)
    expect(table).not_to_contain_text(usage.SELECTOR)
    expect(table).to_contain_text("$0.00")
    expect(costs).to_contain_text("0 Conversations")
    page.set_viewport_size({"width": 375, "height": 720})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    costs.get_by_role("combobox", name="Model", exact=True).select_option(
        usage.SELECTOR
    )
    apply.click()
    expect(table).to_contain_text("Unavailable")
    expect(costs).to_contain_text("Missing usage or pricing")
    costs.get_by_label("To (exclusive)").fill("2026-12-16")
    apply.click()
    expect(costs.get_by_role("alert")).to_contain_text("end date after")
    assert db.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 0


def test_upgrade_follow_up_offers_from_v5_backup(settings, tmp_path, monkeypatch):
    snapshot = tmp_path / "prior.enc"
    recovered = tmp_path / "recovered.db"
    monkeypatch.setenv("CITEHANDOFF_BACKUP_KEY", Fernet.generate_key().decode())
    with closing(connect(settings.db_path)) as old, old:
        for migration in MIGRATIONS[:5]:
            old.executescript(migration.read_text(encoding="utf-8"))
        old.execute("INSERT INTO conversations VALUES ('v','digest','later','now')")
        old.execute(
            """INSERT INTO turns VALUES
               ('t','v','r','hash','Call me','clarify','Review',NULL,'now','prepare_lead')"""
        )
    cli.backup(settings.db_path, snapshot)
    cli.restore(snapshot, recovered)
    with (
        TestClient(create_app(replace(settings, db_path=recovered))),
        closing(connect(recovered)) as db,
    ):
        assert db.execute("PRAGMA user_version").fetchone()[0] == 6
        assert (
            db.execute("SELECT proposed_tool FROM turns").fetchone()[0]
            == "prepare_lead"
        )
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT count(*) FROM leads").fetchone()[0] == 0


def test_restore_snapshot_and_replay(
    client, db, admin, settings, offline_search, tmp_path, monkeypatch
):
    assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    faq = {
        "title": "Bookings",
        "question": "Workshop seats",
        "answer": "Each workshop has eight seats.",
    }
    version = client.post("/api/v1/sources/faqs", headers=admin, json=faq).json()[
        "version_id"
    ]
    publish = f"/api/v1/sources/versions/{version}/publish"
    client.post(
        publish, headers=admin, json={"approved": True, "expected_revision": 1}
    ).raise_for_status()
    visitor = client.post("/api/v1/conversations", json={}).json()
    auth = {
        "Authorization": "Bearer " + visitor["token"],
        "Idempotency-Key": "restore-1",
    }
    conversation = {"conversation_id": visitor["conversation_id"]}
    message = {
        **conversation,
        "message": "How many seats does each workshop have?",
        "request_id": "restore-turn",
    }
    turn = client.post("/api/v1/chat", headers=auth, json=message).json()
    assert turn["outcome"] == "answer"
    passage = (
        f"/api/v1/chat/{turn['turn_id']}/passages/{turn['citations'][0]['passage_id']}"
    )
    original = client.get(passage, headers=auth).json()
    assert original["body"] == faq["answer"]
    details = {
        **conversation,
        "contact_method": "email",
        "contact_value": "backup@example.org",
        "request": "Discuss a booking",
    }
    preview = client.post("/api/v1/leads/preview", headers=auth, json=details).json()
    body = {**conversation, **preview, "confirmed": True}
    first = client.post("/api/v1/leads", headers=auth, json=body)
    assert first.status_code == 201
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("CITEHANDOFF_BACKUP_KEY", key)
    monkeypatch.setenv("CITEHANDOFF_DB", str(settings.db_path))
    snapshot = tmp_path / "archive" / "verified.enc"
    target = tmp_path / "new-volume" / "data.db"
    monkeypatch.setattr(sys, "argv", ["app.cli", "backup", str(snapshot)])
    cli.main()
    assert (
        b"SQLite format" not in snapshot.read_bytes()
        and b"backup@example.org" not in snapshot.read_bytes()
    )
    with pytest.raises(FileExistsError):
        cli.backup(settings.db_path, snapshot)
    monkeypatch.setenv("CITEHANDOFF_BACKUP_KEY", Fernet.generate_key().decode())
    with pytest.raises(InvalidToken):
        cli.restore(snapshot, target)
    assert not target.exists()
    monkeypatch.setenv("CITEHANDOFF_BACKUP_KEY", key)
    monkeypatch.setattr(sys, "argv", ["app.cli", "restore", str(snapshot), str(target)])
    cli.main()
    with pytest.raises(FileExistsError):
        cli.restore(snapshot, target)
    fresh = replace(settings, db_path=target, preview_secret=Fernet.generate_key())
    with TestClient(create_app(fresh)) as restored, closing(connect(target)) as check:
        assert check.execute("PRAGMA foreign_key_check").fetchall() == []
        assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert restored.get(passage, headers=auth).json() == original
        assert restored.post("/api/v1/chat", headers=auth, json=message).json() == turn
        replay = restored.post("/api/v1/leads", headers=auth, json=body)
        assert replay.status_code == 200 and replay.json() == first.json()
        assert check.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 1
        assert check.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == 2
    assert db.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 1
