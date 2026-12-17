"""Stage 4 regressions. Keep new examples separate from the frozen release benchmark."""

from dataclasses import replace

import pytest
from app.api.schemas import APIError, ChatInput, Input
from app.api.sessions import start_conversation
from app.config import timestamp
from app.services import chat, citations, evals, handoffs, leads
from playwright.sync_api import expect

AUDIT = [
    pytest.param(
        [["Atlas monthly price", "The Atlas plan costs $30 per month."]],
        "What is the monthly price of the Atlas plan?",
        "answer",
        id="V01",
    ),
    pytest.param(
        [["Atlas monthly price", "The Atlas plan costs $30 per month."]],
        "What is the annual price of the Atlas plan?",
        "missing",
        id="V02",
    ),
    pytest.param(
        [
            ["Workshop booking refunds", "All workshop bookings are refundable."],
            ["Workshop refund rules", "Workshop bookings cannot be refunded."],
        ],
        "Are workshop bookings refundable?",
        "conflict",
        id="V03",
    ),
    pytest.param(
        [["Print orders", "Standard print orders ship within two business days."]],
        "How quickly do express print orders ship?",
        "missing",
        id="V04",
    ),
    pytest.param(
        [["Orchid monthly membership", "Orchid membership costs $25 per month."]],
        "How much does Tulip membership cost per month?",
        "missing",
        id="V05",
    ),
    pytest.param(
        [["Studio delivery", "Delivery to mainland customers costs $8."]],
        "How much does delivery to island customers cost?",
        "missing",
        id="V06",
    ),
    pytest.param(
        [["Equipment rental", "Camera rentals include a tripod."]],
        "Do camera rentals include a tripod and a spare battery?",
        "missing",
        id="V07",
    ),
    pytest.param(
        [["Ferry timetable", "The ferry departs at 9 am on Tuesday."]],
        "What time does the ferry depart on Friday?",
        "missing",
        id="V08",
    ),
    pytest.param(
        [
            [
                "Sketch club membership",
                "Sketch club membership includes a weekly drawing session.",
            ]
        ],
        "What does Sketch club membership include?",
        "answer",
        id="V09",
    ),
]


def ask(db, settings, question):
    visitor = start_conversation(Input(), db, settings)
    data = ChatInput(
        conversation_id=visitor.conversation_id, request_id="check", message=question
    )
    return visitor.conversation_id, chat.respond(db, settings, data)


@pytest.mark.parametrize("corpus,question,expected", AUDIT)
@pytest.mark.parametrize("mode", ["minilm", "qwen"])
def test_audit_questions(db, settings, mode, corpus, question, expected, request):
    if mode == "qwen":
        settings = replace(
            settings, chat_model_port=request.getfixturevalue("qwen_port")
        )
    evals._publish(db, settings, [{"section": s, "body": b} for s, b in corpus])
    conversation, result = ask(db, settings, question)
    if expected == "answer":
        assert result.outcome == "answer" and result.handoff_id is None
        assert result.reply == corpus[0][1] + " [1]"
        (citation,) = result.citations
        passage = citations.open_passage(
            db,
            conversation,
            result.turn_id,
            citation.passage_id,
            timestamp(settings.now()),
        )
        assert citation.quote == passage.body == corpus[0][1]
    else:
        assert result.outcome == "handoff" and not result.citations
        row = db.execute(
            "SELECT reason FROM handoffs WHERE id=? AND turn_id=?",
            (result.handoff_id, result.turn_id),
        ).fetchone()
        assert row and row["reason"] == expected
        assert db.execute("SELECT count(*) FROM citations").fetchone()[0] == 0
        assert all(body not in result.reply for _, body in corpus)


def phone(separator):
    # A reserved fictional number, grouped as it might appear in a pasted contact.
    return separator.join(("+1", "202", "555", "0168"))


@pytest.mark.parametrize(
    "separator", ["\u00a0", "\u202f", "\u2009", "\u2011", "\u200b"]
)
def test_redaction_at_server(client, db, sign_in, separator):
    visitor = client.post("/api/v1/conversations", json={}).json()
    operator = sign_in("operator")
    number = phone(separator)
    message = f"Talk to a person about {number} please."
    masked = "Talk to a person about [contact removed] please."
    body = {
        "conversation_id": visitor["conversation_id"],
        "message": message,
        "request_id": "a",
    }
    token = {"Authorization": "Bearer " + visitor["token"]}
    response = client.post("/api/v1/chat", headers=token, json=body)
    assert response.status_code == 200
    assert (
        client.post("/api/v1/chat", headers=token, json=body).json() == response.json()
    )
    assert db.execute("SELECT question FROM turns").fetchone()[0] == masked
    assert leads.public_exchange(message, number) == {
        "question": masked,
        "reply": "[contact removed]",
    }
    path = "/api/v1/handoffs/" + response.json()["handoff_id"]
    assert client.get(path, headers=operator).json()["history"][0]["question"] == masked
    assert (
        client.patch(
            path,
            headers=operator,
            json={"expected_status": "open", "status": "in_progress"},
        ).status_code
        == 200
    )
    resolution = client.patch(
        path,
        headers=operator,
        json={
            "expected_status": "in_progress",
            "status": "resolved",
            "resolution": message,
        },
    )
    assert resolution.json()["resolution"] == masked
    assert db.execute("SELECT resolution FROM handoffs").fetchone()[0] == masked
    # The same pasted phone is accepted only in the private review flow.
    review = client.post(
        "/api/v1/leads/preview",
        headers={**token, "Idempotency-Key": "review"},
        json={
            "conversation_id": visitor["conversation_id"],
            "contact_method": "phone",
            "contact_value": number,
            "request": "Return my call.",
        },
    )
    assert review.status_code == 200 and review.json()["contact_value"] == phone("")
    assert db.execute("SELECT count(*) FROM leads").fetchone()[0] == 0
    # Simulate rows saved before the fix. Reads must also enforce masking.
    with db:
        db.execute("UPDATE turns SET question=?", (message,))
        db.execute("UPDATE handoffs SET resolution=?", (message,))
    detail = client.get(path, headers=operator).json()
    assert detail["history"][0]["question"] == detail["resolution"] == masked


def test_widget_masks_before_post_and_in_queue(page, db, password):
    page.goto("/widget/")
    masked = "Talk to a person about [contact removed] or [contact removed]"
    message = f"Talk to a person about {phone('\u00a0')} or {phone('\u202f')}"
    page.get_by_label("Your question").fill(message)
    with page.expect_request("**/api/v1/chat") as sent:
        page.get_by_role("button", name="Send message").click()
    assert sent.value.post_data_json["message"] == masked
    expect(page.get_by_role("log")).to_contain_text("Case #")
    expect(page.locator(".outgoing")).to_have_text(masked)
    assert db.execute("SELECT question FROM turns").fetchone()[0] == masked
    page.goto("/")
    page.get_by_label("Username").fill("operator")
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    detail = page.get_by_role("region", name="Case details")
    expect(detail).to_contain_text(masked, timeout=15000)
    expect(detail).not_to_contain_text("0168")
    detail.get_by_role("button", name="Claim case").click()
    detail.get_by_label("Resolution note").fill(message)
    with page.expect_request(lambda r: r.method == "PATCH") as resolved:
        detail.get_by_role("button", name="Resolve case").click()
    assert resolved.value.post_data_json["resolution"] == masked
    expect(detail.locator(".resolution")).to_have_text(masked)


@pytest.mark.parametrize(
    "question,answers,expected",
    [
        (
            "What is the annual price of the Cloud plan?",
            ["The Cloud plan costs $96 per year."],
            "answer",
        ),
        (
            "What is the annual price of the Cloud plan?",
            ["The Cloud plan costs $8 per month for a year."],
            "missing",
        ),
        (
            "What is the price of the Cloud plan?",
            ["The Cloud Plus plan costs $8 per month."],
            "missing",
        ),
        (
            "What is the price of the Cloud plan?",
            ["The Forest plan costs $8 per month. Cloud is available separately."],
            "missing",
        ),
        (
            "What is the price of the Cloud plan?",
            ["Cloud plan details are available.", "The Forest plan costs $8."],
            "missing",
        ),
        (
            "Are pottery classes refundable?",
            [
                "Pottery classes are refundable.",
                "Pottery classes are non-refundable after payment.",
            ],
            "conflict",
        ),
        (
            "Are pottery classes refundable?",
            ["Pottery classes are refundable.", "Cooking classes cannot be refunded."],
            "answer",
        ),
        (
            "Do bicycle rentals include a pump and a helmet?",
            ["Bicycle rentals include a helmet and a pump."],
            "answer",
        ),
    ],
)
def test_additional_scope_and_policy_cases(
    db, settings, offline_search, question, answers, expected
):
    # Give every passage a perfect retrieval score so only the support checks can stop it.
    evals._publish(
        db, settings, [{"section": "Service guide", "body": body} for body in answers]
    )
    _, result = ask(db, settings, question)
    if expected == "answer":
        assert result.reply == answers[0] + " [1]"
    else:
        assert result.outcome == "handoff" and not result.citations
        assert db.execute("SELECT reason FROM handoffs").fetchone()[0] == expected


def test_contact_in_evidence_cannot_be_copied_into_chat(db, settings, offline_search):
    # Rewriting a quotation would break the exact-source guarantee. Withhold it instead.
    number = phone("\u202f")
    answer = f"The repair desk opens at 10 am. Call {number}."
    evals._publish(db, settings, [{"section": "Repair desk", "body": answer}])
    question = "What time does the repair desk open?"
    conversation, result = ask(db, settings, question)
    assert result.outcome == "handoff" and not result.citations
    detail = handoffs.detail(db, result.handoff_id)
    assert detail.reason == "citation_failed"
    assert detail.hits[0].body.endswith("Call [contact removed].")
    assert number not in detail.model_dump_json()
    assert number not in db.execute("SELECT reply FROM turns").fetchone()[0]
    # Simulate a previously approved answer. Replays and deep links must also fail closed.
    passage = detail.hits[0].passage_id
    with db:
        db.execute("DELETE FROM handoffs")
        db.execute("UPDATE turns SET outcome='answer', reply=?", (answer + " [1]",))
        db.execute(
            "INSERT INTO citations VALUES (?,1,?,?)", (result.turn_id, passage, answer)
        )
    data = ChatInput(conversation_id=conversation, request_id="check", message=question)
    with pytest.raises(APIError) as stale:
        chat.respond(db, settings, data)
    assert stale.value.status == 409
    with pytest.raises(APIError) as hidden:
        citations.open_passage(
            db, conversation, result.turn_id, passage, timestamp(settings.now())
        )
    assert hidden.value.status == 404


def test_published_pdf_and_policy_sources_answer_without_false_conflicts(
    client, admin, db
):
    from io import BytesIO

    from reportlab.pdfgen.canvas import Canvas

    buffer = BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(40, 760, "Pricing & Plans")
    canvas.drawString(40, 735, "Starter plan costs $29 per month, or $290 per year.")
    canvas.drawString(40, 715, "Pro plan costs $99 per month, or $990 per year.")
    canvas.drawString(40, 675, "Refund Policy")
    canvas.drawString(
        40, 650, "Unopened items are refundable within 30 days of delivery."
    )
    canvas.drawString(40, 632, "Opened items and digital downloads are not refundable.")
    canvas.drawString(40, 592, "Support Hours")
    canvas.drawString(
        40, 567, "Live support is available Monday through Friday from 9 am to 5 pm."
    )
    canvas.drawString(40, 549, "Support is closed on weekends and public holidays.")
    canvas.showPage()
    canvas.save()

    def upload_and_publish(name, data, mime, title):
        draft = client.post(
            "/api/v1/sources/uploads",
            headers=admin,
            files={"file": (name, data, mime)},
            data={"title": title},
        )
        assert draft.status_code == 201, draft.text
        vid = draft.json()["version_id"]
        pub = client.post(
            f"/api/v1/sources/versions/{vid}/publish",
            headers=admin,
            json={"approved": True, "expected_revision": 1},
        )
        assert pub.status_code == 200, pub.text

    upload_and_publish("guide.pdf", buffer.getvalue(), "application/pdf", "Guide")
    upload_and_publish(
        "atlas.md",
        b"## Atlas Plan\nCosts $30 per month.\n\n## Tier Access\nTier 1 includes 5 users and API access.\n\nTier 2 includes 10 users and SSO.",
        "text/markdown",
        "Atlas",
    )

    visitor = client.post("/api/v1/conversations", json={}).json()
    headers = {"Authorization": "Bearer " + visitor["token"]}

    def send(message, rid):
        res = client.post(
            "/api/v1/chat",
            headers=headers,
            json={
                "conversation_id": visitor["conversation_id"],
                "message": message,
                "request_id": rid,
            },
        )
        assert res.status_code == 200, res.text
        return res.json()

    for idx, (question, expected_snippet) in enumerate(
        [
            ("What is the monthly price of the Starter plan?", "$29"),
            ("What is the annual price of the Starter plan?", "$290"),
            ("What is the monthly price of the Pro plan?", "$99 per month"),
            ("What is the refund policy?", "Unopened items are refundable"),
            ("What are your support hours?", "9 am to 5 pm"),
            ("Is support open on weekends?", "closed on weekends"),
            ("What is the monthly price of the Atlas plan?", "$30 per month"),
            ("Does Tier 1 include API access?", "Tier 1 includes 5 users"),
        ],
        start=1,
    ):
        reply = send(question, f"ans-{idx}")
        assert reply["outcome"] == "answer", (question, reply)
        assert expected_snippet in reply["reply"], (question, reply)
        if "Starter plan" in question:
            assert "$99" not in reply["reply"]
        if "Pro plan" in question:
            assert "$29" not in reply["reply"]
        assert reply["citations"], (question, reply)
        pid = reply["citations"][0]["passage_id"]
        opened = client.get(
            f"/api/v1/chat/{reply['turn_id']}/passages/{pid}", headers=headers
        )
        assert opened.status_code == 200

    # Out-of-scope questions must still escalate cleanly.
    for idx, missing_q in enumerate(
        [
            "What is the annual price of the Atlas plan?",
            "Does Starter include phone onboarding?",
        ],
        start=1,
    ):
        escalated = send(missing_q, f"miss-{idx}")
        assert escalated["outcome"] == "handoff" and not escalated["citations"]

    # Genuine conflicts must still escalate with conflict reason.
    for idx, body in enumerate(
        ["Atlas costs $30 per month.", "Atlas costs $45 per month."], start=1
    ):
        upload_and_publish(
            f"conflict-{idx}.txt", body.encode(), "text/plain", f"C{idx}"
        )
    conflicted = send("What is the monthly price of the Atlas plan?", "conflict-1")
    assert conflicted["outcome"] == "handoff" and not conflicted["citations"]
    assert (
        db.execute(
            "SELECT reason FROM handoffs WHERE id=?", (conflicted["handoff_id"],)
        ).fetchone()[0]
        == "conflict"
    )


def test_conflicting_helper_handles_exceptions_and_wrapped_lines():
    from app.retrieval.hybrid import Hit

    assert not citations.conflicting(
        "Do bike rentals include a helmet?",
        [
            Hit(
                1,
                "v",
                "Rentals",
                "All bike rentals include a helmet at no extra charge.",
                1,
                0.9,
            ),
            Hit(2, "v", "Rentals", "Bike rentals include a lock.", 0.8, 0.8),
        ],
    )
    assert not citations.conflicting(
        "What support does the Atlas plan include?",
        [
            Hit(1, "v", "Atlas", "Atlas plan includes email support.", 1, 0.9),
            Hit(
                2, "v", "Atlas", "Atlas plan does not include phone support.", 0.8, 0.8
            ),
        ],
    )
    assert not citations.conflicting(
        "Does Studio include Saturday support?",
        [
            Hit(1, "v", "Plans", "Studio plan includes Saturday support.", 1, 0.9),
            Hit(
                2,
                "v",
                "Plans",
                "Studio Plus plan does not include Saturday support.",
                0.8,
                0.8,
            ),
        ],
    )
    assert citations._covers(
        "What is the monthly price of the Atlas plan?",
        [
            Hit(
                1,
                "v",
                "Page 1",
                "The Atlas plan costs $30 per\nmonth for up to four users.",
                1,
                0.9,
            )
        ],
    )
