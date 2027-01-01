"""POST /api/refresh — re-scan .jsonl files and update SQLite."""
import threading

from fastapi import APIRouter
from pydantic import BaseModel

from scanner import TranscriptScanner

router = APIRouter()

_scanner = TranscriptScanner()
_busy = threading.Lock()


class RefreshError(BaseModel):
    file: str
    error: str


class RefreshResponse(BaseModel):
    status: str
    sessions_scanned: int
    errors: list[RefreshError]


@router.post("/api/refresh", response_model=RefreshResponse)
def refresh() -> RefreshResponse:
    if not _busy.acquire(blocking=False):
        return RefreshResponse(status="busy", sessions_scanned=0, errors=[])
    try:
        result = _scanner.scan_all()
    finally:
        _busy.release()
    return RefreshResponse(
        status=result["status"],
        sessions_scanned=result["sessions_scanned"],
        errors=[RefreshError(**error) for error in result["errors"]],
    )
