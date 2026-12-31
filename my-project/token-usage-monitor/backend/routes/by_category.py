"""
GET /api/by-agent, /api/by-skill, /api/by-command, /api/by-mcp, /api/by-model
Each returns the same shape as /api/summary with cost_usd null.
/api/by-command?include_agents=true adds the agents each command started.
"""
from typing import Optional

from fastapi import APIRouter

from db import (
    query_by_category,
    query_by_mcp,
    query_by_model,
    query_commands_with_agents,
)
from routes.models import SummaryResponse, build_response, parse_bounds

router = APIRouter()


@router.get("/api/by-agent", response_model=SummaryResponse)
def by_agent(start: Optional[str] = None, end: Optional[str] = None) -> SummaryResponse:
    low, high = parse_bounds(start, end)
    return build_response(query_by_category("agent", low, high), start, end)


@router.get("/api/by-skill", response_model=SummaryResponse)
def by_skill(start: Optional[str] = None, end: Optional[str] = None) -> SummaryResponse:
    low, high = parse_bounds(start, end)
    return build_response(query_by_category("skill", low, high), start, end)


@router.get("/api/by-command", response_model=SummaryResponse)
def by_command(
    start: Optional[str] = None,
    end: Optional[str] = None,
    include_agents: bool = False,
) -> SummaryResponse:
    low, high = parse_bounds(start, end)
    if include_agents:
        rows = query_commands_with_agents(low, high)
    else:
        rows = query_by_category("command", low, high)
    return build_response(rows, start, end)


@router.get("/api/by-mcp", response_model=SummaryResponse)
def by_mcp(start: Optional[str] = None, end: Optional[str] = None) -> SummaryResponse:
    low, high = parse_bounds(start, end)
    return build_response(query_by_mcp(low, high), start, end)


@router.get("/api/by-model", response_model=SummaryResponse)
def by_model(start: Optional[str] = None, end: Optional[str] = None) -> SummaryResponse:
    low, high = parse_bounds(start, end)
    return build_response(query_by_model(low, high), start, end)
