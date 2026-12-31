"""Response models and date-bound parsing shared by the GET routes."""
import re
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from pydantic import BaseModel

from db import format_ts

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INSTANT = re.compile(
    r"(?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})T(?P<time>[0-9]{2}:[0-9]{2}(?::[0-9]{2})?)"
    r"(?:\.(?P<fraction>[0-9]+))?(?P<zone>Z|[+-][0-9]{2}:?[0-9]{2})"
)


class DateRange(BaseModel):
    start: Optional[str]
    end: Optional[str]


class TokenTotals(BaseModel):
    input: int
    output: int
    cache_read: int
    cache_write: int


class SummaryRow(BaseModel):
    category: str
    name: str
    input: int
    output: int
    cache_read: int
    cache_write: int


class SummaryResponse(BaseModel):
    date_range: DateRange
    total: TokenTotals
    rows: list[SummaryRow]
    cost_usd: Optional[float] = None


def _parse_bound(label: str, value: Optional[str], is_end: bool) -> Optional[str]:
    """
    Canonical text of one bound, or None for no limit.

    A date means that whole UTC day. An end instant is exclusive.
    """
    if not value:
        return None
    try:
        if _DATE.fullmatch(value):
            day = date.fromisoformat(value)
            if is_end:
                if day == date.max:
                    return None
                day += timedelta(days=1)
            return f"{day.isoformat()}T00:00:00.000Z"

        match = _INSTANT.fullmatch(value)
        if match:
            time = match["time"] if len(match["time"]) == 8 else match["time"] + ":00"
            fraction = (match["fraction"] or "")[:6].ljust(6, "0")
            zone = "+00:00" if match["zone"] == "Z" else match["zone"]
            if ":" not in zone:
                zone = f"{zone[:3]}:{zone[3:]}"
            return format_ts(datetime.fromisoformat(f"{match['date']}T{time}.{fraction}{zone}"))
    except (ValueError, OverflowError):
        pass
    raise HTTPException(
        status_code=422,
        detail=f"{label} must be YYYY-MM-DD or an ISO instant with Z or an offset",
    )


def parse_bounds(start: Optional[str], end: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    return _parse_bound("start", start, False), _parse_bound("end", end, True)


def build_response(
    rows_raw: list[dict],
    start: Optional[str],
    end: Optional[str],
    cost_usd: Optional[float] = None,
) -> SummaryResponse:
    """start and end are the values as received; an empty string means absent."""
    rows = [SummaryRow(**row) for row in rows_raw]
    total = TokenTotals(
        input=sum(r.input for r in rows),
        output=sum(r.output for r in rows),
        cache_read=sum(r.cache_read for r in rows),
        cache_write=sum(r.cache_write for r in rows),
    )
    return SummaryResponse(
        date_range=DateRange(start=start or None, end=end or None),
        total=total,
        rows=rows,
        cost_usd=cost_usd,
    )
