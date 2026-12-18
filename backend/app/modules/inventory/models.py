"""Inventory tables: locations, devices, interfaces, vlans, subnets, links."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CIDR, INET, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

DEVICE_TYPES = ("ROUTER", "SWITCH", "SERVER", "ENDPOINT")
DEVICE_STATUSES = ("ONLINE", "OFFLINE", "DEGRADED", "MAINTENANCE", "DECOMMISSIONED")
LOCATION_TYPES = ("SITE", "BUILDING", "FLOOR", "RACK")
IF_ADMIN = ("UP", "DOWN")
IF_OPER = ("UP", "DOWN", "TESTING")
LINK_MEDIA = ("COPPER", "FIBRE", "SERIAL", "WIRELESS")
LINK_STATUS = ("UP", "DOWN", "DEGRADED")


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (CheckConstraint(f"type IN {LOCATION_TYPES}", name="type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT", name="fk_locations_parent_id_locations"),
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


class Vlan(Base):
    __tablename__ = "vlans"
    __table_args__ = (
        CheckConstraint("vlan_id >= 1 AND vlan_id <= 4094", name="vlan_id_range"),
        # VLAN IDs are unique per site / Layer-2 domain, NOT globally: both the
        # HQ and the branch legitimately use VLAN 10 (approved deviation #1).
        UniqueConstraint("vlan_id", "location_id", name="vlan_id_location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vlan_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT", name="fk_vlans_location_id_locations"),
        nullable=False,
    )
    purpose: Mapped[str | None] = mapped_column(Text)


class Subnet(Base):
    __tablename__ = "subnets"
    __table_args__ = (
        # Gateway must live inside its own subnet (refinement D).
        CheckConstraint("gateway_ip <<= cidr", name="gateway_in_subnet"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cidr: Mapped[str] = mapped_column(CIDR, nullable=False, unique=True)
    gateway_ip: Mapped[str] = mapped_column(INET, nullable=False)
    vlan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("vlans.id", ondelete="RESTRICT", name="fk_subnets_vlan_id_vlans")
    )
    location_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT", name="fk_subnets_location_id_locations"),
        nullable=False,
    )
    dhcp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[str | None] = mapped_column(Text)


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(f"type IN {DEVICE_TYPES}", name="type"),
        CheckConstraint(f"status IN {DEVICE_STATUSES}", name="status"),
        Index("ix_devices_status", "status"),
        Index("ix_devices_type", "type"),
        Index("ix_devices_location_id", "location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hostname: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    vendor: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    # Management IP uniqueness is ENTERPRISE-WIDE (global), not per location:
    # management addresses must never collide anywhere in the estate.
    mgmt_ip: Mapped[str] = mapped_column(INET, nullable=False, unique=True)
    location_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT", name="fk_devices_location_id_locations"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ONLINE")
    serial: Mapped[str | None] = mapped_column(String(64), unique=True)
    os_image: Mapped[str | None] = mapped_column(String(128))
    device_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default="{}"
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Interface(Base):
    __tablename__ = "interfaces"
    __table_args__ = (
        UniqueConstraint("device_id", "name", name="device_id_name"),
        CheckConstraint(f"admin_status IN {IF_ADMIN}", name="admin_status"),
        CheckConstraint(f"oper_status IN {IF_OPER}", name="oper_status"),
        CheckConstraint("speed_mbps > 0", name="speed_positive"),
        # Referenced by telemetry_samples' composite FK (interface must belong
        # to the sample's device); harmless extra uniqueness on the PK.
        UniqueConstraint("id", "device_id", name="id_device_id"),
        Index("ix_interfaces_device_id", "device_id"),
        Index("ix_interfaces_vlan_id", "vlan_id"),
        Index("ix_interfaces_subnet_id", "subnet_id"),
        # Duplicate IP allocation is impossible database-wide (NULLs allowed:
        # L2 switchports carry no address).
        Index(
            "ux_interfaces_ip_address",
            "ip_address",
            unique=True,
            postgresql_where=text("ip_address IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("devices.id", ondelete="RESTRICT", name="fk_interfaces_device_id_devices"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    mac: Mapped[str | None] = mapped_column(String(17), unique=True)
    speed_mbps: Mapped[int] = mapped_column(BigInteger, nullable=False)
    admin_status: Mapped[str] = mapped_column(String(8), nullable=False, default="UP")
    oper_status: Mapped[str] = mapped_column(String(8), nullable=False, default="UP")
    ip_address: Mapped[str | None] = mapped_column(INET)
    subnet_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("subnets.id", ondelete="RESTRICT", name="fk_interfaces_subnet_id_subnets"),
    )
    vlan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("vlans.id", ondelete="RESTRICT", name="fk_interfaces_vlan_id_vlans")
    )
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class NetworkLink(Base):
    __tablename__ = "network_links"
    __table_args__ = (
        # a < b enforces a canonical direction: self-links (a = b), duplicate
        # links and reversed (b, a) duplicates are all impossible.
        CheckConstraint("a_interface_id < b_interface_id", name="a_lt_b"),
        UniqueConstraint("a_interface_id", "b_interface_id", name="a_interface_id_b_interface_id"),
        CheckConstraint(f"media IN {LINK_MEDIA}", name="media"),
        CheckConstraint(f"status IN {LINK_STATUS}", name="status"),
        CheckConstraint("speed_mbps > 0", name="speed_positive"),
        Index("ix_network_links_a_interface_id", "a_interface_id"),
        Index("ix_network_links_b_interface_id", "b_interface_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    a_interface_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "interfaces.id", ondelete="CASCADE", name="fk_network_links_a_interface_id_interfaces"
        ),
        nullable=False,
    )
    b_interface_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "interfaces.id", ondelete="CASCADE", name="fk_network_links_b_interface_id_interfaces"
        ),
        nullable=False,
    )
    media: Mapped[str] = mapped_column(String(16), nullable=False)
    speed_mbps: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="UP")
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
