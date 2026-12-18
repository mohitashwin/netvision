"""Declarative seed data — the NETWORK_DESIGN.md lab, exactly as documented.

Deterministic: no randomness anywhere. Every natural key is stable, so the seed
can be re-run without creating duplicates (idempotent get-or-create in run_seed).
All devices are SIMULATED; device_metadata.synthetic is always true.
"""

from __future__ import annotations

# --- locations (site -> building/floor/rack hierarchy) ----------------------
LOCATIONS = [
    # (code, name, type, parent_code)
    ("HQ", "Bengaluru HQ", "SITE", None),
    ("HQ-BLR", "HQ Office", "BUILDING", "HQ"),
    ("HQ-FL2", "Floor 2", "FLOOR", "HQ-BLR"),
    ("HQ-IDF1", "IDF-1", "RACK", "HQ-BLR"),
    ("HQ-SRV", "Server Room", "RACK", "HQ-BLR"),
    ("HQ-DMZ", "DMZ Rack", "RACK", "HQ-BLR"),
    ("BR", "Pune Branch", "SITE", None),
    ("BR-PUN", "Branch Office", "BUILDING", "BR"),
    ("BR-FL1", "Floor 1", "FLOOR", "BR-PUN"),
    ("BR-IDF1", "IDF-1", "RACK", "BR-PUN"),
]

# --- VLANs: 9 at HQ + 4 at branch = 13 (unique per site, deviation #1) ------
VLANS = [
    # (vlan_id, name, site_code, purpose)
    (10, "MGMT", "HQ", "Network management and AP management"),
    (20, "IT", "HQ", "IT department workstations"),
    (30, "ENG", "HQ", "Engineering workstations"),
    (40, "FIN", "HQ", "Finance workstations and printer"),
    (50, "HRSALES", "HQ", "HR and Sales"),
    (60, "GUEST", "HQ", "Guest Wi-Fi, internet only"),
    (70, "VOICE", "HQ", "IP telephony"),
    (100, "SERVERS", "HQ", "Internal servers"),
    (200, "DMZ", "HQ", "Internet-facing servers"),
    (10, "MGMT", "BR", "Branch management"),
    (30, "ENG", "BR", "Remote engineering"),
    (50, "HRSALES", "BR", "Branch sales"),
    (60, "GUEST", "BR", "Branch guest Wi-Fi"),
]

# --- subnets: 9 HQ + 4 branch + 3 transit/loopback = 16 ---------------------
SUBNETS = [
    # (cidr, gateway, vlan_id or None, site_code, dhcp, description)
    ("10.10.0.0/26", "10.10.0.1", 10, "HQ", True, "HQ management"),
    ("10.10.0.64/26", "10.10.0.65", 20, "HQ", True, "HQ IT"),
    ("10.10.0.128/26", "10.10.0.129", 30, "HQ", True, "HQ engineering"),
    ("10.10.0.192/26", "10.10.0.193", 40, "HQ", True, "HQ finance"),
    ("10.10.1.0/26", "10.10.1.1", 50, "HQ", True, "HQ HR/Sales"),
    ("10.10.1.64/26", "10.10.1.65", 60, "HQ", True, "HQ guest Wi-Fi"),
    ("10.10.1.128/27", "10.10.1.129", 100, "HQ", False, "HQ server farm"),
    ("10.10.1.160/28", "10.10.1.161", 200, "HQ", False, "HQ DMZ"),
    ("10.10.1.192/27", "10.10.1.193", 70, "HQ", True, "HQ voice"),
    ("10.10.4.0/26", "10.10.4.1", 10, "BR", True, "Branch management"),
    ("10.10.4.64/26", "10.10.4.65", 30, "BR", True, "Branch engineering"),
    ("10.10.4.128/26", "10.10.4.129", 50, "BR", True, "Branch sales"),
    ("10.10.4.192/26", "10.10.4.193", 60, "BR", True, "Branch guest Wi-Fi"),
    ("10.10.255.0/30", "10.10.255.1", None, "HQ", False, "HQ-R1 <-> HQ-SW1 transit"),
    ("10.10.255.8/30", "10.10.255.9", None, "HQ", False, "HQ-R1 <-> BR-R1 WAN"),
    ("10.10.255.128/28", "10.10.255.129", None, "HQ", False, "Router loopbacks"),
]

# --- devices: exactly 27 (6 network + 7 servers + 14 endpoints) -------------
IOS = "IOS-XE 17.9 (simulated)"
UBUNTU = "Ubuntu 24.04 LTS (simulated)"
WINDOWS = "Windows 11 (simulated)"

DEVICES = [
    # (hostname, type, vendor, model, mgmt_ip, location, serial, os_image, notes)
    (
        "HQ-R1",
        "ROUTER",
        "Cisco",
        "ISR 4331",
        "10.10.255.129",
        "HQ-IDF1",
        "SIM-HQR1-001",
        IOS,
        "Edge router: NAT, OSPF area 0, WAN",
    ),
    (
        "HQ-SW1",
        "SWITCH",
        "Cisco",
        "Catalyst 9300",
        "10.10.0.1",
        "HQ-IDF1",
        "SIM-HQSW1-001",
        IOS,
        "L3 core switch, all SVI gateways",
    ),
    (
        "HQ-SW2",
        "SWITCH",
        "Cisco",
        "Catalyst 9200",
        "10.10.0.5",
        "HQ-FL2",
        "SIM-HQSW2-001",
        IOS,
        "Access switch, floor 2 endpoints",
    ),
    (
        "HQ-SW3",
        "SWITCH",
        "Cisco",
        "Catalyst 9200",
        "10.10.0.6",
        "HQ-SRV",
        "SIM-HQSW3-001",
        IOS,
        "Server and DMZ access switch",
    ),
    (
        "BR-R1",
        "ROUTER",
        "Cisco",
        "ISR 4321",
        "10.10.255.133",
        "BR-IDF1",
        "SIM-BRR1-001",
        IOS,
        "Branch router, router-on-a-stick, OSPF",
    ),
    (
        "BR-SW1",
        "SWITCH",
        "Cisco",
        "Catalyst 9200",
        "10.10.4.5",
        "BR-FL1",
        "SIM-BRSW1-001",
        IOS,
        "Branch access switch",
    ),
    (
        "SRV-DNS-01",
        "SERVER",
        "Generic",
        "x86 VM",
        "10.10.1.130",
        "HQ-SRV",
        None,
        UBUNTU,
        "Internal DNS, zone corp.netvision.lab",
    ),
    (
        "SRV-DHCP-01",
        "SERVER",
        "Generic",
        "x86 VM",
        "10.10.1.131",
        "HQ-SRV",
        None,
        UBUNTU,
        "All DHCP scopes",
    ),
    (
        "SRV-APP-01",
        "SERVER",
        "Generic",
        "x86 VM",
        "10.10.1.132",
        "HQ-SRV",
        None,
        UBUNTU,
        "Business application",
    ),
    ("SRV-DB-01", "SERVER", "Generic", "x86 VM", "10.10.1.133", "HQ-SRV", None, UBUNTU, "Database"),
    (
        "SRV-NMS-01",
        "SERVER",
        "Generic",
        "x86 VM",
        "10.10.1.134",
        "HQ-SRV",
        None,
        UBUNTU,
        "Monitoring collector (conceptual)",
    ),
    (
        "SRV-WEB-01",
        "SERVER",
        "Generic",
        "x86 VM",
        "10.10.1.162",
        "HQ-DMZ",
        None,
        UBUNTU,
        "Public website (DMZ)",
    ),
    (
        "SRV-MAIL-01",
        "SERVER",
        "Generic",
        "x86 VM",
        "10.10.1.163",
        "HQ-DMZ",
        None,
        UBUNTU,
        "Mail relay (DMZ)",
    ),
    ("IT-WS-01", "ENDPOINT", "Generic", "PC", "10.10.0.70", "HQ-FL2", None, WINDOWS, "VLAN 20"),
    (
        "AP-01",
        "ENDPOINT",
        "Generic",
        "Wireless AP",
        "10.10.0.7",
        "HQ-FL2",
        None,
        "AP firmware (simulated)",
        "Mgmt VLAN 10; guest SSID -> VLAN 60",
    ),
    ("ENG-WS-01", "ENDPOINT", "Generic", "PC", "10.10.0.140", "HQ-FL2", None, WINDOWS, "VLAN 30"),
    ("ENG-WS-02", "ENDPOINT", "Generic", "PC", "10.10.0.141", "HQ-FL2", None, WINDOWS, "VLAN 30"),
    ("ENG-WS-03", "ENDPOINT", "Generic", "PC", "10.10.0.142", "HQ-FL2", None, WINDOWS, "VLAN 30"),
    (
        "ENG-LT-01",
        "ENDPOINT",
        "Generic",
        "Laptop",
        "10.10.0.143",
        "HQ-FL2",
        None,
        WINDOWS,
        "VLAN 30",
    ),
    ("FIN-WS-01", "ENDPOINT", "Generic", "PC", "10.10.0.200", "HQ-FL2", None, WINDOWS, "VLAN 40"),
    ("FIN-WS-02", "ENDPOINT", "Generic", "PC", "10.10.0.201", "HQ-FL2", None, WINDOWS, "VLAN 40"),
    (
        "PRN-FIN-01",
        "ENDPOINT",
        "Generic",
        "Printer",
        "10.10.0.205",
        "HQ-FL2",
        None,
        "Printer firmware (simulated)",
        "VLAN 40",
    ),
    ("HR-WS-01", "ENDPOINT", "Generic", "PC", "10.10.1.10", "HQ-FL2", None, WINDOWS, "VLAN 50"),
    (
        "IP-PHONE-01",
        "ENDPOINT",
        "Generic",
        "IP Phone",
        "10.10.1.200",
        "HQ-FL2",
        None,
        "Phone firmware (simulated)",
        "VLAN 70 voice",
    ),
    (
        "BR-WS-01",
        "ENDPOINT",
        "Generic",
        "PC",
        "10.10.4.70",
        "BR-FL1",
        None,
        WINDOWS,
        "Branch VLAN 30",
    ),
    (
        "BR-WS-02",
        "ENDPOINT",
        "Generic",
        "PC",
        "10.10.4.71",
        "BR-FL1",
        None,
        WINDOWS,
        "Branch VLAN 30",
    ),
    (
        "BR-PRN-01",
        "ENDPOINT",
        "Generic",
        "Printer",
        "10.10.4.140",
        "BR-FL1",
        None,
        "Printer firmware (simulated)",
        "Branch VLAN 50",
    ),
]

# --- interfaces --------------------------------------------------------------
# (hostname, name, speed_mbps, ip or None, subnet_cidr or None, vlan_key or None,
#  admin, oper, description)
# vlan_key = (vlan_id, site_code) — resolves to the right site's VLAN row.
IFACES: list[tuple] = [
    # HQ-R1
    ("HQ-R1", "Gi0/0/0", 1000, None, None, None, "UP", "UP", "ISP handoff"),
    (
        "HQ-R1",
        "Gi0/0/1",
        1000,
        "10.10.255.1",
        "10.10.255.0/30",
        None,
        "UP",
        "UP",
        "Transit to HQ-SW1",
    ),
    ("HQ-R1", "Gi0/0/2", 100, "10.10.255.9", "10.10.255.8/30", None, "UP", "UP", "WAN to BR-R1"),
    (
        "HQ-R1",
        "lo0",
        100,
        "10.10.255.129",
        "10.10.255.128/28",
        None,
        "UP",
        "UP",
        "Loopback management",
    ),
    # HQ-SW1 (L3 core: trunks + every SVI gateway)
    (
        "HQ-SW1",
        "Gi1/0/24",
        1000,
        "10.10.255.2",
        "10.10.255.0/30",
        None,
        "UP",
        "UP",
        "Transit to HQ-R1",
    ),
    ("HQ-SW1", "Gi1/0/1", 1000, None, None, None, "UP", "UP", "Trunk to HQ-SW2"),
    ("HQ-SW1", "Gi1/0/2", 1000, None, None, None, "UP", "UP", "Trunk to HQ-SW3"),
    ("HQ-SW1", "Vlan10", 1000, "10.10.0.1", "10.10.0.0/26", (10, "HQ"), "UP", "UP", "SVI gateway"),
    (
        "HQ-SW1",
        "Vlan20",
        1000,
        "10.10.0.65",
        "10.10.0.64/26",
        (20, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    (
        "HQ-SW1",
        "Vlan30",
        1000,
        "10.10.0.129",
        "10.10.0.128/26",
        (30, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    (
        "HQ-SW1",
        "Vlan40",
        1000,
        "10.10.0.193",
        "10.10.0.192/26",
        (40, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    ("HQ-SW1", "Vlan50", 1000, "10.10.1.1", "10.10.1.0/26", (50, "HQ"), "UP", "UP", "SVI gateway"),
    (
        "HQ-SW1",
        "Vlan60",
        1000,
        "10.10.1.65",
        "10.10.1.64/26",
        (60, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    (
        "HQ-SW1",
        "Vlan100",
        1000,
        "10.10.1.129",
        "10.10.1.128/27",
        (100, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    (
        "HQ-SW1",
        "Vlan200",
        1000,
        "10.10.1.161",
        "10.10.1.160/28",
        (200, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    (
        "HQ-SW1",
        "Vlan70",
        1000,
        "10.10.1.193",
        "10.10.1.192/27",
        (70, "HQ"),
        "UP",
        "UP",
        "SVI gateway",
    ),
    # HQ-SW2 / HQ-SW3
    ("HQ-SW2", "Gi0/24", 1000, None, None, None, "UP", "UP", "Trunk to HQ-SW1"),
    (
        "HQ-SW2",
        "Vlan10",
        1000,
        "10.10.0.5",
        "10.10.0.0/26",
        (10, "HQ"),
        "UP",
        "UP",
        "SVI management",
    ),
    ("HQ-SW3", "Gi0/24", 1000, None, None, None, "UP", "UP", "Trunk to HQ-SW1"),
    (
        "HQ-SW3",
        "Vlan10",
        1000,
        "10.10.0.6",
        "10.10.0.0/26",
        (10, "HQ"),
        "UP",
        "UP",
        "SVI management",
    ),
    # BR-R1 (router-on-a-stick subinterfaces + WAN + loopback)
    ("BR-R1", "Gi0/0", 100, "10.10.255.10", "10.10.255.8/30", None, "UP", "UP", "WAN to HQ-R1"),
    ("BR-R1", "Gi0/1", 1000, None, None, None, "UP", "UP", "Trunk to BR-SW1"),
    (
        "BR-R1",
        "Gi0/0.10",
        1000,
        "10.10.4.1",
        "10.10.4.0/26",
        (10, "BR"),
        "UP",
        "UP",
        "Subif gateway",
    ),
    (
        "BR-R1",
        "Gi0/0.30",
        1000,
        "10.10.4.65",
        "10.10.4.64/26",
        (30, "BR"),
        "UP",
        "UP",
        "Subif gateway",
    ),
    (
        "BR-R1",
        "Gi0/0.50",
        1000,
        "10.10.4.129",
        "10.10.4.128/26",
        (50, "BR"),
        "UP",
        "UP",
        "Subif gateway",
    ),
    (
        "BR-R1",
        "Gi0/0.60",
        1000,
        "10.10.4.193",
        "10.10.4.192/26",
        (60, "BR"),
        "UP",
        "UP",
        "Subif gateway",
    ),
    (
        "BR-R1",
        "lo0",
        100,
        "10.10.255.133",
        "10.10.255.128/28",
        None,
        "UP",
        "UP",
        "Loopback management",
    ),
    # BR-SW1
    ("BR-SW1", "Gi0/1", 1000, None, None, None, "UP", "UP", "Trunk to BR-R1"),
    (
        "BR-SW1",
        "Vlan10",
        1000,
        "10.10.4.5",
        "10.10.4.0/26",
        (10, "BR"),
        "UP",
        "UP",
        "SVI management",
    ),
]

# Single-NIC devices: (hostname, ip, subnet_cidr, vlan_key)
_ENDPOINT_NICS = [
    ("SRV-DNS-01", "10.10.1.130", "10.10.1.128/27", (100, "HQ")),
    ("SRV-DHCP-01", "10.10.1.131", "10.10.1.128/27", (100, "HQ")),
    ("SRV-APP-01", "10.10.1.132", "10.10.1.128/27", (100, "HQ")),
    ("SRV-DB-01", "10.10.1.133", "10.10.1.128/27", (100, "HQ")),
    ("SRV-NMS-01", "10.10.1.134", "10.10.1.128/27", (100, "HQ")),
    ("SRV-WEB-01", "10.10.1.162", "10.10.1.160/28", (200, "HQ")),
    ("SRV-MAIL-01", "10.10.1.163", "10.10.1.160/28", (200, "HQ")),
    ("IT-WS-01", "10.10.0.70", "10.10.0.64/26", (20, "HQ")),
    ("AP-01", "10.10.0.7", "10.10.0.0/26", (10, "HQ")),
    ("ENG-WS-01", "10.10.0.140", "10.10.0.128/26", (30, "HQ")),
    ("ENG-WS-02", "10.10.0.141", "10.10.0.128/26", (30, "HQ")),
    ("ENG-WS-03", "10.10.0.142", "10.10.0.128/26", (30, "HQ")),
    ("ENG-LT-01", "10.10.0.143", "10.10.0.128/26", (30, "HQ")),
    ("FIN-WS-01", "10.10.0.200", "10.10.0.192/26", (40, "HQ")),
    ("FIN-WS-02", "10.10.0.201", "10.10.0.192/26", (40, "HQ")),
    ("PRN-FIN-01", "10.10.0.205", "10.10.0.192/26", (40, "HQ")),
    ("HR-WS-01", "10.10.1.10", "10.10.1.0/26", (50, "HQ")),
    ("IP-PHONE-01", "10.10.1.200", "10.10.1.192/27", (70, "HQ")),
    ("BR-WS-01", "10.10.4.70", "10.10.4.64/26", (30, "BR")),
    ("BR-WS-02", "10.10.4.71", "10.10.4.64/26", (30, "BR")),
    ("BR-PRN-01", "10.10.4.140", "10.10.4.128/26", (50, "BR")),
]
IFACES.extend(
    (host, "eth0", 1000, ip, cidr, vk, "UP", "UP", "Access NIC")
    for host, ip, cidr, vk in _ENDPOINT_NICS
)

# --- access ports + endpoint links (Phase 4 topology completion) ------------
# Every endpoint physically lands on an access port of its floor/server/branch
# switch (NETWORK_DESIGN §2). Access ports are pure L2 switchports: no IP
# address, VLAN association only, uniform 1 GbE (documented lab choice).
# Justified additions — without them 21 of 27 devices are isolated nodes.
# (switch_host, port_name, endpoint_host, vlan_key)
ACCESS_PORTS: list[tuple[str, str, str, tuple[int, str]]] = [
    # HQ-SW2 — floor 2 access (11 endpoints)
    ("HQ-SW2", "Gi0/1", "IT-WS-01", (20, "HQ")),
    ("HQ-SW2", "Gi0/2", "AP-01", (10, "HQ")),
    ("HQ-SW2", "Gi0/3", "ENG-WS-01", (30, "HQ")),
    ("HQ-SW2", "Gi0/4", "ENG-WS-02", (30, "HQ")),
    ("HQ-SW2", "Gi0/5", "ENG-WS-03", (30, "HQ")),
    ("HQ-SW2", "Gi0/6", "ENG-LT-01", (30, "HQ")),
    ("HQ-SW2", "Gi0/7", "FIN-WS-01", (40, "HQ")),
    ("HQ-SW2", "Gi0/8", "FIN-WS-02", (40, "HQ")),
    ("HQ-SW2", "Gi0/9", "PRN-FIN-01", (40, "HQ")),
    ("HQ-SW2", "Gi0/10", "HR-WS-01", (50, "HQ")),
    ("HQ-SW2", "Gi0/11", "IP-PHONE-01", (70, "HQ")),
    # HQ-SW3 — server room + DMZ (7 servers)
    ("HQ-SW3", "Gi0/1", "SRV-DNS-01", (100, "HQ")),
    ("HQ-SW3", "Gi0/2", "SRV-DHCP-01", (100, "HQ")),
    ("HQ-SW3", "Gi0/3", "SRV-APP-01", (100, "HQ")),
    ("HQ-SW3", "Gi0/4", "SRV-DB-01", (100, "HQ")),
    ("HQ-SW3", "Gi0/5", "SRV-NMS-01", (100, "HQ")),
    ("HQ-SW3", "Gi0/6", "SRV-WEB-01", (200, "HQ")),
    ("HQ-SW3", "Gi0/7", "SRV-MAIL-01", (200, "HQ")),
    # BR-SW1 — branch access (3 endpoints; Gi0/1 is the trunk to BR-R1)
    ("BR-SW1", "Gi0/2", "BR-WS-01", (30, "BR")),
    ("BR-SW1", "Gi0/3", "BR-WS-02", (30, "BR")),
    ("BR-SW1", "Gi0/4", "BR-PRN-01", (50, "BR")),
]

IFACES.extend(
    (switch, port, 1000, None, None, vk, "UP", "UP", "Access port")
    for switch, port, _endpoint, vk in ACCESS_PORTS
)

# --- network links: 5 infrastructure + 21 access = 26 -----------------------
# (a_host, a_if, b_host, b_if, media, speed, status)
LINKS = [
    ("HQ-R1", "Gi0/0/1", "HQ-SW1", "Gi1/0/24", "COPPER", 1000, "UP"),
    ("HQ-R1", "Gi0/0/2", "BR-R1", "Gi0/0", "SERIAL", 100, "UP"),
    ("HQ-SW1", "Gi1/0/1", "HQ-SW2", "Gi0/24", "COPPER", 1000, "UP"),
    ("HQ-SW1", "Gi1/0/2", "HQ-SW3", "Gi0/24", "COPPER", 1000, "UP"),
    ("BR-R1", "Gi0/1", "BR-SW1", "Gi0/1", "COPPER", 1000, "UP"),
]

LINKS.extend(
    (endpoint, "eth0", switch, port, "COPPER", 1000, "UP")
    for switch, port, endpoint, _vk in ACCESS_PORTS
)

# --- simulation scenario definitions (FR-N4 / NETWORK_DESIGN §9) ------------
# (name, type, params, seed)
SCENARIOS = [
    (
        "S1 link failure HQ-SW1-HQ-SW2",
        "LINK_FAILURE",
        {"target_link": "HQ-SW1:Gi1/0/1<->HQ-SW2:Gi0/24", "affects": "access-VLANs-behind-SW2"},
        1001,
    ),
    (
        "S2 degraded CPU SRV-DB-01",
        "DEGRADED_CPU",
        {"target_device": "SRV-DB-01", "cpu_range": [75, 95], "duration_minutes": 10},
        1002,
    ),
    (
        "S3 WAN latency spike",
        "LATENCY_SPIKE",
        {"target_path": "HQ-R1<->BR-R1", "latency_range_ms": [250, 600]},
        1003,
    ),
    (
        "S4 packet loss HQ-SW1-HQ-SW3",
        "PACKET_LOSS",
        {"target_link": "HQ-SW1:Gi1/0/2<->HQ-SW3:Gi0/24", "loss_range_percent": [6, 12]},
        1004,
    ),
    (
        "S5 device offline BR-R1",
        "LINK_FAILURE",
        {"target_device": "BR-R1", "affects": "branch-subtree"},
        1005,
    ),
    (
        "S6 recovery to baseline",
        "RECOVERY",
        {"restores": ["S1", "S2", "S3", "S4", "S5"], "hold_seconds": 300},
        1006,
    ),
]

ROLES = [
    ("ADMIN", "Full control: users, rules, inventory, audit"),
    ("NETWORK_OPERATOR", "NOC work: inventory edits, alert ack/resolve, scenarios"),
    ("VIEWER", "Read-only dashboards, topology, inventory, alerts"),
]

# Expected counts — asserted by the seed validator (NETWORK_DESIGN §3/§4/§5).
EXPECTED_COUNTS = {
    "roles": 3,
    "locations": 10,
    "vlans": 13,
    "subnets": 16,
    "devices": 27,
    "interfaces": 71,
    "network_links": 26,
    "simulation_scenarios": 6,
}
