"""FastAPI application factory: REST API + MCP Streamable HTTP at `/mcp`."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.routing import Route

from app import __version__
from app.api import router as api_router
from app.api.admin import router as admin_router
from app.config import Settings, get_settings
from app.mcp_server import build_mcp_server, build_streamable_http
from app.models import HealthResponse
from app.security import BearerAuthMiddleware
from app.skill_registry import (
    RegistryConfigError,
    SkillDisabledError,
    SkillExistsError,
    SkillFileError,
    SkillNotFoundError,
    SkillRegistry,
    SkillValidationError,
)
from app.tools import build_tool_registry

logger = logging.getLogger("app")

MCP_PATH = "/mcp"
STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    skills = SkillRegistry(settings.skills_dir, settings.registry_file, settings.max_skill_file_bytes)
    tools = build_tool_registry(settings, skills)
    mcp_server = build_mcp_server(tools)
    mcp_asgi, session_manager = build_streamable_http(mcp_server, settings)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.auth_disabled:
            logger.warning("Authentication is DISABLED (localhost-only development mode)")
        if not skills.check():
            logger.warning("Skill registry at %s failed to load; check registry.yaml", skills.root)
        async with session_manager.run():
            logger.info("MCP Streamable HTTP endpoint ready at %s", MCP_PATH)
            yield

    app = FastAPI(
        title="Engineering Skills MCP",
        version=__version__,
        description="Reusable engineering skills and tools for AI coding agents, over REST and MCP.",
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.skill_registry = skills
    app.state.tool_registry = tools

    app.include_router(api_router)
    if settings.admin_enabled:
        app.include_router(admin_router)

        @app.get("/ui", include_in_schema=False)
        def admin_ui() -> FileResponse:
            return FileResponse(STATIC_DIR / "ui.html")

    # Exact route (no Mount) so `/mcp` is served directly without a `/mcp/` redirect.
    app.router.routes.append(Route(MCP_PATH, endpoint=mcp_asgi, methods=["GET", "POST", "DELETE"]))
    app.add_middleware(
        BearerAuthMiddleware,
        token=settings.auth_token,
        enabled=not settings.auth_disabled,
        public_docs=settings.docs_enabled,
        extra_public_paths=frozenset({"/ui"}) if settings.admin_enabled else None,
    )

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def health() -> HealthResponse:
        ok = skills.check()
        return HealthResponse(
            status="ok" if ok else "degraded", version=__version__, registry="ok" if ok else "error"
        )

    def _error(status: int):
        async def handler(_: Request, exc: Exception) -> JSONResponse:
            return JSONResponse(status_code=status, content={"detail": str(exc)})

        return handler

    app.add_exception_handler(SkillNotFoundError, _error(404))
    app.add_exception_handler(SkillDisabledError, _error(403))
    app.add_exception_handler(SkillFileError, _error(500))
    app.add_exception_handler(RegistryConfigError, _error(500))
    app.add_exception_handler(SkillExistsError, _error(409))
    app.add_exception_handler(SkillValidationError, _error(422))
    return app


def run() -> None:
    """Console entry point: `engineering-skills-mcp` / `python -m app`."""
    import uvicorn

    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )


if __name__ == "__main__":
    run()
