"""Analytics HTTP layer (Phase 7) — read-only, `analytics:read`.

`GET /api/v1/analytics/overview` requires an explicit `from`/`to` window
(inclusive, ISO-8601) so no query ever runs over an implicit range.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.session import get_session
from app.modules.analytics import queries
from app.modules.analytics.schemas import OverviewOut
from app.modules.auth.dependencies import CurrentUser, require_permission

can_read = require_permission("analytics:read")

analytics_router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@analytics_router.get("/overview", response_model=OverviewOut)
async def analytics_overview(
    from_: datetime = Query(..., alias="from", description="Window start (inclusive)."),
    to: datetime = Query(..., description="Window end (inclusive); must be >= from."),
    _: CurrentUser = Depends(can_read),
    session: AsyncSession = Depends(get_session),
) -> OverviewOut:
    if to < from_:
        raise APIError(422, "VALIDATION_ERROR", "to must be >= from")
    return await queries.overview(session, from_=from_, to=to)
