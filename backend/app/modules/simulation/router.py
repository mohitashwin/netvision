"""Simulation scenario HTTP layer (Phase 5).

Reads require `inventory:read` (mandated scope); start/stop require
`scenarios:run` (network-operator/admin only — VIEWER gets 403).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.modules.auth.dependencies import CurrentUser, require_permission
from app.modules.simulation import service
from app.modules.simulation.schemas import ScenarioList, ScenarioOut

can_read = require_permission("inventory:read")
can_run = require_permission("scenarios:run")

simulation_router = APIRouter(prefix="/api/v1/simulation/scenarios", tags=["simulation"])


@simulation_router.get("", response_model=ScenarioList)
async def list_scenarios(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    mode: Literal["normal", "degraded", "link_failure", "recovery"] | None = Query(None),
    is_active: bool | None = Query(None),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> ScenarioList:
    return await service.list_scenarios(
        session, page=page, page_size=page_size, mode=mode, is_active=is_active
    )


@simulation_router.post("/{scenario_id}/start", response_model=ScenarioOut)
async def start_scenario(
    scenario_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_run),
    session: AsyncSession = Depends(get_session),
) -> ScenarioOut:
    return await service.start_scenario(session, request, scenario_id, actor)


@simulation_router.post("/{scenario_id}/stop", response_model=ScenarioOut)
async def stop_scenario(
    scenario_id: int,
    request: Request,
    actor: CurrentUser = Depends(can_run),
    session: AsyncSession = Depends(get_session),
) -> ScenarioOut:
    return await service.stop_scenario(session, request, scenario_id, actor)
