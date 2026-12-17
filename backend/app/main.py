import logging
import sqlite3
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, closing
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from . import accounts
from .api import account, chat, evals, handoffs, leads, metrics, sessions, sources
from .api.schemas import APIError
from .config import MAX_FILE_BYTES, Settings
from .db import connect, migrate
from .services import evals as evaluations
from .services.leads import access_log_filter

PREFIX = "/api/v1"
LOGIN = f"{PREFIX}/sessions"
SIGNUP = f"{PREFIX}/auth/signup"
ACCOUNT = f"{PREFIX}/account"
DELETE_REQUEST = f"{ACCOUNT}/delete-request"
SIGNUP_ERRORS = {
    "username": "Use 3–64 letters, numbers, dots, underscores or hyphens. Start with a letter or number.",
    "password": "Enter a password of at least 12 characters.",
    "email": "Enter a valid work email address.",
    "region": "Choose a supported pricing region.",
    "plan": "Choose a listed plan.",
}
UPLOAD = f"{PREFIX}/sources/uploads"
FAQ = f"{PREFIX}/sources/faqs"
VISITORS = f"{PREFIX}/conversations"
CHAT = f"{PREFIX}/chat"
QUEUE = f"{PREFIX}/handoffs"
LEADS = f"{PREFIX}/leads"
PREVIEW = f"{LEADS}/preview"
RUNS = f"{PREFIX}/evals/runs"
METRICS = f"{PREFIX}/metrics"
LIMITS = {LOGIN: 12, SIGNUP: 12, DELETE_REQUEST: 10, VISITORS: 20, CHAT: 60, LEADS: 60, PREVIEW: 60}
MESSAGES = {
    400: ("bad_request", "The request could not be read."),
    404: ("not_found", "Resource not found."),
    405: ("method_not_allowed", "Method not allowed."),
    413: ("too_large", "The request exceeds the size limit."),
    415: ("unsupported_media", "Use the expected request format."),
    429: ("rate_limited", "Too many requests. Try again in a minute."),
    500: ("internal_error", "The request could not be completed."),
    503: ("storage_unavailable", "Storage is temporarily unavailable."),
}


def error(status: int, code=None, message=None, field=None) -> JSONResponse:
    default_code, default_message = MESSAGES.get(status, ("request_error", "Request failed."))
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if status == 429:
        headers["Retry-After"] = "60"
    return JSONResponse(
        {
            "error": {
                "code": code or default_code,
                "message": message or default_message,
                "retryable": status in (429, 503),
                "request_id": uuid4().hex,
                "field": field,
            }
        },
        status_code=status,
        headers=headers,
    )


class RequestLimits:
    """Bound incoming bytes even when the sender omits Content-Length."""

    def __init__(self, app: ASGIApp):
        self.app = app
        self.attempts: dict[tuple[str, str], deque[float]] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PATCH"):
            return await self.app(scope, receive, send)
        request = Request(scope)
        path = scope["path"].rstrip("/")
        if path in LIMITS:
            now = monotonic()
            host = request.client.host if request.client else "local"
            if len(self.attempts) > 1024:
                self.attempts = {
                    ip: times for ip, times in self.attempts.items() if times[-1] > now - 60
                }
            recent = self.attempts.setdefault((path, host), deque())
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= LIMITS[path]:
                return await error(429)(scope, receive, send)
            recent.append(now)
        if (
            path
            in (
                LOGIN,
                SIGNUP,
                ACCOUNT,
                DELETE_REQUEST,
                FAQ,
                UPLOAD,
                VISITORS,
                CHAT,
                LEADS,
                PREVIEW,
                RUNS,
            )
            or path.startswith(QUEUE + "/")
            or (
                path.startswith(f"{PREFIX}/sources/versions/")
                and path.endswith(("/publish", "/retire"))
            )
        ):
            media = request.headers.get("content-type", "").partition(";")[0].lower().strip()
            expected = "multipart/form-data" if path == UPLOAD else "application/json"
            if media != expected:
                return await error(415)(scope, receive, send)
        # Allow room for multipart headers in addition to the exact file limit.
        remaining = MAX_FILE_BYTES + 65_536 if path in (FAQ, UPLOAD) else 65_536
        length = request.headers.get("content-length")
        if length and (not length.isdecimal() or len(length) > 20):
            return await error(400)(scope, receive, send)
        if length and int(length) > remaining:
            return await error(413)(scope, receive, send)

        async def bounded_receive():
            nonlocal remaining
            part = await receive()
            remaining -= len(part.get("body", b""))
            if remaining < 0:
                raise HTTPException(413)
            return part

        await self.app(scope, bounded_receive, send)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    logging.getLogger("uvicorn.access").addFilter(access_log_filter)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        migrate(config.db_path)
        for scoped in [config, *accounts.initialize(config)]:
            if scoped.workspace_id:
                migrate(scoped.db_path)
            with closing(connect(scoped.db_path)) as db:
                evaluations.recover(db, scoped)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="evaluation") as worker:
            app.state.eval_worker = worker
            yield

    app = FastAPI(title="CiteHandoff AI", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = config
    app.add_middleware(RequestLimits)

    @app.middleware("http")
    async def response_headers(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.query_params:
            is_list = request.method == "GET" and request.url.path in (
                f"{PREFIX}/pricing",
                f"{PREFIX}/sources",
                QUEUE,
                LEADS,
                RUNS,
                METRICS,
            )
            if not is_list or len(request.query_params.multi_items()) != len(request.query_params):
                return error(422, "invalid_field", "Check the query parameters.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path in ("/widget/", "/widget/index.html"):
            ancestors = " ".join(("'self'", *config.widget_origins))
            response.headers["Content-Security-Policy"] = f"frame-ancestors {ancestors}"
        else:
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        if request.url.path.startswith("/api/"):
            # The static export contains an HTML 404 page. API errors must always be JSON.
            if response.status_code == 404 and response.headers.get("content-type", "").startswith(
                "text/html"
            ):
                return error(404)
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(APIError)
    async def application_error(request: Request, exc: APIError):
        return error(exc.status, exc.code, exc.message, exc.field)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        if first["type"] == "json_invalid":
            return error(400)
        field = first["loc"][-1] if first["loc"] else None
        if field not in {
            "title",
            "question",
            "answer",
            "expires_at",
            "file",
            "source_id",
            "expected_revision",
            "approved",
            "limit",
            "cursor",
            "state",
            "username",
            "display_name",
            "currency",
            "email",
            "region",
            "plan",
            "password",
            "conversation_id",
            "request_id",
            "message",
            "status",
            "expected_status",
            "resolution",
            "contact_method",
            "contact_value",
            "request",
            "preview_token",
            "confirmed",
            "off_hours",
            "suite",
            "model",
            "from",
            "to",
        }:
            field = None
        message = "Check the submitted fields."
        if request.url.path.rstrip("/") == SIGNUP:
            message = SIGNUP_ERRORS.get(field, message)
        elif request.url.path.rstrip("/") in (ACCOUNT, DELETE_REQUEST):
            message = {
                "display_name": "Enter a display name of 1–100 visible characters.",
                "confirmed": "Explicit confirmation is required.",
                "password": "Enter your current password.",
                "region": "Choose a supported pricing region.",
                "currency": "Choose a currency that matches the region.",
                "plan": "Choose a listed plan.",
            }.get(field, message)
        return error(422, "invalid_field", message, field)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error(exc.status_code)

    @app.exception_handler(sqlite3.OperationalError)
    async def database_error(request: Request, exc: sqlite3.OperationalError):
        return error(503)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        return error(500)

    app.include_router(sessions.router, prefix=PREFIX)
    app.include_router(account.router, prefix=PREFIX)
    app.include_router(sources.router, prefix=PREFIX)
    app.include_router(chat.router, prefix=PREFIX)
    app.include_router(handoffs.router, prefix=PREFIX)
    app.include_router(leads.router, prefix=PREFIX)
    app.include_router(evals.router, prefix=PREFIX)
    app.include_router(metrics.router, prefix=PREFIX)
    if config.web_root.is_dir():
        # StaticFiles with html=True resolves each exported directory to its own index.html.
        # Only page routes are normalized. Unknown API paths must retain JSON errors.
        app.mount("/", StaticFiles(directory=config.web_root, html=True), name="web")
    return app


app = create_app()
