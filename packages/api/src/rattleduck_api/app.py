"""The FastAPI application that a project adds its own routes to."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from rattleduck_api import auth, users
from rattleduck_core import db
from rattleduck_core.config import Settings, load_settings

log = logging.getLogger("rattleduck.api")

# Losing the database is temporary. Clients should repeat the request, and an idempotency key
# makes that safe for writes.
DATABASE_AWAY = (
    asyncpg.PostgresConnectionError,
    asyncpg.InterfaceError,
    # asyncpg's answer if the server goes away just as a statement starts.
    asyncpg.InternalClientError,
    asyncpg.CannotConnectNowError,
    asyncpg.AdminShutdownError,
    asyncpg.CrashShutdownError,
    asyncpg.TooManyConnectionsError,
    OSError,
    TimeoutError,
)


def create_app(
    title: str,
    routers: Sequence[APIRouter],
    *,
    settings: Settings | None = None,
    web: Path | None = None,
) -> FastAPI:
    """Build the app: login, user administration, health checks, docs and the project's routes.

    `web` is the directory with the built web app. Everything outside `/api` is served from it.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings or load_settings()
        app.state.pool = await db.create_pool(app.state.settings)
        try:
            yield
        finally:
            await app.state.pool.close()

    app = FastAPI(
        title=title,
        lifespan=lifespan,
        openapi_url="/api/openapi.json",
        docs_url=None,
        redoc_url=None,
        # The function name, so that generated clients get readable names.
        generate_unique_id_function=lambda route: route.name,
    )
    app.middleware("http")(refuse_cross_site_writes)
    app.middleware("http")(_security_headers)
    for error in DATABASE_AWAY:
        app.add_exception_handler(error, _database_away)

    for router in (auth.router, users.router, _health, *routers):
        app.include_router(router, prefix="/api")

    @app.get("/api/docs", include_in_schema=False)
    async def docs() -> HTMLResponse:
        # The files come with the web app. FastAPI's default loads them from a public CDN.
        return get_swagger_ui_html(
            openapi_url="/api/openapi.json",
            title=title,
            swagger_js_url="/swagger/swagger-ui-bundle.js",
            swagger_css_url="/swagger/swagger-ui.css",
            swagger_favicon_url="/favicon.svg",
        )

    @app.api_route("/api/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def unknown_api_path(path: str) -> JSONResponse:
        return JSONResponse({"detail": "Not found"}, status_code=404)

    if web is not None:
        _serve_web(app, web.resolve())
    return app


def _serve_web(app: FastAPI, web: Path) -> None:
    @app.get("/{path:path}", include_in_schema=False)
    async def web_app(path: str) -> FileResponse:
        file = (web / path).resolve()
        if path and file.is_relative_to(web) and file.is_file():
            # Vite puts a content hash in the names under assets/, so those never change.
            fixed = path.startswith("assets/")
            cache = "public, max-age=31536000, immutable" if fixed else "no-cache"
            return FileResponse(file, headers={"Cache-Control": cache})
        return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})


async def refuse_cross_site_writes(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Stop other websites from writing with a logged-in user's cookie.

    Browsers send `Origin` with every cross-site write. Programs that are not browsers don't
    send it, and they don't carry a cookie by accident either.
    """
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin is not None
        and urlsplit(origin).netloc != request.headers.get("host")
    ):
        return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
    return await call_next(request)


async def _security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    # No other site may show the app in a frame and trick people into clicking in it.
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


async def _database_away(request: Request, error: Exception) -> JSONResponse:
    log.warning("database unavailable during %s: %r", request.method, error)
    return JSONResponse(
        {"detail": "The database is unavailable. Repeat the request."},
        status_code=503,
        headers={"Retry-After": "1"},
    )


_health = APIRouter(prefix="/health", tags=["health"])


@_health.get("/live")
async def live() -> dict[str, str]:
    """The process answers."""
    return {"status": "ok"}


@_health.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    """The database answers too, so the service can take traffic."""
    async with request.app.state.pool.acquire(timeout=5) as conn:
        await conn.fetchval("select 1")
    return {"status": "ok"}
