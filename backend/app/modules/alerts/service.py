"""Alert rule CRUD + event lifecycle (Phase 7).

Rules: reads need `analytics:read` (brief), writes need `alerts:write`
(operator/admin — VIEWER gets 403 INSUFFICIENT_ROLE).  Events: reads need
`alerts:read`; acknowledge/resolve need `alerts:write` and follow the
brief's transition rules — everything except resolve-on-RESOLVED is a
409 (ack an already-acked/recovered/resolved event, resolve an already
resolved one).

Audit: `alert.rule_created`, `alert.rule_updated`, `alert.acknowledged`,
`alert.resolved` — details carry display values only (no secrets).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.errors import APIError
from app.modules.alerts.models import AlertEvent, AlertRule
from app.modules.alerts.schemas import (
    COMPARATORS,
    DEVICE_LEVEL_METRICS,
    EVENT_STATUSES,
    INTERFACE_LEVEL_METRICS,
    SCOPE_TYPES,
    SEVERITIES,
    EventList,
    EventOut,
    RuleCreate,
    RuleList,
    RuleOut,
    RuleUpdate,
    TransitionOut,
)
from app.modules.auth.dependencies import CurrentUser
from app.modules.inventory import common
from app.modules.inventory.models import Device, Interface


def _now() -> datetime:
    return datetime.now(UTC)


def _rule_out(row: AlertRule) -> RuleOut:
    return RuleOut(
        id=row.id,
        name=row.name,
        metric=row.metric,
        scope_type=row.scope_type,
        scope_ref=row.scope_ref,
        comparator=row.comparator,
        warning_threshold=row.warning_threshold,
        critical_threshold=row.critical_threshold,
        evaluation_window_seconds=row.evaluation_window_seconds,
        persistence_samples=row.persistence_samples,
        recovery_window_seconds=row.recovery_window_seconds,
        enabled=row.enabled,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _event_out(row: AlertEvent, rule_name: str | None = None) -> EventOut:
    return EventOut(
        id=row.id,
        rule_id=row.rule_id,
        rule_name=rule_name,
        scope_key=row.scope_key,
        fingerprint=row.fingerprint,
        device_id=row.device_id,
        interface_id=row.interface_id,
        severity=row.severity,
        status=row.status,
        opened_at=row.opened_at,
        last_seen_at=row.last_seen_at,
        acknowledged_at=row.acknowledged_at,
        acknowledged_by=row.acknowledged_by,
        recovered_at=row.recovered_at,
        resolved_at=row.resolved_at,
        resolved_by=row.resolved_by,
        occurrence_count=row.occurrence_count,
        value_at_open=row.value_at_open,
        value_peak=row.value_peak,
        last_value=row.last_value,
        message=row.message,
        comment=row.comment,
    )


# ------------------------------------------------------------------ rules


async def _validate(
    session: AsyncSession,
    *,
    metric: str,
    scope_type: str,
    scope_ref: str | None,
    comparator: str,
    warning_threshold: float,
    critical_threshold: float,
) -> None:
    """Cross-field validation (422 VALIDATION_ERROR) before touching the DB."""

    def reject(message: str) -> None:
        raise APIError(422, "VALIDATION_ERROR", message)

    if comparator not in COMPARATORS:
        reject(f"comparator must be one of {list(COMPARATORS)}.")
    if scope_type not in SCOPE_TYPES:
        reject(f"scope_type must be one of {list(SCOPE_TYPES)}.")
    allowed = INTERFACE_LEVEL_METRICS if scope_type == "INTERFACE" else DEVICE_LEVEL_METRICS
    if metric not in allowed:
        reject(
            f"metric '{metric}' is not evaluable for scope {scope_type}; "
            f"choose one of {list(allowed)}."
        )
    if warning_threshold == critical_threshold:
        reject("warning_threshold and critical_threshold must differ.")
    if comparator == "GT" and warning_threshold >= critical_threshold:
        reject("GT rules need warning_threshold < critical_threshold.")
    if comparator == "LT" and warning_threshold <= critical_threshold:
        reject("LT rules need warning_threshold > critical_threshold.")

    if scope_type == "GLOBAL":
        if scope_ref is not None:
            reject("scope_ref must be null for GLOBAL scope.")
    elif scope_type == "DEVICE":
        try:
            device_id = int(scope_ref or "")
        except ValueError:
            reject("scope_ref must be a device id for DEVICE scope.")
            return
        if (
            await session.execute(select(Device.id).where(Device.id == device_id))
        ).scalar_one_or_none() is None:
            reject(f"scope_ref device {device_id} does not exist.")
    elif scope_type == "INTERFACE":
        try:
            interface_id = int(scope_ref or "")
        except ValueError:
            reject("scope_ref must be an interface id for INTERFACE scope.")
            return
        if (
            await session.execute(select(Interface.id).where(Interface.id == interface_id))
        ).scalar_one_or_none() is None:
            reject(f"scope_ref interface {interface_id} does not exist.")
    elif scope_type == "DEVICE_TYPE":
        if not scope_ref:
            reject("scope_ref must be a device type for DEVICE_TYPE scope.")
        elif (
            await session.execute(select(Device.id).where(Device.type == scope_ref).limit(1))
        ).scalar_one_or_none() is None:
            reject(f"no devices of type '{scope_ref}' exist.")


async def list_rules(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    enabled: bool | None = None,
    metric: str | None = None,
) -> RuleList:
    stmt = select(AlertRule)
    count_stmt = select(func.count()).select_from(AlertRule)
    if enabled is not None:
        stmt = stmt.where(AlertRule.enabled.is_(enabled))
        count_stmt = count_stmt.where(AlertRule.enabled.is_(enabled))
    if metric:
        stmt = stmt.where(AlertRule.metric == metric)
        count_stmt = count_stmt.where(AlertRule.metric == metric)
    total = int((await session.execute(count_stmt)).scalar_one())
    rows = (
        (
            await session.execute(
                stmt.order_by(AlertRule.id).limit(page_size).offset((page - 1) * page_size)
            )
        )
        .scalars()
        .all()
    )
    return RuleList(items=[_rule_out(r) for r in rows], page=page, page_size=page_size, total=total)


async def create_rule(
    session: AsyncSession, request: Request, body: RuleCreate, actor: CurrentUser
) -> RuleOut:
    await _validate(
        session,
        metric=body.metric,
        scope_type=body.scope_type,
        scope_ref=body.scope_ref,
        comparator=body.comparator,
        warning_threshold=body.warning_threshold,
        critical_threshold=body.critical_threshold,
    )
    row = AlertRule(
        name=body.name,
        metric=body.metric,
        scope_type=body.scope_type,
        scope_ref=body.scope_ref,
        comparator=body.comparator,
        warning_threshold=body.warning_threshold,
        critical_threshold=body.critical_threshold,
        evaluation_window_seconds=body.evaluation_window_seconds,
        persistence_samples=body.persistence_samples,
        recovery_window_seconds=body.recovery_window_seconds,
        enabled=body.enabled,
        created_by=actor.id,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "RULE_NAME_CONFLICT", "Rule name already exists.") from exc
    await common.audit(
        request,
        actor=actor,
        action="alert.rule_created",
        resource_type="alert_rule",
        resource_id=row.id,
        details={
            "name": row.name,
            "metric": row.metric,
            "scope_type": row.scope_type,
            "comparator": row.comparator,
            "warning_threshold": row.warning_threshold,
            "critical_threshold": row.critical_threshold,
        },
    )
    return _rule_out(row)


async def update_rule(
    session: AsyncSession,
    request: Request,
    rule_id: int,
    body: RuleUpdate,
    actor: CurrentUser,
) -> RuleOut:
    row = (
        await session.execute(select(AlertRule).where(AlertRule.id == rule_id))
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "RULE_NOT_FOUND", "Alert rule not found.")
    data = body.model_dump(exclude_unset=True)
    merged = {
        "metric": data.get("metric", row.metric),
        "scope_type": data.get("scope_type", row.scope_type),
        "scope_ref": data.get("scope_ref", row.scope_ref),
        "comparator": data.get("comparator", row.comparator),
        "warning_threshold": data.get("warning_threshold", row.warning_threshold),
        "critical_threshold": data.get("critical_threshold", row.critical_threshold),
    }
    # Only re-validate the target when scope_type/scope_ref actually change;
    # threshold/metric/comparator checks always run against merged values.
    await _validate(
        session,
        metric=merged["metric"],
        scope_type=merged["scope_type"],
        scope_ref=merged["scope_ref"],
        comparator=merged["comparator"],
        warning_threshold=float(merged["warning_threshold"]),
        critical_threshold=float(merged["critical_threshold"]),
    )
    before = {
        "name": row.name,
        "metric": row.metric,
        "scope_type": row.scope_type,
        "comparator": row.comparator,
        "warning_threshold": row.warning_threshold,
        "critical_threshold": row.critical_threshold,
        "enabled": row.enabled,
    }
    for key, value in data.items():
        setattr(row, key, value)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "RULE_NAME_CONFLICT", "Rule name already exists.") from exc
    after = {
        "name": row.name,
        "metric": row.metric,
        "scope_type": row.scope_type,
        "comparator": row.comparator,
        "warning_threshold": row.warning_threshold,
        "critical_threshold": row.critical_threshold,
        "enabled": row.enabled,
    }
    diff = common.changes(before, after)
    if diff:
        await common.audit(
            request,
            actor=actor,
            action="alert.rule_updated",
            resource_type="alert_rule",
            resource_id=row.id,
            details={"name": row.name, **diff},
        )
    await session.refresh(row)
    return _rule_out(row)


# ----------------------------------------------------------------- events


async def list_events(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    status: str | None = None,
    severity: str | None = None,
    device_id: int | None = None,
    rule_id: int | None = None,
) -> EventList:
    if status is not None and status not in EVENT_STATUSES:
        raise APIError(422, "VALIDATION_ERROR", f"status must be one of {list(EVENT_STATUSES)}.")
    if severity is not None and severity not in SEVERITIES:
        raise APIError(422, "VALIDATION_ERROR", f"severity must be one of {list(SEVERITIES)}.")
    stmt = select(AlertEvent, AlertRule.name).join(AlertRule, AlertRule.id == AlertEvent.rule_id)
    count_stmt = select(func.count()).select_from(AlertEvent)
    conditions = []
    if status is not None:
        conditions.append(AlertEvent.status == status)
    if severity is not None:
        conditions.append(AlertEvent.severity == severity)
    if device_id is not None:
        conditions.append(AlertEvent.device_id == device_id)
    if rule_id is not None:
        conditions.append(AlertEvent.rule_id == rule_id)
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    total = int((await session.execute(count_stmt)).scalar_one())
    rows = (
        await session.execute(
            stmt.order_by(AlertEvent.opened_at.desc(), AlertEvent.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).all()
    return EventList(
        items=[_event_out(r[0], r[1]) for r in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


async def _get_event(session: AsyncSession, event_id: int) -> AlertEvent:
    row = (
        await session.execute(select(AlertEvent).where(AlertEvent.id == event_id))
    ).scalar_one_or_none()
    if row is None:
        raise APIError(404, "EVENT_NOT_FOUND", "Alert event not found.")
    return row


async def _transition_out(
    session: AsyncSession, event: AlertEvent, transition: str
) -> TransitionOut:
    rule_name = (
        await session.execute(select(AlertRule.name).where(AlertRule.id == event.rule_id))
    ).scalar_one()
    return TransitionOut(event=_event_out(event, rule_name), transition=transition)


async def acknowledge_event(
    session: AsyncSession, request: Request, event_id: int, actor: CurrentUser
) -> TransitionOut:
    """OPEN -> ACKNOWLEDGED.  Any other source state is a 409."""
    event = await _get_event(session, event_id)
    if event.status != "OPEN":
        raise APIError(
            409,
            "ALERT_NOT_OPEN",
            f"Only OPEN alerts can be acknowledged (this one is {event.status}).",
        )
    event.status = "ACKNOWLEDGED"
    event.acknowledged_by = actor.id
    event.acknowledged_at = _now()
    await common.commit(session, code="ALERT_ACK_CONFLICT", message="Alert acknowledge conflicted.")
    await common.audit(
        request,
        actor=actor,
        action="alert.acknowledged",
        resource_type="alert_event",
        resource_id=event.id,
        details={
            "fingerprint": event.fingerprint,
            "severity": event.severity,
            "rule_id": event.rule_id,
        },
    )
    return await _transition_out(session, event, "acknowledge")


async def resolve_event(
    session: AsyncSession, request: Request, event_id: int, actor: CurrentUser
) -> TransitionOut:
    """OPEN | ACKNOWLEDGED | RECOVERED -> RESOLVED (only RESOLVED is a 409)."""
    event = await _get_event(session, event_id)
    if event.status == "RESOLVED":
        raise APIError(409, "ALERT_ALREADY_RESOLVED", "Alert is already resolved.")
    event.status = "RESOLVED"
    event.resolved_by = actor.id
    event.resolved_at = _now()
    await common.commit(session, code="ALERT_RESOLVE_CONFLICT", message="Alert resolve conflicted.")
    await common.audit(
        request,
        actor=actor,
        action="alert.resolved",
        resource_type="alert_event",
        resource_id=event.id,
        details={
            "fingerprint": event.fingerprint,
            "severity": event.severity,
            "rule_id": event.rule_id,
        },
    )
    return await _transition_out(session, event, "resolve")
