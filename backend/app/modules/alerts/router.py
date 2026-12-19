"""Alert HTTP layer (Phase 7).

GET /rules  -> `analytics:read` (brief); GET /events -> `alerts:read`.
POST /rules, PATCH /rules/{id}, acknowledge, resolve -> `alerts:write`
(VIEWER gets 403 INSUFFICIENT_ROLE).  All reads are available to every
authenticated role; mutations are operator/admin only.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.modules.alerts import service
from app.modules.alerts.schemas import (
    EVENT_STATUSES,
    SEVERITIES,
    EventList,
    RuleCreate,
    RuleList,
    RuleOut,
    RuleUpdate,
    TransitionOut,
)
from app.modules.auth.dependencies import CurrentUser, require_permission

can_read_rules = require_permission("analytics:read")
can_read_events = require_permission("alerts:read")
can_write = require_permission("alerts:write")

alerts_router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


@alerts_router.get("/rules", response_model=RuleList)
async def list_rules(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    enabled: bool | None = Query(None),
    metric: str | None = Query(None, max_length=32),
    _: CurrentUser = Depends(can_read_rules),
    session: AsyncSession = Depends(get_session),
) -> RuleList:
    return await service.list_rules(
        session, page=page, page_size=page_size, enabled=enabled, metric=metric
    )


@alerts_router.post("/rules", response_model=RuleOut, status_code=201)
async def create_rule(
    body: RuleCreate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> RuleOut:
    return await service.create_rule(session, request, body, actor)


@alerts_router.patch("/rules/{rule_id}", response_model=RuleOut)
async def update_rule(
    rule_id: int,
    body: RuleUpdate,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> RuleOut:
    return await service.update_rule(session, request, rule_id, body, actor)


@alerts_router.get("/events", response_model=EventList)
async def list_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status: str | None = Query(None, description=f"One of {list(EVENT_STATUSES)}."),
    severity: str | None = Query(None, description=f"One of {list(SEVERITIES)}."),
    device_id: int | None = Query(None),
    rule_id: int | None = Query(None),
    _: CurrentUser = Depends(can_read_events),
    session: AsyncSession = Depends(get_session),
) -> EventList:
    return await service.list_events(
        session,
        page=page,
        page_size=page_size,
        status=status,
        severity=severity,
        device_id=device_id,
        rule_id=rule_id,
    )


@alerts_router.post("/events/{event_id}/acknowledge", response_model=TransitionOut)
async def acknowledge_event(
    event_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> TransitionOut:
    """OPEN -> ACKNOWLEDGED; any other state is 409 ALERT_NOT_OPEN."""
    return await service.acknowledge_event(session, request, event_id, actor)


@alerts_router.post("/events/{event_id}/resolve", response_model=TransitionOut)
async def resolve_event(
    event_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_write),
    session: AsyncSession = Depends(get_session),
) -> TransitionOut:
    """Any non-RESOLVED state -> RESOLVED; already-resolved is 409."""
    return await service.resolve_event(session, request, event_id, actor)
