"""Threshold alerting engine (Phase 7, FR-N6).

Runs inside the SAME transaction as `POST /api/v1/telemetry/generate`
(ingest -> evaluate -> single commit), so samples and alert transitions
commit together or not at all.

Deduplication: `fingerprint = f"{rule_id}:{scope_key}"` where `scope_key`
encodes target_type:target_id (`device:12`, `interface:34`).  A partial
unique index (uq_alert_events_open_fingerprint) guarantees at most ONE
OPEN row per fingerprint; repeated breaching evaluations UPDATE that row
(occurrence_count, last_seen_at, last_value, value_peak) and escalate
severity WARNING -> CRITICAL once the critical threshold persists.  A
clean recovery window (no breaching sample within
recovery_window_seconds) transitions the active event to RECOVERED.

Evaluation semantics (documented here and in the API docstrings):
  * breaching sample   = value beyond warning_threshold (strict: > for GT,
    < for LT); a critical sample is beyond critical_threshold (same
    direction).
  * target breaches    = >= persistence_samples breaching samples inside
    evaluation_window_seconds.
  * severity           = CRITICAL when >= persistence_samples critical
    samples are in the window, else WARNING.  Severity never de-escalates
    while the event is active (only RECOVERED/RESOLVED end it).
  * occurrence_count   = number of evaluation runs that observed a breach
    (one per generate pass, not per sample — window samples recur across
    passes and are not double-counted as rows).
  * value_peak         = worst breaching value seen (max for GT, min for
    LT); last_value = most recent breaching value.
  * recovery evidence  = >= 1 sample inside recovery_window_seconds and
    none of them breaching.  No samples in the window = no evidence, the
    event stays active.

All telemetry is synthetic — the engine never contacts real devices.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.alerts.models import AlertEvent, AlertRule
from app.modules.inventory.models import Device, Interface
from app.modules.telemetry.models import TelemetrySample

DEVICE_SCOPES = ("GLOBAL", "DEVICE_TYPE", "DEVICE")
ACTIVE_STATUSES = ("OPEN", "ACKNOWLEDGED")


@dataclass(frozen=True)
class _Target:
    scope_key: str  # target_type:target_id — half of the fingerprint
    device_id: int | None
    interface_id: int | None
    label: str  # human label for the generated message


@dataclass
class EvalSummary:
    """Counters for one evaluation pass (tests, logging, smoke)."""

    rules_evaluated: int = 0
    opened: int = 0
    updated: int = 0
    escalated: int = 0
    recovered: int = 0


def _beyond(value: float, comparator: str, threshold: float) -> bool:
    """True when `value` breaches `threshold` in the rule's direction."""
    return value > threshold if comparator == "GT" else value < threshold


def _worst(values: list[float], comparator: str) -> float:
    """Worst (most breaching) value: max for GT rules, min for LT rules."""
    return max(values) if comparator == "GT" else min(values)


def _message(rule: AlertRule, target: _Target, value: float, severity: str) -> str:
    op = ">" if rule.comparator == "GT" else "<"
    threshold = rule.critical_threshold if severity == "CRITICAL" else rule.warning_threshold
    return (
        f"{rule.name}: {rule.metric} {op} {threshold:g} on {target.label} "
        f"(value={value:g}, synthetic)"
    )


async def _device_targets(session: AsyncSession, rule: AlertRule) -> list[_Target]:
    stmt = select(Device.id, Device.hostname)
    if rule.scope_type == "DEVICE_TYPE":
        stmt = stmt.where(Device.type == rule.scope_ref)
    elif rule.scope_type == "DEVICE":
        try:
            stmt = stmt.where(Device.id == int(rule.scope_ref or ""))
        except ValueError:
            return []
    rows = (await session.execute(stmt.order_by(Device.id))).all()
    return [_Target(f"device:{r.id}", r.id, None, r.hostname) for r in rows]


async def _interface_target(session: AsyncSession, rule: AlertRule) -> _Target | None:
    try:
        interface_id = int(rule.scope_ref or "")
    except ValueError:
        return None
    row = (
        await session.execute(
            select(Interface.id, Interface.device_id, Interface.name, Device.hostname)
            .join(Device, Device.id == Interface.device_id)
            .where(Interface.id == interface_id)
        )
    ).first()
    if row is None:
        return None
    return _Target(f"interface:{row.id}", row.device_id, row.id, f"{row.hostname}/{row.name}")


async def _evaluate_rule(
    session: AsyncSession, rule: AlertRule, now: datetime, summary: EvalSummary
) -> None:
    metric_col = getattr(TelemetrySample, rule.metric, None)
    if metric_col is None:  # unknown metric — rule created before a schema change
        return
    is_device_scope = rule.scope_type in DEVICE_SCOPES

    if is_device_scope:
        targets = await _device_targets(session, rule)
        if not targets:
            return
        device_ids = [t.device_id for t in targets if t.device_id is not None]
        key_of = {d: f"device:{d}" for d in device_ids}
        stmt = select(
            TelemetrySample.device_id, TelemetrySample.recorded_at, metric_col.label("value")
        ).where(
            TelemetrySample.interface_id.is_(None),
            metric_col.is_not(None),
            TelemetrySample.device_id.in_(device_ids),
        )
    else:
        target = await _interface_target(session, rule)
        if target is None:
            return
        targets = [target]
        key_of = {target.interface_id: target.scope_key}  # type: ignore[dict-item]
        stmt = select(
            TelemetrySample.interface_id, TelemetrySample.recorded_at, metric_col.label("value")
        ).where(
            TelemetrySample.interface_id == target.interface_id,
            metric_col.is_not(None),
        )

    horizon = now - timedelta(
        seconds=max(rule.evaluation_window_seconds, rule.recovery_window_seconds)
    )
    rows = (
        await session.execute(
            stmt.where(TelemetrySample.recorded_at >= horizon).where(
                TelemetrySample.recorded_at <= now
            )
        )
    ).all()
    samples_by_key: dict[str, list[tuple[datetime, float]]] = {t.scope_key: [] for t in targets}
    for row in rows:
        key = key_of.get(row[0])
        if key is not None and row[2] is not None:
            samples_by_key[key].append((row[1], float(row[2])))

    active_rows = (
        (
            await session.execute(
                select(AlertEvent).where(
                    AlertEvent.rule_id == rule.id,
                    AlertEvent.status.in_(ACTIVE_STATUSES),
                )
            )
        )
        .scalars()
        .all()
    )
    active = {e.fingerprint: e for e in active_rows}

    eval_start = now - timedelta(seconds=rule.evaluation_window_seconds)
    rec_start = now - timedelta(seconds=rule.recovery_window_seconds)

    for target in targets:
        all_samples = samples_by_key.get(target.scope_key, [])
        eval_samples = [(ts, v) for ts, v in all_samples if ts >= eval_start]
        rec_samples = [(ts, v) for ts, v in all_samples if ts >= rec_start]
        breaches = [
            (ts, v) for ts, v in eval_samples if _beyond(v, rule.comparator, rule.warning_threshold)
        ]
        criticals = [v for _, v in breaches if _beyond(v, rule.comparator, rule.critical_threshold)]
        fingerprint = f"{rule.id}:{target.scope_key}"
        event = active.get(fingerprint)

        if len(breaches) >= rule.persistence_samples:
            severity = "CRITICAL" if len(criticals) >= rule.persistence_samples else "WARNING"
            breaches.sort(key=lambda pair: pair[0])
            latest_value = breaches[-1][1]
            run_worst = _worst([v for _, v in breaches], rule.comparator)
            if event is None:
                event = AlertEvent(
                    rule_id=rule.id,
                    scope_key=target.scope_key,
                    fingerprint=fingerprint,
                    device_id=target.device_id,
                    interface_id=target.interface_id,
                    severity=severity,
                    status="OPEN",
                    opened_at=now,
                    last_seen_at=now,
                    occurrence_count=1,
                    value_at_open=latest_value,
                    value_peak=run_worst,
                    last_value=latest_value,
                    message=_message(rule, target, latest_value, severity),
                )
                session.add(event)
                summary.opened += 1
                continue

            event.last_seen_at = now
            event.occurrence_count += 1
            event.last_value = latest_value
            if event.value_peak is None:
                event.value_peak = run_worst
            else:
                event.value_peak = _worst([event.value_peak, run_worst], rule.comparator)
            if severity == "CRITICAL" and event.severity == "WARNING":
                event.severity = "CRITICAL"
                summary.escalated += 1
            summary.updated += 1
            continue

        # Not breaching (or below persistence): auto-recovery needs positive
        # evidence — at least one sample in the recovery window, all clean.
        if (
            event is not None
            and rec_samples
            and not any(_beyond(v, rule.comparator, rule.warning_threshold) for _, v in rec_samples)
        ):
            event.status = "RECOVERED"
            event.recovered_at = now
            summary.recovered += 1


async def evaluate(session: AsyncSession, *, now: datetime | None = None) -> EvalSummary:
    """Evaluate every enabled rule against recent samples; mutate events.

    Caller owns the transaction: commit (or roll back) together with the
    telemetry rows that triggered this pass.
    """
    now = now or datetime.now(UTC)
    summary = EvalSummary()
    rules = (
        (
            await session.execute(
                select(AlertRule).where(AlertRule.enabled.is_(True)).order_by(AlertRule.id)
            )
        )
        .scalars()
        .all()
    )
    for rule in rules:
        summary.rules_evaluated += 1
        await _evaluate_rule(session, rule, now, summary)
    return summary
