"""The five M2 cases use a local, deterministic encoder and isolated SQLite databases."""

import json
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from app.config import timestamp
from app.db import connect, migrate
from app.retrieval import bm25, hybrid, vectors
from playwright.sync_api import expect

SOURCES = "/api/v1/sources"


def unit(axis: int) -> np.ndarray:
    vector = np.zeros(vectors.DIMENSIONS, dtype="<f4")
    vector[axis] = 1
    return vector


@pytest.fixture(autouse=True)
def fixed_embeddings(monkeypatch):
    def encode(texts):
        return [
            unit(0 if "Saturday coverage" in t or "help on the weekend" in t else 1)
            for t in texts
        ]

    monkeypatch.setattr(vectors, "encode", encode)


def draft(client, admin, body, previous=None):
    response = client.post(
        f"{SOURCES}/faqs",
        headers=admin,
        json={
            "title": "Studio guide",
            "question": "Hours",
            "answer": body,
            "source_id": previous["source_id"] if previous else None,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def publish(client, admin, version, **overrides):
    return client.post(
        f"{SOURCES}/versions/{version['version_id']}/publish",
        headers=admin,
        json={"approved": True, "expected_revision": version["revision"], **overrides},
    )


def test_publish_swaps_versions_or_rolls_back(
    client, admin, sign_in, db, settings, monkeypatch, page, password
):
    original = draft(client, admin, "Weekday coverage")
    operator = sign_in("operator")
    assert publish(client, operator, original).status_code == 403
    assert publish(client, {}, original).status_code == 401
    assert publish(client, admin, original, approved=False).status_code == 422
    missing = client.post(
        f"{SOURCES}/versions/{original['version_id']}/publish",
        headers=admin,
        json={"expected_revision": 1},
    )
    assert missing.status_code == 422 and missing.json()["error"]["field"] == "approved"
    assert publish(client, admin, original, approved=1).status_code == 422
    assert publish(client, admin, original, expected_revision=2).status_code == 409
    response = publish(client, admin, original)
    assert response.json() == {
        "version_id": original["version_id"],
        "state": "published",
        "indexed": 1,
    }
    replacement = draft(client, admin, "Saturday coverage", original)

    def live():
        return [
            hit.version_id
            for hit in hybrid.retrieve(db, "coverage", now=settings.now()).hits
        ]

    with monkeypatch.context() as patch:

        def unavailable(texts):
            raise RuntimeError("Private model path")

        patch.setattr(vectors, "encode", unavailable)
        failure = publish(client, admin, replacement)
        assert failure.status_code == 503 and "Private model path" not in failure.text
    assert live() == [original["version_id"]]

    # Fail after withdrawing v1 and writing the new FTS row. Both indexes must roll back.
    with db:
        db.execute("""CREATE TRIGGER fail_vectors BEFORE INSERT ON passage_vectors
                      BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
    failure = publish(client, admin, replacement)
    assert failure.status_code == 503 and failure.json()["error"]["retryable"]
    assert live() == [original["version_id"]]
    assert (
        db.execute("SELECT body FROM passage_fts").fetchall()[0][0]
        == "Weekday coverage"
    )
    assert db.execute("SELECT count(*) FROM passage_vectors").fetchone()[0] == 1
    with db:
        db.execute("DROP TRIGGER fail_vectors")

    # Retry via the real browser against the same temporary database.
    page.goto("/")
    page.get_by_label("Username").fill("admin")
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    button = page.get_by_role("button", name="Publish", exact=True)
    expect(button).to_be_disabled(timeout=15000)
    page.get_by_role("checkbox", name="I approve this revision for search.").check()
    button.click()
    library = page.get_by_role("region", name="Source library")
    expect(
        library.get_by_role("button", name="Studio guide Rev 2 Published")
    ).to_be_visible()
    expect(
        library.get_by_role("button", name="Studio guide Rev 1 Retired")
    ).to_be_visible()
    assert live() == [replacement["version_id"]]
    assert db.execute("SELECT count(*) FROM passage_fts").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM passage_vectors").fetchone()[0] == 1
    assert publish(client, admin, original).status_code == 409
    retire = f"{SOURCES}/versions/{replacement['version_id']}/retire"
    assert client.post(retire, headers=operator, json={}).status_code == 403
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Retire", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("article .ordinal").first.evaluate(
        "element => getComputedStyle(element).whiteSpace === 'nowrap'"
    )
    page.get_by_role("button", name="Confirm retirement").click()
    expect(
        library.get_by_role("button", name="Studio guide Rev 2 Retired")
    ).to_be_visible()
    assert live() == []
    for table in ("passage_vectors", "passage_fts"):
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
    assert client.post(retire, headers=admin, json={}).status_code == 409
    assert (
        client.post(
            f"{SOURCES}/versions/absent/retire", headers=admin, json={}
        ).status_code
        == 404
    )

    # Another admin can create a newer draft while the model is running.
    third = draft(client, admin, "New terms", replacement)
    latest = {}
    real_encode = vectors.encode

    def concurrent_edit(texts):
        latest.update(draft(client, admin, "Revised terms", third))
        return real_encode(texts)

    monkeypatch.setattr(vectors, "encode", concurrent_edit)
    assert publish(client, admin, third).status_code == 409
    assert publish(client, admin, third).status_code == 409
    with db:
        db.execute(
            "UPDATE source_versions SET expires_at=? WHERE id=?",
            (timestamp(settings.now()), latest["version_id"]),
        )
    assert publish(client, admin, latest).status_code == 422
    assert (
        db.execute(
            "SELECT count(*) FROM source_versions WHERE state='published'"
        ).fetchone()[0]
        == 0
    )


def test_filter_before_top_k(client, admin, db, settings, tmp_path):
    at = timestamp(settings.now())
    # Deliberately leave stale index entries with better keyword and semantic scores.
    # Twelve of each would crowd out the single eligible item if filtering came last.
    for state in ("draft", "expired", "retired"):
        version = draft(client, admin, "Inactive")
        with db:
            if state != "draft":
                db.execute(
                    """UPDATE source_versions SET state=?, approved_by=created_by,
                              published_at=?, expires_at=? WHERE id=?""",
                    (
                        "published" if state == "expired" else "retired",
                        at,
                        at if state == "expired" else None,
                        version["version_id"],
                    ),
                )
            for ordinal in range(2, 14):
                pid = db.execute(
                    "INSERT INTO passages(version_id,ordinal,section,body) VALUES(?,?,?,?)",
                    (version["version_id"], ordinal, "Hours", "support " * 10),
                ).lastrowid
                db.execute(
                    "INSERT INTO passage_fts(rowid,section,body) VALUES (?,?,?)",
                    (pid, "Hours", "support " * 10),
                )
                db.execute(
                    "INSERT INTO passage_vectors VALUES (?,?,?,?)",
                    (pid, vectors.MODEL, vectors.DIMENSIONS, unit(1).tobytes()),
                )
    active = draft(
        client, admin, "Saturday coverage includes support for the Studio plan."
    )
    assert publish(client, admin, active).status_code == 200
    pid = db.execute(
        "SELECT id FROM passages WHERE version_id=?", (active["version_id"],)
    ).fetchone()[0]
    assert [item[0] for item in bm25.search(db, "support", at)] == [pid]
    assert vectors.search(db, unit(1), at) == [(pid, 0.0)]
    results = hybrid.retrieve(db, "support", now=settings.now())
    assert [hit.passage_id for hit in results.hits] == [pid]
    assert not results.can_verify
    other = tmp_path / "other.db"
    migrate(other)
    with closing(connect(other)) as business:
        assert not hybrid.retrieve(business, "support", now=settings.now()).hits


def test_bm25_exact_and_vector_paraphrase(client, admin, db, settings):
    at = timestamp(settings.now())
    for index in range(12):
        version = draft(client, admin, f"Plan ID ST{index} is active.")
        assert publish(client, admin, version).status_code == 200
    weekend = draft(client, admin, "Saturday coverage")
    assert publish(client, admin, weekend).status_code == 200
    terms = bm25.search(db, "Plan ST7", at)
    assert len(terms) == 10
    assert (
        db.execute("SELECT body FROM passages WHERE id=?", (terms[0][0],)).fetchone()[0]
        == "Plan ID ST7 is active."
    )
    assert bm25.search(db, '* " ( )', at) == []
    question = "help on the weekend"
    assert not bm25.search(db, question, at)
    semantic = vectors.search(db, vectors.embeddings([question])[0], at)
    assert len(semantic) == 10 and semantic[0][1] == 1
    result = hybrid.retrieve(db, question, now=settings.now())
    assert result.hits[0].version_id == weekend["version_id"] and result.can_verify
    with db:
        db.execute("UPDATE passage_vectors SET model='different'")
    with pytest.raises(ValueError, match="Reindex"):
        hybrid.retrieve(db, question, now=settings.now())


def test_fusion_deduplicates_and_breaks_ties():
    fused = hybrid.fuse([5, 3, 8, 11, 10, 14], [2, 5, 6, 12, 1, 9])
    assert fused[0] == (5, pytest.approx(1 / 61 + 1 / 62))
    assert [pid for pid, _ in fused] == [5, 2, 3, 6, 8]
    assert hybrid.fuse([8, 8], [8]) == [(8, pytest.approx(2 / 61))]
    assert hybrid.fuse([4, 3], [3, 4])[0][0] == 3
    assert hybrid.fuse(list(range(1, 12)), [11])[0][0] == 1
    assert hybrid.fuse([], []) == []


def test_confidence_boundary(client, admin, db, settings):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures/calibration.json").read_text()
    )
    assert (
        fixture["model"] == vectors.MODEL and fixture["threshold"] == hybrid.THRESHOLD
    )
    assert not hybrid.confidence_gate(0.749, 0.75)
    assert hybrid.confidence_gate(0.75, 0.75)
    assert not hybrid.confidence_gate(1.0, None)
    assert not hybrid.confidence_gate(None, 0.75)
    assert not hybrid.confidence_gate(1.0, 0.75, conflict=True)
    assert not hybrid.confidence_gate(1.0, 0.75, covered=False)
    assert not hybrid.confidence_gate(1.0, 0.75, stale=True)
    for amount in ("$15", "$25"):
        version = draft(client, admin, f"Studio costs {amount} per month.")
        assert publish(client, admin, version).status_code == 200
    result = hybrid.retrieve(db, "Studio price", now=settings.now(), threshold=0.75)
    assert result.confidence == 1.0 and not result.can_verify


def test_price_conflict_distinguishes_plans_periods_and_thresholds():
    multi_plan = [
        hybrid.Hit(
            1,
            "v1",
            "Pricing",
            "Starter plan costs $29 per month, or $290 per year.",
            1.0,
            0.9,
        ),
        hybrid.Hit(
            2,
            "v1",
            "Pricing",
            "Pro plan costs $99 per month, or $990 per year.",
            0.9,
            0.85,
        ),
        hybrid.Hit(
            3,
            "v1",
            "Shipping",
            "Orders over $50 qualify for free standard shipping, or $8 standard shipping.",
            0.8,
            0.8,
        ),
    ]
    assert not hybrid.price_conflict(
        multi_plan, "What is the monthly price of the Starter plan?"
    )
    assert not hybrid.price_conflict(
        multi_plan, "What is the annual price of the Starter plan?"
    )
    assert not hybrid.price_conflict(multi_plan, "What are your support hours?")
    assert not hybrid.price_conflict(multi_plan)

    same_plan_diff = [
        hybrid.Hit(1, "v1", "Atlas", "Atlas costs $30 per month.", 1.0, 0.9),
        hybrid.Hit(2, "v2", "Atlas", "Atlas pricing is $45 per month.", 0.9, 0.9),
    ]
    assert hybrid.price_conflict(
        same_plan_diff, "What is the monthly price of the Atlas plan?"
    )
    assert hybrid.price_conflict(same_plan_diff)

    tier_variant = [
        hybrid.Hit(1, "v1", "Plans", "Studio plan costs $15 per month.", 1.0, 0.9),
        hybrid.Hit(
            2, "v1", "Plans", "Studio Plus plan costs $30 per month.", 0.9, 0.85
        ),
    ]
    assert not hybrid.price_conflict(
        tier_variant, "What is the monthly price of the Studio plan?"
    )
