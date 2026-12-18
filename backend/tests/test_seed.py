"""Integration tests: deterministic seed, demo safeguard, DB constraints.

Runs against the local dev database. The seed is idempotent (get-or-create on
natural keys), so repeated runs are no-ops; every constraint test rolls back.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.inventory.models import (
    Device,
    Interface,
    Location,
    NetworkLink,
    Subnet,
    Vlan,
)
from app.modules.telemetry.models import TelemetrySample
from app.seed.run_seed import run_seed, validate_inventory


async def test_seed_is_idempotent(db: AsyncSession):
    result = await run_seed(session=db)
    assert result.created == {}  # dev DB already seeded — nothing new
    assert result.validations == ["all inventory invariants OK"]
    assert await validate_inventory(db) == []


async def test_seed_never_touches_users_by_default(db: AsyncSession):
    """Plain seed (no --demo-users) must not create or modify user rows."""
    before = int((await db.execute(select(func.count()).select_from(User))).scalar_one())
    result = await run_seed(session=db)
    assert "users" not in result.created and "users" not in result.existing
    after = int((await db.execute(select(func.count()).select_from(User))).scalar_one())
    assert after == before


async def test_demo_users_opt_in_creates_three_with_argon2id(db: AsyncSession, demo_password: str):
    result = await run_seed(session=db, demo_users=True, demo_password=demo_password)
    assert result.demo_users == 3
    count = int((await db.execute(select(func.count()).select_from(User))).scalar_one())
    assert count == 3
    users = (await db.execute(select(User))).scalars().all()
    for u in users:
        assert u.password_hash.startswith("$argon2id$"), "Phase 3 uses real Argon2id hashes"
    # Idempotent: a second run must not duplicate the accounts.
    again = await run_seed(session=db, demo_users=True, demo_password=demo_password)
    assert again.demo_users == 3
    count2 = int((await db.execute(select(func.count()).select_from(User))).scalar_one())
    assert count2 == 3


async def test_vlan_unique_per_site(db: AsyncSession):
    hq = (await db.execute(select(Location).where(Location.code == "HQ"))).scalar_one()
    db.add(Vlan(vlan_id=10, location_id=hq.id, name="DUPLICATE"))
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_mgmt_ip_unique_globally(db: AsyncSession):
    first = (await db.execute(select(Device).where(Device.hostname == "HQ-R1"))).scalar_one()
    db.add(
        Device(
            hostname="rogue-device",
            type="ROUTER",
            vendor="Evil",
            model="X",
            mgmt_ip=first.mgmt_ip,  # same IP as an existing device
            location_id=first.location_id,
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_interface_speed_must_be_positive(db: AsyncSession):
    r1 = (await db.execute(select(Device).where(Device.hostname == "HQ-R1"))).scalar_one()
    db.add(
        Interface(
            device_id=r1.id,
            name="bad0",
            speed_mbps=0,
            admin_status="UP",
            oper_status="UP",
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_link_rejects_self_reference(db: AsyncSession):
    iface = (await db.execute(select(Interface).limit(1))).scalars().first()
    db.add(
        NetworkLink(
            a_interface_id=iface.id,
            b_interface_id=iface.id,  # a < b is violated (a = b)
            media="COPPER",
            speed_mbps=1000,
            status="UP",
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_gateway_must_live_in_its_subnet(db: AsyncSession):
    hq = (await db.execute(select(Location).where(Location.code == "HQ"))).scalar_one()
    db.add(
        Subnet(
            cidr="10.10.9.0/24",
            gateway_ip="10.10.10.1",  # outside 10.10.9.0/24
            location_id=hq.id,
            dhcp_enabled=False,
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_telemetry_duplicate_rejected_nulls_not_distinct(db: AsyncSession):
    """Two identical device-level samples (interface_id NULL) must collide."""
    r1 = (await db.execute(select(Device).where(Device.hostname == "HQ-R1"))).scalar_one()
    ts = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    db.add(TelemetrySample(device_id=r1.id, interface_id=None, recorded_at=ts, cpu_pct=10.0))
    await db.flush()
    db.add(TelemetrySample(device_id=r1.id, interface_id=None, recorded_at=ts, cpu_pct=11.0))
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_telemetry_interface_must_belong_to_device(db: AsyncSession):
    """Composite FK: interface from a DIFFERENT device must be rejected."""
    r1 = (await db.execute(select(Device).where(Device.hostname == "HQ-R1"))).scalar_one()
    sw1_if = (
        (await db.execute(select(Interface).where(Interface.device_id != r1.id).limit(1)))
        .scalars()
        .first()
    )
    db.add(
        TelemetrySample(
            device_id=r1.id,
            interface_id=sw1_if.id,  # belongs to another device
            recorded_at=datetime(2026, 12, 17, 12, 1, tzinfo=UTC),
            latency_ms=5.0,
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()
