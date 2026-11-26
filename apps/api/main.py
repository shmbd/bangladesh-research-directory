"""
Bangladesh Research Directory (BRD) — FastAPI Application Entrypoint.
Mounts versioned REST endpoints under `/api/v1` with OpenAPI docs at `/api/docs`.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.config import get_settings
from apps.api.db import close_pool, db_session, get_pool
from apps.api.routers import admin, auth, public
from apps.api.security import bootstrap_default_admin


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    get_pool()
    bootstrap_default_admin()
    yield
    close_pool()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Bangladesh Research Directory (BRD) API",
        description=(
            "National Research Intelligence Platform REST API for discovering verified "
            "Bangladeshi scientists, researchers, academicians, institutions, disciplines, "
            "and scholarly publications."
        ),
        version="1.0.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health", tags=["System Health"])
    def health_check() -> dict[str, object]:
        with db_session("public_visitor") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok;")
                db_ok = cur.fetchone()["ok"] == 1
        return {
            "status": "healthy" if db_ok else "degraded",
            "service": "bangladesh-research-directory-api",
            "version": "1.0.0",
            "database_connected": db_ok,
        }

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(public.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    return app


app = create_app()
