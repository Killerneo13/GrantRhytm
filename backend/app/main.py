"""FastAPI application: routers under /api/v1, one error format, Swagger at /docs.

In production the same process also serves the built frontend (frontend/dist),
so the site and the API live on one origin.
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.errors import NotFound, register_exception_handlers
from app.routers import admin, auth, health, lessons, mock_tests, practice, public, questions, stats, taxonomy, tools, vocab

API_PREFIX = "/api/v1"
TAGS = [
    {"name": "auth", "description": "Registration, login, JWT access token + httpOnly refresh cookie"},
    {"name": "taxonomy", "description": "Sections, domains and the 29 Digital SAT skills"},
    {"name": "questions", "description": "Question Bank, answer checking, bookmarks, notes"},
    {"name": "practice", "description": "Practice sessions, timed mode, results, mistakes journal"},
    {"name": "mock tests", "description": "Adaptive practice tests: modules, server timer, break, report"},
    {"name": "tools", "description": "Score calculator"},
    {"name": "vocab", "description": "Word lists, fuzzy search, SM-2 flashcard reviews, quizzes"},
    {"name": "stats", "description": "Dashboard, accuracy, activity, study plan, leaderboard"},
    {"name": "lessons", "description": "Skill lessons: rule, practice questions, traps"},
    {"name": "admin", "description": "Admin only: questions CRUD with audit, CSV import, users, leaderboard refresh"},
    {"name": "public", "description": "Landing page data, no login required"},
    {"name": "health", "description": "Service status"},
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        description=f"{settings.app_tagline}\n\nREST API of the Qadam SAT platform. "
                    "Errors always look like `{\"error\": {\"code\", \"message\", \"details\"}}`; "
                    "lists use `{items, total, page, page_size}`.",
        version="1.0.0",
        openapi_tags=TAGS,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,   # только свои origin, не "*"
        allow_credentials=True,                    # нужно для refresh-cookie
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_exception_handlers(app)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")        # не угадывать тип файла
        response.headers.setdefault("X-Frame-Options", "DENY")                  # нельзя встроить сайт в чужой iframe
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    api = APIRouter(prefix=API_PREFIX)
    for module in (auth, taxonomy, questions, practice, mock_tests, vocab, lessons, stats, tools, admin, public, health):
        api.include_router(module.router)
    app.include_router(api)
    app.include_router(health.router)  # GET /health тоже доступен без префикса

    mount_frontend(app, settings.frontend_dist)
    return app


def mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the React build with SPA fallback: unknown paths return index.html."""
    index = dist / "index.html"
    if not index.is_file():
        return
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        if full_path.startswith(API_PREFIX.lstrip("/")):
            raise NotFound(f"API route /{full_path} not found")
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


app = create_app()
