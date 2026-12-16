"""Memo API — Você vive. Eu lembro."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.account.router import router as account_router
from app.agent.router import router as agent_router
from app.ai_gateway.router import router as ai_router
from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.core.db import Base, SessionLocal, engine
from app.models_registry import import_all
from app.recordings.router import router as recordings_router
from app.tasks.router import router as tasks_router
from app.users.router import router as users_router

logging.basicConfig(level=logging.INFO)
STATIC = Path(__file__).parent / "web" / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    import_all()
    s = get_settings()
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    if not s.is_sqlite:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    if s.is_sqlite or s.auto_create_schema:  # até a baseline do Alembic existir (ver BACKLOG.md)
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Memo API", version="0.1.0", description="Você vive. Eu lembro.", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Permissions-Policy", "microphone=(self), camera=()")
    if not request.url.path.startswith("/api/docs"):
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
    return resp


for r in (auth_router, users_router, ai_router, recordings_router, tasks_router, agent_router, account_router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/health", tags=["infra"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "memo-api"}


# Cliente web leve (sem build) servido pela API. O app Next.js definitivo fica em apps/web.
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
