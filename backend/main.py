"""FastAPI application entrypoint for FindBack."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes_agents import router as agents_router
from backend.api.routes_cases import router as cases_router
from backend.api.routes_chatbot import router as chatbot_router
from backend.api.routes_dashboard import router as dashboard_router
from backend.api.routes_notifications import router as notifications_router
from backend.api.routes_reports import router as reports_router
from backend.config import BASE_DIR, settings
from backend.db.seed import seed_sample_data
from backend.db.session import SessionLocal, init_db


_db_initialized = False


def _ensure_db_ready() -> None:
    global _db_initialized
    if _db_initialized:
        return
    init_db()
    with SessionLocal() as db:
        seed_sample_data(db)
    _db_initialized = True


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_db_ready()
    yield


app = FastAPI(
    title="FindBack — AI Lost & Found Platform",
    version="1.0.0",
    description="LangGraph multi-agent Lost & Found matching, privacy-preserving verification, and QR/OTP handover.",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_static_cache_headers(request, call_next):
    _ensure_db_ready()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self)"
    if request.url.path.startswith("/static/vendor/"):
        response.headers["Cache-Control"] = "public, max-age=86400, immutable"
    elif request.url.path.startswith(("/static/", "/src/")):
        response.headers["Cache-Control"] = "public, max-age=300"
    return response

app.include_router(reports_router)
app.include_router(cases_router)
app.include_router(notifications_router)
app.include_router(dashboard_router)
app.include_router(agents_router)
app.include_router(chatbot_router)

# Serve redacted uploads ONLY (never raw unredacted files)
app.mount("/uploads", StaticFiles(directory=str(settings.storage_dir)), name="uploads")

FRONTEND_DIR = BASE_DIR / "frontend"
if (FRONTEND_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")
if (FRONTEND_DIR / "src").exists():
    app.mount("/src", StaticFiles(directory=str(FRONTEND_DIR / "src")), name="src")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "findback"}


@app.get("/")
def serve_frontend():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "FindBack API running. Frontend index.html not found."}
