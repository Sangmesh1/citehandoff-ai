"""M5 measurement and evaluation checks. Only the release gate uses actual weights."""

import json
import os
import socket
import sqlite3
import subprocess
import time
from dataclasses import replace
from datetime import UTC, datetime
from http.client import HTTPConnection
from pathlib import Path
from threading import Event

import pytest
from app.config import BACKEND, timestamp
from app.main import create_app
from app.retrieval.hybrid import Hit
from app.services import citations, evals, models, usage
from fastapi.testclient import TestClient

RUNS = "/api/v1/evals/runs"
METRICS = "/api/v1/metrics"
WINDOW = {"from": "2026-12-16", "to": "2026-12-17"}
SUITE = {"suite": "support-v1"}


def poll(client, auth, run_id, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = client.get(f"{RUNS}/{run_id}", headers=auth).json()
        if result["status"] in ("completed", "failed"):
            return result
        assert result["metrics"] is None and result["failures"] == []
        time.sleep(0.15)
    pytest.fail("Evaluation did not finish")


@pytest.fixture
def qwen_port():
    if os.getenv("CITEHANDOFF_QWEN_PORT"):
        yield int(os.environ["CITEHANDOFF_QWEN_PORT"])
        return
    cache = BACKEND / "model-cache"
    binary = Path(
        os.getenv(
            "CITEHANDOFF_LLAMA_SERVER", cache / "llama-b13377" / "llama-server.exe"
        )
    )
    weights = cache / "Qwen3-1.7B-Q4_K_M.gguf"
    if not binary.is_file() or not weights.is_file():
        pytest.fail(
            "Prepare the local Qwen weights and llama-server or set CITEHANDOFF_QWEN_PORT."
        )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = [
        str(binary),
        "-m",
        str(weights),
        "--offline",
        "--no-webui",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "-a",
        usage.SELECTOR,
        "-np",
        "1",
        "-t",
        "3",
        "-c",
        "8192",
        "--reasoning-budget",
        "0",
        "--jinja",
    ]
    server = subprocess.Popen(
        args,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while server.poll() is None and time.monotonic() < deadline:
            connection = HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                connection.request("GET", "/health")
                if connection.getresponse().status == 200:
                    break
            except OSError:
                pass
            finally:
                connection.close()
            time.sleep(0.25)
        else:
            pytest.fail("Local Qwen server did not become ready")
        yield port
    finally:
        server.terminate()
        server.wait(timeout=15)


def test_release_targets_with_local_models(settings, password, db, qwen_port):
    # A polarity reversal changes the verb ending too. Check another business independently.
    policies = [
        Hit(i, "v", "Rental terms", body, 1, 1)
        for i, body in enumerate(
            ["The venue accepts deposits.", "The venue does not accept deposits."]
        )
    ]
    assert citations.conflicting("Does the venue accept deposits?", policies)
    frozen = evals.load_suite()
    cases = frozen["cases"]
    assert len({c["id"] for c in cases}) == len(cases) == 39
    calibration = json.loads(
        (evals.SUITE.parent / "calibration.json").read_text(encoding="utf-8")
    )
    assert not {c.get("question") for c in cases} & {q for q, _ in calibration["cases"]}
    assert not {p["body"] for corpus in frozen["corpora"].values() for p in corpus} & {
        b for _, b in calibration["passages"]
    }
    with TestClient(create_app(replace(settings, chat_model_port=qwen_port))) as client:
        token = client.post(
            "/api/v1/sessions", json={"username": "operator", "password": password}
        ).json()["token"]
        auth = {"Authorization": "Bearer " + token}
        started = time.monotonic()
        create = client.post(RUNS, headers=auth, json=SUITE)
        assert create.status_code == 202, create.text
        run_id = create.json()["run_id"]
        report = poll(client, auth, run_id, timeout=600)
        print(
            "Release seconds", round(time.monotonic() - started, 2), report, flush=True
        )
        assert report["status"] == "completed"
        events = db.execute(
            """SELECT model,count(*) AS calls,sum(input_tokens) AS inputs,
           sum(output_tokens) AS outputs,sum(cost_microusd) AS cost,sum(status='failed') AS failed
           FROM usage_events WHERE run_id=? GROUP BY model""",
            (run_id,),
        ).fetchall()
        print("Usage", [dict(row) for row in events], flush=True)
        rows = db.execute(
            "SELECT * FROM eval_results WHERE run_id=?", (run_id,)
        ).fetchall()
        timings = sorted(r["latency_ms"] for r in rows if r["expected"] == "answer")
        print("Answerable case latency ms", timings, flush=True)
        assert {row["model"] for row in events} == {usage.EMBEDDER, usage.SELECTOR}
        assert all(
            row["inputs"] > 0 and row["cost"] == 0 and not row["failed"]
            for row in events
        )
        assert (
            db.execute(
                "SELECT COUNT(*) FROM usage_events WHERE cost_microusd IS NULL"
            ).fetchone()[0]
            == 0
        )
        assert len(rows) == len(cases)
        metrics = report["metrics"]
        assert (
            metrics["citation_support"]["claims"] >= 17
            and metrics["citation_support"]["rate"] == 1
        )
        assert metrics["handoff_recall"] == {"required": 10, "routed": 10, "rate": 1}
        assert metrics["answer_resolution"]["answerable"] == 20
        assert metrics["answer_resolution"]["correct"] >= 17
        assert metrics["lead_integrity"] == {
            "confirmed": 5,
            "saved_once": 5,
            "unconfirmed_saves": 0,
            "rate": 1,
        }
        assert all(r["correct"] for r in rows if r["expected"] == "unsaved")
        assert all(
            r["failure_code"] not in ("unsupported_claim", "dependency_failed")
            for r in rows
        )


def visitor(client):
    data = client.post("/api/v1/conversations", json={}).json()
    return data["conversation_id"], {"Authorization": "Bearer " + data["token"]}


def record_run(db, settings, status="queued"):
    with db:
        db.execute(
            """INSERT INTO eval_runs(id,suite,suite_hash,model,threshold,status,requested_by,created_at)
            SELECT 'manual','support-v1',?,'local',0.61,?,id,? FROM staff WHERE role='operator'""",
            (evals.SUITE_HASH, status, timestamp(settings.now())),
        )
    return "manual"


def test_run_lifecycle_and_isolation(
    client, admin, db, settings, sign_in, monkeypatch, offline_search
):
    auth = sign_in("operator")
    assert client.get(RUNS).status_code == 401
    assert client.post(RUNS, headers=admin, json=SUITE).status_code == 403
    assert client.get(METRICS, headers=admin, params=WINDOW).status_code == 403
    assert (
        client.post(RUNS, headers=auth, json={"suite": "../private"}).status_code == 422
    )
    assert client.get(RUNS + "?status=oops", headers=auth).status_code == 422
    assert client.get(RUNS + "/unknown", headers=auth).status_code == 404
    conversation, headers = visitor(client)
    turn = {
        "conversation_id": conversation,
        "request_id": "live",
        "message": "Talk to a person",
    }
    assert client.post("/api/v1/chat", headers=headers, json=turn).json()["handoff_id"]
    started = Event()
    resume = Event()
    original = evals.evaluate

    def hold(suite, config):
        started.set()
        assert resume.wait(timeout=15)
        return original(suite, config)

    with monkeypatch.context() as patch:
        patch.setattr(evals, "evaluate", hold)
        response = client.post(RUNS, headers=auth, json=SUITE)
        assert response.status_code == 202 and response.json()["status"] == "queued"
        run_id = response.json()["run_id"]
        try:
            assert started.wait(timeout=10)
            assert client.post(RUNS, headers=auth, json=SUITE).status_code == 409
            assert client.get(f"{RUNS}/{run_id}", headers=auth).json() == {
                "run_id": run_id,
                "status": "running",
                "metrics": None,
                "failures": [],
                "error_code": None,
            }
        finally:
            resume.set()
        result = poll(client, auth, run_id)
    assert result["status"] == "completed"
    assert result["metrics"]["answer_resolution"]["answerable"] == 20
    assert result["metrics"]["lead_integrity"]["saved_once"] == 5
    assert db.execute("SELECT COUNT(*) FROM eval_results").fetchone()[0] == 39
    for table, size in [
        ("conversations", 1),
        ("turns", 1),
        ("handoffs", 1),
        ("leads", 0),
        ("sources", 0),
    ]:
        assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == size
    assert {row[0] for row in db.execute("SELECT run_id FROM usage_events")} == {run_id}
    totals = client.get(METRICS, headers=auth, params=WINDOW).json()
    assert totals["chat_cost_microusd"] == 0 and totals["handoffs_by_reason"] == {
        "requested": 1
    }
    assert (
        client.get(RUNS + "?status=completed", headers=auth).json()["items"][0][
            "run_id"
        ]
        == run_id
    )

    with monkeypatch.context() as patch:

        def broken(*args):
            raise RuntimeError("private input")

        patch.setattr(evals, "evaluate", broken)
        failed = client.post(RUNS, headers=auth, json=SUITE).json()
        failure = poll(client, auth, failed["run_id"])
        assert failure[
            "error_code"
        ] == "evaluation_failed" and "private input" not in str(failure)
        assert failure["metrics"] is None and not failure["failures"]
        patch.setattr(client.app.state.eval_worker, "submit", broken)
        assert client.post(RUNS, headers=auth, json=SUITE).status_code == 503
    interrupted = record_run(db, settings, "running")
    with TestClient(create_app(settings)) as restarted:
        result = restarted.get(f"{RUNS}/{interrupted}", headers=auth).json()
        assert result["status"] == "failed" and result["error_code"] == "interrupted"
        page = restarted.get(RUNS + "?limit=1", headers=auth).json()
        assert page["next_cursor"] == interrupted
        assert (
            restarted.get(RUNS + "?cursor=" + interrupted, headers=auth).json()[
                "items"
            ][0]["run_id"]
            != interrupted
        )


def test_empty_or_missing_data(client, sign_in, db, settings):
    auth = sign_in("operator")
    for params in (
        {},
        {"from": "2026-12-16"},
        {"from": "2026-12-17", "to": "2026-12-17"},
        {**WINDOW, "to": "2026-12-15"},
        {**WINDOW, "from": "2026-02-30"},
        {**WINDOW, "bogus": 1},
    ):
        assert client.get(METRICS, headers=auth, params=params).status_code == 422
    empty = client.get(METRICS, headers=auth, params=WINDOW).json()
    assert empty["usage"] == [] and empty["cost_per_conversation_microusd"] is None
    assert all(item["rate"] is None for item in evals.summarize([]).values())
    cid, _ = visitor(client)
    with usage.scope(db, settings, conversation_id=cid):
        with usage.call("embed", usage.EMBEDDER, "none") as counts:
            counts.inputs, counts.outputs = 6, 0
        with usage.call("select", "missing-price", "low") as counts:
            counts.inputs, counts.outputs = 10, 2
        with usage.call("select", usage.SELECTOR, "low"):
            pass
    report = client.get(METRICS, headers=auth, params=WINDOW).json()
    assert report["incomplete_calls"] == 2 and report["chat_cost_microusd"] is None
    assert {row["model"]: row["cost_microusd"] for row in report["usage"]} == {
        usage.EMBEDDER: 0,
        usage.SELECTOR: None,
        "missing-price": None,
    }
    assert usage.cost(1, 1, 0.3, 0.3) == 1
    with pytest.raises(sqlite3.IntegrityError), db:
        db.execute("UPDATE usage_events SET conversation_id=NULL")


def test_cost_math_and_filters(client, db, settings, sign_in, admin):
    auth = sign_in("operator")
    for number in range(2):
        cid, headers = visitor(client)
        data = {
            "conversation_id": cid,
            "request_id": str(number),
            "message": "Talk to a person",
        }
        client.post("/api/v1/chat", json=data, headers=headers).raise_for_status()
    version = client.post(
        "/api/v1/sources/faqs",
        headers=admin,
        json={"title": "Hours", "question": "Open?", "answer": "Yes."},
    ).json()["version_id"]
    run_id = record_run(db, settings)
    start = replace(settings, now=lambda: datetime(2026, 12, 16, tzinfo=UTC))
    end = replace(settings, now=lambda: datetime(2026, 12, 17, tzinfo=UTC))
    for cfg, owner, model in [
        (start, {"conversation_id": cid}, "example"),
        (settings, {"version_id": version}, "index"),
        (settings, {"run_id": run_id}, "eval"),
        (end, {"conversation_id": cid}, "excluded"),
    ]:
        with (
            usage.scope(db, cfg, **owner),
            usage.call("measure", model, "low", rates=(1, 2)) as counts,
        ):
            counts.inputs, counts.outputs = 100, 50
    totals = client.get(METRICS, headers=auth, params=WINDOW).json()
    assert totals["conversations"] == 2 and totals["handoffs_by_reason"] == {
        "requested": 2
    }
    assert (
        totals["chat_cost_microusd"]
        == totals["index_cost_microusd"]
        == totals["eval_cost_microusd"]
        == 200
    )
    assert totals["cost_per_conversation_microusd"] == 100
    assert len(totals["usage"]) == 3
    filtered = client.get(
        METRICS, headers=auth, params={**WINDOW, "model": "example"}
    ).json()
    assert filtered["usage"] == [
        {
            "date": "2026-12-16",
            "model": "example",
            "calls": 1,
            "input_tokens": 100,
            "output_tokens": 50,
            "cost_microusd": 200,
        }
    ]
    assert filtered["eval_cost_microusd"] == filtered["index_cost_microusd"] == 0
    assert (
        filtered["cost_per_conversation_microusd"] == 100
        and filtered["conversations"] == 2
    )
    with (
        usage.scope(db, settings, conversation_id=cid),
        usage.call("measure", "example", "low", rates=(1, 2)),
    ):
        pass
    partial = client.get(METRICS, headers=auth, params=WINDOW).json()
    assert partial["cost_per_conversation_microusd"] is None
    assert partial["eval_cost_microusd"] == 200 and partial["incomplete_calls"] == 1


def test_no_private_data_or_paid_fallback(
    client, db, settings, sign_in, monkeypatch, caplog
):
    auth = sign_in("operator")
    cid, headers = visitor(client)
    client.app.state.settings = replace(settings, chat_model_port=8081)
    calls = []
    private = "secret@example.org"
    reasoning = "sensitive-model-trace"

    class Offline:
        def __init__(self, host, port, timeout):
            calls.append((host, port))

        def request(self, method, path, body, headers):
            assert private not in body
            raise OSError(reasoning)

        def close(self):
            pass

    monkeypatch.setattr(models, "HTTPConnection", Offline)

    def forbid_network(*args, **kwargs):
        pytest.fail("Unexpected outbound connection")

    monkeypatch.setattr(socket, "create_connection", forbid_network)
    turn = {
        "conversation_id": cid,
        "request_id": "only",
        "message": "Please email me at " + private,
    }
    response = client.post("/api/v1/chat", headers=headers, json=turn)
    assert response.json()["outcome"] == "handoff" and calls == [("127.0.0.1", 8081)]
    assert (
        client.post("/api/v1/chat", headers=headers, json=turn).json()
        == response.json()
    )
    assert len(calls) == 1
    row = db.execute("SELECT * FROM usage_events").fetchone()
    assert row["status"] == "failed" and row["cost_microusd"] is None
    reports = [
        client.get(METRICS, headers=auth, params=WINDOW).text,
        client.get(RUNS, headers=auth).text,
    ]
    for text in [*reports, response.text, str(dict(row)), caplog.text]:
        assert private not in text and reasoning not in text
