"""
Token Usage Monitor — FastAPI entry point.

Run with:
    uvicorn main:app --reload --host 127.0.0.1 --port 8000

start.bat binds to 127.0.0.1 only (never 0.0.0.0).
CORS restricted to Vite dev server origins.
Serves built frontend from backend/dist/ when it exists.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from db import init_db
from routes.by_category import router as by_category_router
from routes.refresh import router as refresh_router
from routes.summary import router as summary_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    logging.getLogger(__name__).info("Database initialised.")
    yield


def mount_frontend(target: FastAPI, dist: Path) -> None:
    """Serve the built SPA. Unknown /api/ paths stay 404."""
    assets = dist / "assets"
    if assets.is_dir():
        target.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

    @target.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        return FileResponse(str(dist / "index.html"))


app = FastAPI(
    title="Token Usage Monitor",
    description="Local dashboard for Claude Code token usage from .jsonl transcripts.",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Added last, so it runs first. A web page that points its own name at 127.0.0.1
# (DNS rebinding) sends that name as Host and gets 400.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

app.include_router(summary_router)
app.include_router(by_category_router)
app.include_router(refresh_router)

_DIST = Path(__file__).parent / "dist"

if (_DIST / "index.html").exists():
    mount_frontend(app, _DIST)
