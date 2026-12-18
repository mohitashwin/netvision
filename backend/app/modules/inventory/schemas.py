"""Inventory request/response schemas (FR-N1, FR-N2).

Conventions (ARCHITECTURE §6.5): list envelope {items, page, page_size,
total}; sort whitelisted per resource (invalid -> 422); machine-readable
error codes come from APIError, not from these models. Create/update bodies
reject unknown fields (extra="forbid") so typos surface as 422 instead of
silent no-ops.
"""

from __future__ import annotations

import ipaddress
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field

DeviceType = Literal["ROUTER", "SWITCH", "SERVER", "ENDPOINT"]
DeviceStatus = Literal["ONLINE", "OFFLINE", "DEGRADED", "MAINTENANCE", "DECOMMISSIONED"]
LocationType = Literal["SITE", "BUILDING", "FLOOR", "RACK"]
IfAdmin = Literal["UP", "DOWN"]
IfOper = Literal["UP", "DOWN", "TESTING"]
LinkMedia = Literal["COPPER", "FIBRE", "SERIAL", "WIRELESS"]
LinkStatus = Literal["UP", "DOWN", "DEGRADED"]

LOCATION_LEVEL = {"SITE": 0, "BUILDING": 1, "FLOOR": 2, "RACK": 3}

HOSTNAME_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
CODE_RE = r"^[A-Z][A-Z0-9-]{0,63}$"
MAC_RE = r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$"


def _ipv4(value: str) -> str:
    try:
        ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"not a valid IPv4 address: {value!r}") from exc
    return value


def _cidr(value: str) -> str:
    try:
        ipaddress.ip_network(value, strict=True)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"not a valid CIDR network (host bits set?): {value!r}") from exc
    return value


IPv4Str = Annotated[str, AfterValidator(_ipv4)]
CIDRStr = Annotated[str, AfterValidator(_cidr)]


# --- locations ---------------------------------------------------------------


class LocationOut(BaseModel):
    id: int
    code: str
    name: str
    type: str
    parent_id: int | None


class LocationCreate(BaseModel):
    model_config = {"extra": "forbid"}

    code: str = Field(pattern=CODE_RE)
    name: str = Field(min_length=1, max_length=128)
    type: LocationType
    parent_id: int | None = None


class LocationUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    name: str | None = Field(default=None, min_length=1, max_length=128)
    parent_id: int | None = None


class LocationList(BaseModel):
    items: list[LocationOut]
    page: int
    page_size: int
    total: int


# --- devices ----------------------------------------------------------------


class DeviceOut(BaseModel):
    id: int
    hostname: str
    type: str
    vendor: str
    model: str
    mgmt_ip: str
    location_id: int
    status: str
    serial: str | None
    os_image: str | None
    metadata: dict[str, Any]
    notes: str | None
    created_at: datetime
    updated_at: datetime


class DeviceCreate(BaseModel):
    model_config = {"extra": "forbid"}

    hostname: str = Field(pattern=HOSTNAME_RE)
    type: DeviceType
    vendor: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=64)
    mgmt_ip: IPv4Str
    location_id: int
    status: DeviceStatus = "ONLINE"
    serial: str | None = Field(default=None, max_length=64)
    os_image: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None


class DeviceUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    hostname: str | None = Field(default=None, pattern=HOSTNAME_RE)
    type: DeviceType | None = None
    vendor: str | None = Field(default=None, min_length=1, max_length=64)
    model: str | None = Field(default=None, min_length=1, max_length=64)
    mgmt_ip: IPv4Str | None = None
    location_id: int | None = None
    status: DeviceStatus | None = None
    serial: str | None = Field(default=None, max_length=64)
    os_image: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] | None = None
    notes: str | None = None


class DeviceList(BaseModel):
    items: list[DeviceOut]
    page: int
    page_size: int
    total: int


# --- interfaces --------------------------------------------------------------


class InterfaceOut(BaseModel):
    id: int
    device_id: int
    name: str
    mac: str | None
    speed_mbps: int
    admin_status: str
    oper_status: str
    ip_address: str | None
    subnet_id: int | None
    vlan_id: int | None
    description: str | None
    updated_at: datetime


class InterfaceCreate(BaseModel):
    model_config = {"extra": "forbid"}

    device_id: int
    name: str = Field(min_length=1, max_length=64)
    mac: str | None = Field(default=None, pattern=MAC_RE)
    speed_mbps: int = Field(gt=0, le=100_000_000)
    admin_status: IfAdmin = "UP"
    oper_status: IfOper = "UP"
    ip_address: IPv4Str | None = None
    subnet_id: int | None = None
    vlan_id: int | None = None
    description: str | None = None


class InterfaceUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    name: str | None = Field(default=None, min_length=1, max_length=64)
    mac: str | None = Field(default=None, pattern=MAC_RE)
    speed_mbps: int | None = Field(default=None, gt=0, le=100_000_000)
    admin_status: IfAdmin | None = None
    oper_status: IfOper | None = None
    ip_address: IPv4Str | None = None
    subnet_id: int | None = None
    vlan_id: int | None = None
    description: str | None = None


class InterfaceList(BaseModel):
    items: list[InterfaceOut]
    page: int
    page_size: int
    total: int


# --- VLANs -------------------------------------------------------------------


class VlanOut(BaseModel):
    id: int
    vlan_id: int
    name: str
    location_id: int
    purpose: str | None


class VlanCreate(BaseModel):
    model_config = {"extra": "forbid"}

    vlan_id: int = Field(ge=1, le=4094)
    name: str = Field(min_length=1, max_length=64)
    location_id: int
    purpose: str | None = None


class VlanUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    name: str | None = Field(default=None, min_length=1, max_length=64)
    location_id: int | None = None
    purpose: str | None = None


class VlanList(BaseModel):
    items: list[VlanOut]
    page: int
    page_size: int
    total: int


# --- subnets -----------------------------------------------------------------


class SubnetOut(BaseModel):
    id: int
    cidr: str
    gateway_ip: str
    vlan_id: int | None
    location_id: int
    dhcp_enabled: bool
    description: str | None


class SubnetCreate(BaseModel):
    model_config = {"extra": "forbid"}

    cidr: CIDRStr
    gateway_ip: IPv4Str
    vlan_id: int | None = None
    location_id: int
    dhcp_enabled: bool = False
    description: str | None = None


class SubnetUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    gateway_ip: IPv4Str | None = None
    vlan_id: int | None = None
    location_id: int | None = None
    dhcp_enabled: bool | None = None
    description: str | None = None


class SubnetList(BaseModel):
    items: list[SubnetOut]
    page: int
    page_size: int
    total: int


# --- network links -----------------------------------------------------------


class LinkOut(BaseModel):
    id: int
    a_interface_id: int
    b_interface_id: int
    media: str
    speed_mbps: int
    status: str
    updated_at: datetime


class LinkCreate(BaseModel):
    model_config = {"extra": "forbid"}

    a_interface_id: int
    b_interface_id: int
    media: LinkMedia
    speed_mbps: int = Field(gt=0, le=100_000_000)
    status: LinkStatus = "UP"


class LinkUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    media: LinkMedia | None = None
    speed_mbps: int | None = Field(default=None, gt=0, le=100_000_000)
    status: LinkStatus | None = None


class LinkList(BaseModel):
    items: list[LinkOut]
    page: int
    page_size: int
    total: int


# --- topology graph -----------------------------------------------------------


class TopologyNodeData(BaseModel):
    hostname: str
    device_type: str
    status: str
    mgmt_ip: str
    vendor: str
    model: str
    location_id: int
    location_code: str
    interface_count: int


class TopologyNode(BaseModel):
    id: str  # stable: "d:<device id>"
    kind: Literal["device"] = "device"
    data: TopologyNodeData


class TopologyEdgeData(BaseModel):
    media: str
    speed_mbps: int
    status: str
    a_interface_id: int
    b_interface_id: int
    a_interface_name: str
    b_interface_name: str
    a_device_id: int
    b_device_id: int


class TopologyEdge(BaseModel):
    id: str  # stable: "l:<link id>"
    source: str  # "d:<device id>"
    target: str
    data: TopologyEdgeData


class TopologyVlan(BaseModel):
    id: int
    vlan_id: int
    name: str
    location_id: int
    purpose: str | None


class TopologySubnet(BaseModel):
    id: int
    cidr: str
    gateway_ip: str
    vlan_id: int | None
    location_id: int


class TopologyLocation(BaseModel):
    id: int
    code: str
    name: str
    type: str
    parent_id: int | None


class TopologySummary(BaseModel):
    nodes: int
    edges: int
    vlans: int
    subnets: int
    isolated_devices: int


class TopologyResponse(BaseModel):
    nodes: list[TopologyNode]
    edges: list[TopologyEdge]
    vlans: list[TopologyVlan]
    subnets: list[TopologySubnet]
    locations: list[TopologyLocation]
    summary: TopologySummary
