"""GET /api/summary?start=&end="""
from typing import Optional

from fastapi import APIRouter

from db import query_cost, query_summary
from routes.models import SummaryResponse, build_response, parse_bounds

router = APIRouter()


@router.get("/api/summary", response_model=SummaryResponse)
def get_summary(start: Optional[str] = None, end: Optional[str] = None) -> SummaryResponse:
    low, high = parse_bounds(start, end)
    return build_response(query_summary(low, high), start, end, cost_usd=query_cost(low, high))
