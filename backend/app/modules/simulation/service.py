"""Scenario service: list, start, stop — with audit and single-active rule.

`simulation.scenario_started` / `simulation.scenario_stopped` audit events
record who flipped the state and when (FR-N9). At most one scenario may be
active (partial unique index `ux_simulation_scenarios_one_active`).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common
from app.modules.simulation.schemas import ScenarioList, ScenarioOut
from app.modules.telemetry.models import SimulationScenario

_SORTABLE = {"id": SimulationScenario.id, "name": SimulationScenario.name}


def _out(row: SimulationScenario) -> ScenarioOut:
    return ScenarioOut(
        id=row.id,
        name=row.name,
        mode=row.mode,
        parameters=dict(row.parameters or {}),
        seed=row.seed,
        is_active=row.is_active,
        started_at=row.started_at,
        ended_at=row.ended_at,
        started_by=row.started_by,
    )


def _now() -> datetime:
    return datetime.now(UTC)


async def get_scenario(session: AsyncSession, scenario_id: int) -> SimulationScenario:
    row = (
        await session.execute(
            select(SimulationScenario).where(SimulationScenario.id == scenario_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "SCENARIO_NOT_FOUND", "Scenario not found.")
    return row


async def list_scenarios(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    mode: str | None = None,
    is_active: bool | None = None,
) -> ScenarioList:
    stmt = select(SimulationScenario)
    if mode is not None:
        stmt = stmt.where(SimulationScenario.mode == mode)
    if is_active is not None:
        stmt = stmt.where(SimulationScenario.is_active.is_(is_active))
    total = int(
        (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    )
    rows = (
        (
            await session.execute(
                stmt.order_by(SimulationScenario.id).limit(page_size).offset((page - 1) * page_size)
            )
        )
        .scalars()
        .all()
    )
    return ScenarioList(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def start_scenario(
    session: AsyncSession,
    request: Request,
    scenario_id: int,
    actor: CurrentUser,
) -> ScenarioOut:
    scenario = await get_scenario(session, scenario_id)
    if scenario.is_active:
        raise APIError(409, "SCENARIO_ALREADY_ACTIVE", "Scenario is already active.")
    other = (
        await session.execute(
            select(SimulationScenario.name).where(SimulationScenario.is_active.is_(True)).limit(1)
        )
    ).scalar_one_or_none()
    if other is not None:
        raise APIError(
            409,
            "ACTIVE_SCENARIO_EXISTS",
            f"Scenario '{other}' is already active; stop it first.",
        )

    scenario.is_active = True
    scenario.started_at = _now()
    scenario.ended_at = None
    scenario.started_by = actor.id
    await common.commit(
        session, code="SCENARIO_START_CONFLICT", message="Scenario start conflicted."
    )
    await common.audit(
        request,
        actor=actor,
        action="simulation.scenario_started",
        resource_type="simulation_scenario",
        resource_id=scenario.id,
        details={"name": scenario.name, "mode": scenario.mode, "seed": scenario.seed},
    )
    return _out(scenario)


async def stop_scenario(
    session: AsyncSession,
    request: Request,
    scenario_id: int,
    actor: CurrentUser,
) -> ScenarioOut:
    scenario = await get_scenario(session, scenario_id)
    if not scenario.is_active:
        raise APIError(409, "SCENARIO_NOT_ACTIVE", "Scenario is not active.")

    scenario.is_active = False
    scenario.ended_at = _now()
    await common.commit(session, code="SCENARIO_STOP_CONFLICT", message="Scenario stop conflicted.")
    await common.audit(
        request,
        actor=actor,
        action="simulation.scenario_stopped",
        resource_type="simulation_scenario",
        resource_id=scenario.id,
        details={"name": scenario.name, "mode": scenario.mode},
    )
    return _out(scenario)
