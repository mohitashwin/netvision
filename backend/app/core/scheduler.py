"""Opt-in background alert-evaluation ticker (Phase 8).

Disabled by default (`scheduler_enabled=false`); enable with
`NV_SCHEDULER_ENABLED=true` (alias: `SIMULATION_SCHEDULER_ENABLED`).

Each cycle runs the SAME evaluation as the telemetry generate hook
(`alerts.engine.evaluate`) against whatever rows are currently in the
database — e.g. samples written by an external batch — and commits its
own transaction. It never generates telemetry itself. Tests never run it:
ASGI transports skip lifespan and the default is off.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.metrics import SCHEDULER_RUNS
from app.db.session import get_sessionmaker
from app.modules.alerts import engine as alerts_engine

logger = get_logger("netvision.scheduler")


async def scheduler_loop() -> None:
    interval = get_settings().scheduler_interval_seconds
    logger.info("scheduler_started", interval_seconds=interval, mode="alert_evaluation")
    while True:
        await asyncio.sleep(interval)
        try:
            async with get_sessionmaker()() as session:
                summary = await alerts_engine.evaluate(session)
                await session.commit()
            SCHEDULER_RUNS.inc()
            logger.info("scheduler_evaluation", **asdict(summary))
        except asyncio.CancelledError:
            raise
        except Exception:
            # Keep the loop alive: one failed cycle must not kill the task.
            logger.exception("scheduler_evaluation_failed")
