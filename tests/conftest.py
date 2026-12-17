import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.auth import create_staff
from app.config import BACKEND, Settings
from app.db import connect, migrate
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(
        db_path=tmp_path / "test.db",
        now=lambda: datetime(2026, 12, 16, 10, tzinfo=UTC),
        chat_model_port=None,
    )


@pytest.fixture
def db(settings):
    migrate(settings.db_path)
    with closing(connect(settings.db_path)) as connection:
        yield connection


@pytest.fixture
def password(db):
    secret = secrets.token_urlsafe(24)
    for role in ("admin", "operator"):
        create_staff(db, role, secret, role)
    return secret


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as api:
        yield api


@pytest.fixture
def sign_in(client, password, settings):
    def authenticate(username="admin"):
        response = client.post(
            "/api/v1/sessions", json={"username": username, "password": password}
        )
        assert response.status_code == 201, response.text
        session = response.json()
        assert session["role"] == username
        assert datetime.fromisoformat(
            session["expires_at"]
        ) == settings.now() + timedelta(hours=8)
        return {"Authorization": f"Bearer {session['token']}"}

    return authenticate


@pytest.fixture
def admin(sign_in):
    return sign_in()


@pytest.fixture
def live_site(settings, password):
    if not (settings.web_root / "admin/sources/index.html").is_file():
        pytest.fail("Build the staff site first with npm --prefix frontend run build.")
    config = uvicorn.Config(create_app(settings), log_level="error", access_log=False)
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    pytest.fail("Test server failed to start.")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)


@pytest.fixture
def page(live_site):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=os.getenv("CITEHANDOFF_BROWSER_CHANNEL")
        )
        try:
            tab = browser.new_page(
                base_url=live_site, viewport={"width": 1440, "height": 900}
            )
            tab.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(live_site + "/")
                    else route.abort()
                ),
            )
            yield tab
        finally:
            browser.close()


@pytest.fixture
def offline_search(monkeypatch):
    """Use a deterministic encoder in workflow tests. The release gate uses real weights."""
    import numpy as np
    from app.retrieval import vectors
    from app.services import usage

    def encode(texts):
        usage.embedding_window(sum(len(t.split()) for t in texts))
        return np.ones((len(texts), vectors.DIMENSIONS))

    monkeypatch.setattr(vectors, "encode", encode)


@pytest.fixture(scope="session")
def qwen_port():
    from app.services import usage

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
