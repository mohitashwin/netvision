"""Deterministic synthetic telemetry generator (FR-N6, Phase 5).

`SYNTHETIC_SOURCE = "synthetic"` tags every generated row so no sample is
ever mistaken for a real device measurement (Cisco Packet Tracer remains
optional and unused — all telemetry here is simulated).

Determinism: for a fixed (seed, mode, device/interface, epoch) the metric
values are reproducible — each sample derives its own RNG from that tuple,
so row values do not depend on generation order or tick count.

State model per mode (bounds from PROJECT_STATUS Phase 5):

    normal        healthy ranges
    degraded      cpu/mem/latency/loss elevated, bandwidth moderate
    link_failure  affected interfaces: UP -> False, loss 6..12 %, latency
                  250..600 ms, bandwidth/util 0; unaffected rows healthy
    recovery      ≈ normal with slight residual elevation

Device-level rows carry cpu/memory/latency/loss/uptime (interface_id NULL);
interface rows carry interface_up/bandwidth/util plus latency/loss.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

SYNTHETIC_SOURCE = "synthetic"
DEFAULT_SEED = 1000

MODES = ("normal", "degraded", "link_failure", "recovery")

# metric bounds: (min, max) per mode for device-level health metrics
_DEVICE_BOUNDS: dict[str, dict[str, tuple[float, float]]] = {
    "normal": {
        "cpu": (8.0, 45.0),
        "memory": (30.0, 60.0),
        "latency": (2.0, 15.0),
        "loss": (0.0, 0.2),
        "util": (0.0, 40.0),
    },
    "degraded": {
        "cpu": (75.0, 95.0),
        "memory": (70.0, 92.0),
        "latency": (45.0, 90.0),
        "loss": (0.5, 2.0),
        "util": (40.0, 85.0),
    },
    "recovery": {
        "cpu": (20.0, 55.0),
        "memory": (40.0, 70.0),
        "latency": (8.0, 25.0),
        "loss": (0.0, 0.5),
        "util": (5.0, 50.0),
    },
    "link_failure": {
        "cpu": (10.0, 50.0),
        "memory": (30.0, 65.0),
        "latency": (3.0, 20.0),
        "loss": (0.0, 0.3),
        "util": (0.0, 40.0),
    },
}

# affected (down) interface metrics under link_failure
_DOWN_IFACE = {
    "latency": (250.0, 600.0),
    "loss": (6.0, 12.0),
}


def _r2(value: float) -> float:
    return round(value, 2)


@dataclass(frozen=True)
class GeneratorContext:
    """Immutable inputs that fully determine a generated tick."""

    seed: int = DEFAULT_SEED
    mode: str = "normal"
    scenario_id: int | None = None
    affect_all: bool = False
    affected_device_ids: frozenset[int] = field(default_factory=frozenset)
    affected_interface_ids: frozenset[int] = field(default_factory=frozenset)

    @classmethod
    def build(
        cls,
        *,
        mode: str,
        seed: int = DEFAULT_SEED,
        scenario_id: int | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> GeneratorContext:
        """Derive affected sets from scenario parameters (or affect_all)."""
        params = parameters or {}
        affect_all = bool(params.get("affect_all", False))
        device_ids = frozenset(int(i) for i in params.get("device_ids", []) or [])
        interface_ids = frozenset(int(i) for i in params.get("interface_ids", []) or [])
        return cls(
            seed=seed,
            mode=mode,
            scenario_id=scenario_id,
            affect_all=affect_all,
            affected_device_ids=device_ids,
            affected_interface_ids=interface_ids,
        )


def _rng(ctx: GeneratorContext, device_id: int, key: str, epoch: int) -> random.Random:
    return random.Random(f"{ctx.seed}|{ctx.mode}|{device_id}|{key}|{epoch}")


def _is_affected(ctx: GeneratorContext, device_id: int, interface_id: int | None) -> bool:
    if ctx.mode != "link_failure":
        return False
    if ctx.affect_all:
        return True
    if interface_id is not None and interface_id in ctx.affected_interface_ids:
        return True
    return device_id in ctx.affected_device_ids


def _uptime(device_id: int, epoch: int) -> int:
    return epoch % 1_000_000 + device_id


def device_row(ctx: GeneratorContext, device_id: int, recorded_at: datetime) -> dict[str, Any]:
    """Device-level sample (interface_id NULL) for one device at one epoch."""
    epoch = int(recorded_at.timestamp())
    rng = _rng(ctx, device_id, "dev", epoch)
    b = _DEVICE_BOUNDS[ctx.mode]
    down = _is_affected(ctx, device_id, None)
    if down:
        latency = _r2(rng.uniform(*_DOWN_IFACE["latency"]))
        loss = _r2(rng.uniform(*_DOWN_IFACE["loss"]))
    else:
        latency = _r2(rng.uniform(*b["latency"]))
        loss = _r2(rng.uniform(*b["loss"]))
    return {
        "device_id": device_id,
        "interface_id": None,
        "recorded_at": recorded_at,
        "cpu_pct": _r2(rng.uniform(*b["cpu"])),
        "memory_pct": _r2(rng.uniform(*b["memory"])),
        "latency_ms": latency,
        "packet_loss_pct": loss,
        "bandwidth_in_mbps": None,
        "bandwidth_out_mbps": None,
        "bandwidth_util_pct": None,
        "interface_up": None,
        "uptime_seconds": _uptime(device_id, epoch),
        "scenario_id": ctx.scenario_id,
        "source": SYNTHETIC_SOURCE,
    }


def interface_row(
    ctx: GeneratorContext,
    interface_id: int,
    device_id: int,
    speed_mbps: int | None,
    recorded_at: datetime,
) -> dict[str, Any]:
    """Interface-level sample for one interface at one epoch."""
    epoch = int(recorded_at.timestamp())
    rng = _rng(ctx, device_id, f"if{interface_id}", epoch)
    b = _DEVICE_BOUNDS[ctx.mode]
    down = _is_affected(ctx, device_id, interface_id)
    if down:
        return {
            "device_id": device_id,
            "interface_id": interface_id,
            "recorded_at": recorded_at,
            "cpu_pct": None,
            "memory_pct": None,
            "latency_ms": _r2(rng.uniform(*_DOWN_IFACE["latency"])),
            "packet_loss_pct": _r2(rng.uniform(*_DOWN_IFACE["loss"])),
            "bandwidth_in_mbps": 0.0,
            "bandwidth_out_mbps": 0.0,
            "bandwidth_util_pct": 0.0,
            "interface_up": False,
            "uptime_seconds": None,
            "scenario_id": ctx.scenario_id,
            "source": SYNTHETIC_SOURCE,
        }
    util = _r2(rng.uniform(*b["util"]))
    capacity = float(speed_mbps) if speed_mbps else 1000.0
    in_mbps = _r2(util / 100.0 * capacity * rng.uniform(0.6, 1.0))
    out_mbps = _r2(util / 100.0 * capacity * rng.uniform(0.3, 0.7))
    return {
        "device_id": device_id,
        "interface_id": interface_id,
        "recorded_at": recorded_at,
        "cpu_pct": None,
        "memory_pct": None,
        "latency_ms": _r2(rng.uniform(*b["latency"])),
        "packet_loss_pct": _r2(rng.uniform(*b["loss"])),
        "bandwidth_in_mbps": in_mbps,
        "bandwidth_out_mbps": out_mbps,
        "bandwidth_util_pct": util,
        "interface_up": True,
        "uptime_seconds": None,
        "scenario_id": ctx.scenario_id,
        "source": SYNTHETIC_SOURCE,
    }


def generate_tick(
    ctx: GeneratorContext,
    recorded_at: datetime,
    devices: Sequence[tuple[int, None]],
    interfaces: Sequence[tuple[int, int, int | None]],
) -> list[dict[str, Any]]:
    """All rows for one sampling epoch: one device row per device plus one
    row per linked interface. `interfaces` are (id, device_id, speed_mbps)."""
    rows: list[dict[str, Any]] = []
    for device_id, _ in devices:
        rows.append(device_row(ctx, device_id, recorded_at))
    for interface_id, device_id, speed in interfaces:
        rows.append(interface_row(ctx, interface_id, device_id, speed, recorded_at))
    return rows
