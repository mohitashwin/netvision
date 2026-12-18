"""Idempotent deterministic seed for the NETWORK_DESIGN.md lab.

Usage:
    python -m app.seed.run_seed                 # inventory + scenarios (no users)
    python -m app.seed.run_seed --demo-users     # also 3 demo users (opt-in)

Demo users are OFF by default (demo safeguard). When requested with
--demo-users they get real Argon2id hashes of NV_DEMO_USER_PASSWORD, so
Phase 3 logins work against the synthetic lab accounts. The seed refuses to
create demo users when NV_ENVIRONMENT=production.

Every insert is get-or-create on a natural key: re-running never duplicates
rows and never rewrites existing data. Validation runs against the database
after the write and aborts (non-zero exit) if any invariant is broken.
"""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import json
import sys
from dataclasses import dataclass, field
from datetime import UTC
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_sessionmaker
from app.modules.auth.models import Role, User
from app.modules.inventory.models import (
    Device,
    Interface,
    Location,
    NetworkLink,
    Subnet,
    Vlan,
)
from app.modules.telemetry.models import SimulationScenario
from app.seed import data as seed


class SeedValidationError(RuntimeError):
    """Raised when post-seed invariants do not hold."""


@dataclass
class SeedResult:
    created: dict[str, int] = field(default_factory=dict)
    existing: dict[str, int] = field(default_factory=dict)
    demo_users: int = 0
    validations: list[str] = field(default_factory=list)

    def bump(self, entity: str, created: bool) -> None:
        bucket = self.created if created else self.existing
        bucket[entity] = bucket.get(entity, 0) + 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "created": self.created,
            "existing": self.existing,
            "demo_users": self.demo_users,
            "validations": self.validations,
        }


async def _get_or_create(
    session: AsyncSession,
    model: type,
    keys: dict[str, Any],
    defaults: dict[str, Any],
    result: SeedResult,
    entity: str,
) -> Any:
    stmt: Select[Any] = select(model).where(*(getattr(model, k) == v for k, v in keys.items()))
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is not None:
        result.bump(entity, created=False)
        return row
    row = model(**keys, **defaults)
    session.add(row)
    await session.flush()
    result.bump(entity, created=True)
    return row


async def _seed_inventory(session: AsyncSession, result: SeedResult) -> None:
    # locations: resolve parent codes -> ids in insertion order (parents first)
    loc_id_by_code: dict[str, int] = {}
    for code, name, ltype, parent_code in seed.LOCATIONS:
        parent_id = loc_id_by_code[parent_code] if parent_code else None
        row = await _get_or_create(
            session,
            Location,
            keys={"code": code},
            defaults={"name": name, "type": ltype, "parent_id": parent_id},
            result=result,
            entity="locations",
        )
        loc_id_by_code[code] = row.id

    # roles
    role_id_by_name: dict[str, int] = {}
    for name, description in seed.ROLES:
        row = await _get_or_create(
            session,
            Role,
            keys={"name": name},
            defaults={"description": description},
            result=result,
            entity="roles",
        )
        role_id_by_name[name] = row.id

    # vlans: unique per (vlan_id, site) — deviation #1
    vlan_id_by_key: dict[tuple[int, str], int] = {}
    for vlan_num, vname, site, purpose in seed.VLANS:
        row = await _get_or_create(
            session,
            Vlan,
            keys={"vlan_id": vlan_num, "location_id": loc_id_by_code[site]},
            defaults={"name": vname, "purpose": purpose},
            result=result,
            entity="vlans",
        )
        vlan_id_by_key[(vlan_num, site)] = row.id

    # subnets
    subnet_id_by_cidr: dict[str, int] = {}
    for cidr, gateway, subnet_vlan, site, dhcp, description in seed.SUBNETS:
        vlan_id: int | None = (
            vlan_id_by_key[(subnet_vlan, site)] if subnet_vlan is not None else None
        )
        row = await _get_or_create(
            session,
            Subnet,
            keys={"cidr": cidr},
            defaults={
                "gateway_ip": gateway,
                "vlan_id": vlan_id,
                "location_id": loc_id_by_code[site],
                "dhcp_enabled": dhcp,
                "description": description,
            },
            result=result,
            entity="subnets",
        )
        subnet_id_by_cidr[cidr] = row.id

    # devices — every device is synthetic
    device_id_by_host: dict[str, int] = {}
    for host, dtype, vendor, model, mgmt_ip, loc, serial, os_image, notes in seed.DEVICES:
        row = await _get_or_create(
            session,
            Device,
            keys={"hostname": host},
            defaults={
                "type": dtype,
                "vendor": vendor,
                "model": model,
                "mgmt_ip": mgmt_ip,
                "location_id": loc_id_by_code[loc],
                "status": "ONLINE",
                "serial": serial,
                "os_image": os_image,
                "device_metadata": {"synthetic": True, "phase": 2},
                "notes": notes,
            },
            result=result,
            entity="devices",
        )
        device_id_by_host[host] = row.id

    # interfaces (network devices + single-NIC endpoints)
    iface_id_by_key: dict[tuple[str, str], int] = {}
    for host, name, speed, ip, cidr, vlan_key, admin, oper, desc in seed.IFACES:
        iface_vlan_id: int | None = vlan_id_by_key[vlan_key] if vlan_key else None
        iface_subnet_id: int | None = subnet_id_by_cidr[cidr] if cidr else None
        row = await _get_or_create(
            session,
            Interface,
            keys={"device_id": device_id_by_host[host], "name": name},
            defaults={
                "speed_mbps": speed,
                "admin_status": admin,
                "oper_status": oper,
                "ip_address": ip,
                "subnet_id": iface_subnet_id,
                "vlan_id": iface_vlan_id,
                "description": desc,
            },
            result=result,
            entity="interfaces",
        )
        iface_id_by_key[(host, name)] = row.id

    # links: canonical a < b ordering (CHECK a_lt_b enforces it)
    for a_host, a_if, b_host, b_if, media, speed, status in seed.LINKS:
        a_id = iface_id_by_key[(a_host, a_if)]
        b_id = iface_id_by_key[(b_host, b_if)]
        lo, hi = (a_id, b_id) if a_id < b_id else (b_id, a_id)
        await _get_or_create(
            session,
            NetworkLink,
            keys={"a_interface_id": lo, "b_interface_id": hi},
            defaults={"media": media, "speed_mbps": speed, "status": status},
            result=result,
            entity="network_links",
        )

    # simulation scenario DEFINITIONS (idle, never started by a user)
    for name, mode, parameters, scenario_seed in seed.SCENARIOS:
        await _get_or_create(
            session,
            SimulationScenario,
            keys={"name": name},
            defaults={
                "mode": mode,
                "parameters": parameters,
                "seed": scenario_seed,
                "is_active": False,
                "started_at": None,
                "ended_at": None,
                "started_by": None,
            },
            result=result,
            entity="simulation_scenarios",
        )


async def _seed_demo_users(session: AsyncSession, result: SeedResult, password: str) -> None:
    """Opt-in development accounts with real Argon2id hashes (Phase 3).

    Re-running refreshes the hash (password rotation) and never duplicates
    users. Refuses to run when NV_ENVIRONMENT=production.
    """
    settings = get_settings()
    if settings.environment == "production":
        raise SystemExit("refusing to seed demo users in production")
    if len(password) < settings.min_password_length:
        raise SystemExit(
            f"NV_DEMO_USER_PASSWORD must be at least {settings.min_password_length} characters"
        )
    pw_hash = hash_password(password)
    users = (
        ("admin", "ADMIN"),
        ("operator", "NETWORK_OPERATOR"),
        ("viewer", "VIEWER"),
    )
    roles = {r.name: r.id for r in (await session.execute(select(Role))).scalars()}
    for username, role_name in users:
        row = await _get_or_create(
            session,
            User,
            keys={"username": username},
            defaults={
                "password_hash": pw_hash,
                "role_id": roles[role_name],
                "is_active": True,
            },
            result=result,
            entity="users",
        )
        # Idempotent re-seed: keep hash/role/state aligned with current env.
        if row.password_hash != pw_hash or row.role_id != roles[role_name] or not row.is_active:
            row.password_hash = pw_hash
            row.role_id = roles[role_name]
            row.is_active = True
        result.demo_users += 1


async def validate_inventory(session: AsyncSession) -> list[str]:
    """Read back from the DB and enforce every Phase 2 invariant."""
    problems: list[str] = []

    async def count(model: type) -> int:
        stmt = select(func.count()).select_from(model)
        return int((await session.execute(stmt)).scalar_one())

    # 1. exact expected row counts
    models: dict[str, type] = {
        "roles": Role,
        "locations": Location,
        "vlans": Vlan,
        "subnets": Subnet,
        "devices": Device,
        "interfaces": Interface,
        "network_links": NetworkLink,
        "simulation_scenarios": SimulationScenario,
    }
    for entity, model in models.items():
        actual = await count(model)
        expected = seed.EXPECTED_COUNTS[entity]
        if actual != expected:
            problems.append(f"{entity}: expected {expected} rows, found {actual}")

    # 2. demo safeguard: users only exist when explicitly requested
    user_count = await count(User)
    if user_count not in (0, 3):
        problems.append(f"users: expected 0 or 3 rows, found {user_count}")

    # 3. subnet overlap: every prefix must be disjoint
    prefixes = [ipaddress.ip_network(c) for c, *_ in seed.SUBNETS]
    for i, a in enumerate(prefixes):
        for b in prefixes[i + 1 :]:
            if a.overlaps(b):
                problems.append(f"subnet overlap: {a} vs {b}")

    # 4. every interface IP sits inside its declared subnet
    subnets_by_id: dict[int, Any] = {}
    subnets: dict[str, Any] = {}
    for s in (await session.execute(select(Subnet))).scalars():
        subnets_by_id[s.id] = s
        subnets[str(s.cidr)] = ipaddress.ip_network(str(s.cidr))
    for iface in (await session.execute(select(Interface))).scalars():
        if iface.ip_address is None or iface.subnet_id is None:
            continue
        subnet = subnets_by_id[iface.subnet_id]
        if ipaddress.ip_address(str(iface.ip_address)) not in ipaddress.ip_network(
            str(subnet.cidr)
        ):
            problems.append(f"interface {iface.ip_address} outside subnet {subnet.cidr}")

    # 5. every mgmt_ip falls inside some seeded subnet
    all_nets = list(subnets.values())
    for dev in (await session.execute(select(Device))).scalars():
        if not any(ipaddress.ip_address(str(dev.mgmt_ip)) in net for net in all_nets):
            problems.append(f"mgmt_ip {dev.mgmt_ip} ({dev.hostname}) in no subnet")

    return problems


async def _seed_telemetry_baseline(session: AsyncSession, result: SeedResult) -> None:
    """Small deterministic baseline batch: 27 devices x 12 device-level
    samples at 10-minute marks (2026-12-18T00:00Z..01:50Z) = 324 rows.

    Runs only when `telemetry_samples` is empty so re-seeding never touches
    live/generated data. Reported via created/existing (not validations) —
    the baseline size is intentionally independent of EXPECTED_COUNTS.
    """
    from datetime import datetime, timedelta

    from app.modules.telemetry import generator
    from app.modules.telemetry.ingest import insert_samples
    from app.modules.telemetry.models import TelemetrySample

    existing = int(
        (await session.execute(select(func.count()).select_from(TelemetrySample))).scalar_one()
    )
    if existing:
        result.existing["telemetry_samples"] = existing
        return

    device_ids = sorted((await session.execute(select(Device.id).order_by(Device.id))).scalars())
    base = datetime(2026, 12, 18, 0, 0, tzinfo=UTC)
    ctx = generator.GeneratorContext(mode="normal", seed=generator.DEFAULT_SEED)
    rows: list[dict[str, Any]] = []
    for i in range(12):
        ts = base + timedelta(minutes=10 * i)
        for device_id in device_ids:
            rows.append(generator.device_row(ctx, device_id, ts))
    written = await insert_samples(session, rows)
    result.created["telemetry_samples"] = written


async def run_seed(
    *,
    demo_users: bool = False,
    demo_password: str = "",
    session: AsyncSession | None = None,
) -> SeedResult:
    result = SeedResult()
    settings = get_settings()
    if demo_users and settings.environment == "production":
        raise SystemExit("refusing to seed demo users in production")
    owns_session = session is None
    if session is None:
        session = get_sessionmaker()()
    try:
        await _seed_inventory(session, result)
        await _seed_telemetry_baseline(session, result)
        if demo_users:
            if not demo_password:
                raise SystemExit("demo users requested but NV_DEMO_USER_PASSWORD is empty")
            await _seed_demo_users(session, result, demo_password)
        problems = await validate_inventory(session)
        if problems:
            raise SeedValidationError(
                "seed validation failed:\n" + "\n".join(f"  - {p}" for p in problems)
            )
        result.validations.append("all inventory invariants OK")
        await session.commit()
        return result
    except BaseException:
        await session.rollback()
        raise
    finally:
        if owns_session:
            await session.close()


async def _main() -> int:
    parser = argparse.ArgumentParser(description="NetVision deterministic seed")
    parser.add_argument(
        "--demo-users",
        action="store_true",
        help="also create admin/operator/viewer (Argon2id hashes of NV_DEMO_USER_PASSWORD)",
    )
    args = parser.parse_args()

    settings = get_settings()
    try:
        result = await run_seed(
            demo_users=args.demo_users,
            demo_password=settings.demo_user_password,
        )
    except SeedValidationError as exc:
        print(f"SEED FAILED\n{exc}", file=sys.stderr)
        return 1
    print(json.dumps(result.as_dict(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
