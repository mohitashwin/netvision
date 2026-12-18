"""IPv4 / hierarchy validation helpers for the inventory API (stdlib only)."""

from __future__ import annotations

import ipaddress

from app.core.errors import APIError


def parse_ipv4(value: str) -> ipaddress.IPv4Address:
    """Parse a strict IPv4 address (raises ValueError for the caller/Pydantic)."""
    return ipaddress.IPv4Address(value)


def parse_cidr(value: str, *, strict: bool = True) -> ipaddress.IPv4Network:
    """Parse CIDR notation; strict rejects host bits (10.10.0.5/24)."""
    return ipaddress.IPv4Network(value, strict=strict)


def ip_in_subnet(ip: str, cidr: str) -> bool:
    return ipaddress.ip_address(ip) in ipaddress.ip_network(cidr)


def subnet_relation(a: ipaddress.IPv4Network, b: ipaddress.IPv4Network) -> str:
    """'disjoint' | 'equal' | 'a_contains_b' | 'b_contains_a' (CIDRs never
    partially overlap — they nest or are disjoint)."""
    if a == b:
        return "equal"
    if a.supernet_of(b):
        return "a_contains_b"
    if b.supernet_of(a):
        return "b_contains_a"
    return "disjoint"


def require(condition: bool, code: str, message: str, status: int = 409) -> None:
    if not condition:
        raise APIError(status, code, message)
