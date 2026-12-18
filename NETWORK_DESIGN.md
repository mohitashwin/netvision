# NetVision — Network Design (Educational Enterprise Topology)

**Phase:** 4 · **Status:** Live — matches seeded database inventory · **Date:** 2026-12-18
**Nature:** Synthetic / educational design. No real devices are contacted by NetVision.
**Source of truth:** every table below is generated from / verified against the seeded
PostgreSQL inventory (27 devices · 71 interfaces · 26 links · 13 VLANs · 16 subnets ·
10 locations). If the database and this document disagree, the database wins and this
document must be corrected.

---

## 1. Design overview

A two-site enterprise network in the style of a CCNA/CCNP lab, sized for a mid-size
organisation and for a monitoring platform to make interesting:

- **HQ — Bengaluru**: L3 core switch performing inter-VLAN routing, edge router for WAN
  and internet, access switches per floor, server room, DMZ.
- **Branch — Pune**: single router (router-on-a-stick) + access switch.
- **WAN**: point-to-point serial link between HQ edge router and branch router (OSPF area 0).
- **Internet**: simulated ISP cloud behind NAT (PAT) on the HQ edge router.

Every address below is RFC1918 private space (`10.10.0.0/16` corporate block).
The design is the single source of truth for seed data (DATABASE_DESIGN §8).

## 2. Topology diagram

Edge/trunk links are drawn with the exact interface names and media stored in
`network_links` (C = COPPER, S = SERIAL):

```mermaid
flowchart TB
    ISP[[ISP Cloud - simulated]]

    subgraph HQ["HQ Bengaluru"]
        R1["HQ-R1<br/>edge router — 4 ifaces"]
        SW1["HQ-SW1<br/>L3 core switch<br/>SVIs = gateways — 12 ifaces"]
        SW2["HQ-SW2<br/>access switch FL2 — 13 ifaces"]
        SW3["HQ-SW3<br/>access switch server/DMZ — 9 ifaces"]
        R1 ---|"Gi0/0/0"| ISP
        R1 ---|"Gi0/0/1 ↔ Gi1/0/24<br/>1000 Mb/s C"| SW1
        SW1 ---|"Gi1/0/1 ↔ Gi0/24<br/>1000 Mb/s C"| SW2
        SW1 ---|"Gi1/0/2 ↔ Gi0/24<br/>1000 Mb/s C"| SW3

        subgraph VLAN20["VLAN 20 IT"]
            ITWS["IT-WS-01"]
            AP["AP-01 (VLAN 10)"]
        end
        subgraph VLAN30["VLAN 30 Engineering"]
            E1["ENG-WS-01..03"]
            E2["ENG-LT-01"]
        end
        subgraph VLAN40["VLAN 40 Finance"]
            F1["FIN-WS-01..02"]
            P1["PRN-FIN-01"]
        end
        subgraph VLAN50["VLAN 50 HR/Sales"]
            H1["HR-WS-01"]
        end
        subgraph VLAN70["VLAN 70 Voice"]
            PH["IP-PHONE-01"]
        end
        subgraph VLAN100["VLAN 100 Servers"]
            D1["SRV-DNS-01"]
            D2["SRV-DHCP-01"]
            D3["SRV-APP-01"]
            D4["SRV-DB-01"]
            D5["SRV-NMS-01"]
        end
        subgraph VLAN200["VLAN 200 DMZ"]
            W1["SRV-WEB-01"]
            M1["SRV-MAIL-01"]
        end
        SW2 --- VLAN20
        SW2 --- VLAN30
        SW2 --- VLAN40
        SW2 --- VLAN50
        SW2 --- VLAN70
        SW3 --- VLAN100
        SW3 --- VLAN200
    end

    subgraph BR["Branch Pune"]
        BR1["BR-R1<br/>branch router — 7 ifaces"]
        BRS["BR-SW1<br/>access switch — 5 ifaces"]
        BR1 ---|"Gi0/1 ↔ Gi0/1<br/>1000 Mb/s C"| BRS
        BRS --- BEND["BR-WS-01..02 (VLAN 30)<br/>BR-PRN-01 (VLAN 50)"]
    end

    R1 ---|"Gi0/0/2 ↔ Gi0/0<br/>100 Mb/s S — 10.10.255.8/30<br/>OSPF area 0"| BR1
```

## 3. Location hierarchy (10 rows in `locations`)

Type ladder: `SITE → BUILDING → FLOOR/RACK` (enforced by the API: a child's `type`
must be the next level down; parents must exist).

```mermaid
flowchart LR
    HQ["HQ<br/>SITE"] --> HQB["HQ-BLR<br/>BUILDING"]
    HQB --> HQF2["HQ-FL2<br/>FLOOR"]
    HQB --> HQI1["HQ-IDF1<br/>RACK"]
    HQB --> HQSR["HQ-SRV<br/>RACK"]
    HQB --> HQDZ["HQ-DMZ<br/>RACK"]
    BR["BR<br/>SITE"] --> BRB["BR-PUN<br/>BUILDING"]
    BRB --> BRF1["BR-FL1<br/>FLOOR"]
    BRB --> BRI1["BR-IDF1<br/>RACK"]
```

Devices sit at: HQ-IDF1 = HQ-R1, HQ-SW1 · HQ-FL2 = HQ-SW2 + all HQ endpoints ·
HQ-SRV = HQ-SW3 + internal servers · HQ-DMZ = DMZ servers · BR-FL1 = BR-WS/PRN ·
BR-IDF1 = BR-R1, BR-SW1.

## 4. Device inventory (27 rows in `devices`)

| Hostname | Type | Vendor / model (simulated) | Management IP | Location | Notes |
|---|---|---|---|---|---|
| HQ-R1 | ROUTER | Cisco ISR 4331 | 10.10.255.129 (lo0) | HQ-IDF1 | Edge: NAT, OSPF, WAN |
| HQ-SW1 | SWITCH | Cisco Catalyst 9300 | 10.10.0.1 (SVI10) | HQ-IDF1 | L3 core, all SVI gateways |
| HQ-SW2 | SWITCH | Cisco Catalyst 9200 | 10.10.0.5 (SVI10) | HQ-FL2 | Access, floors 1–2 endpoints |
| HQ-SW3 | SWITCH | Cisco Catalyst 9200 | 10.10.0.6 (SVI10) | HQ-SRV | Server/DMZ access |
| BR-R1 | ROUTER | Cisco ISR 4321 | 10.10.255.133 (lo0) | BR-IDF1 | Router-on-a-stick, OSPF |
| BR-SW1 | SWITCH | Cisco Catalyst 9200 | 10.10.4.5 (SVI10) | BR-IDF1 | Branch access |
| SRV-DNS-01 | SERVER | x86 VM (simulated) | 10.10.1.130 | HQ-SRV | Internal DNS `corp.netvision.lab` |
| SRV-DHCP-01 | SERVER | x86 VM | 10.10.1.131 | HQ-SRV | All DHCP scopes |
| SRV-APP-01 | SERVER | x86 VM | 10.10.1.132 | HQ-SRV | Business app |
| SRV-DB-01 | SERVER | x86 VM | 10.10.1.133 | HQ-SRV | Database |
| SRV-NMS-01 | SERVER | x86 VM | 10.10.1.134 | HQ-SRV | Monitoring collector (conceptual) |
| SRV-WEB-01 | SERVER | x86 VM | 10.10.1.162 | HQ-DMZ | Public website |
| SRV-MAIL-01 | SERVER | x86 VM | 10.10.1.163 | HQ-DMZ | Mail relay |
| IT-WS-01 | ENDPOINT | PC | 10.10.0.70 (static) | HQ-FL2 | VLAN 20 |
| AP-01 | ENDPOINT | Wireless AP | 10.10.0.7 (static) | HQ-FL2 | Mgmt VLAN 10, broadcasts guest SSID → VLAN 60 |
| ENG-WS-01/02/03 | ENDPOINT | PC ×3 | 10.10.0.140–.142 | HQ-FL2 | VLAN 30 |
| ENG-LT-01 | ENDPOINT | Laptop | 10.10.0.143 | HQ-FL2 | VLAN 30 |
| FIN-WS-01/02 | ENDPOINT | PC ×2 | 10.10.0.200–.201 | HQ-FL2 | VLAN 40 |
| PRN-FIN-01 | ENDPOINT | Printer | 10.10.0.205 | HQ-FL2 | VLAN 40 |
| HR-WS-01 | ENDPOINT | PC | 10.10.1.10 | HQ-FL2 | VLAN 50 |
| IP-PHONE-01 | ENDPOINT | IP phone | 10.10.1.200 | HQ-FL2 | VLAN 70 voice |
| BR-WS-01/02 | ENDPOINT | PC ×2 | 10.10.4.70–.71 | BR-FL1 | Branch VLAN 30 |
| BR-PRN-01 | ENDPOINT | Printer | 10.10.4.140 | BR-FL1 | Branch VLAN 50 |

**Totals:** 27 devices · 6 network devices · 7 servers · 14 endpoints · **71 interfaces** ·
**26 links** · 13 VLANs · 16 subnets (12 access + 3 transit + 1 loopback block).

## 5. Interface inventory (71 rows in `interfaces`)

Per-device interface counts (the API's `/devices/{id}/interfaces` reflects these):

| Device | Interfaces | VLAN-tagged | IP-addressed | Role summary |
|---|---|---|---|---|
| HQ-R1 | 4 | 0 | 3 | Gi0/0/0 WAN, Gi0/0/1 transit, Gi0/0/2 serial, lo0 |
| HQ-SW1 | 12 | 9 | 10 | SVI gateways (9 VLANs) + uplinks + transit |
| HQ-SW2 | 13 | 12 | 1 | 11 access ports + trunk to SW1 + SVI |
| HQ-SW3 | 9 | 8 | 1 | 7 server access ports + trunk + SVI |
| BR-R1 | 7 | 4 | 6 | subinterfaces (RoSt) + WAN + lo0 |
| BR-SW1 | 5 | 4 | 1 | 3 access ports + trunk + SVI |
| Servers (7) | 7 | 7 | 7 | one eth0 each, statically addressed |
| Endpoints (14) | 14 | 14 | 14 | one eth0 each, statically addressed |
| **Total** | **71** | — | — | all `admin=UP`, `oper=UP` in seed |

Access-port assignments (endpoint eth0 → switch port, from `interfaces.vlan_id`):

| Endpoint | Switch port | VLAN | IP |
|---|---|---|---|
| IT-WS-01 | HQ-SW2 Gi0/1 | 20 IT | 10.10.0.70 |
| AP-01 | HQ-SW2 Gi0/2 | 10 MGMT | 10.10.0.7 |
| ENG-WS-01/02/03 | HQ-SW2 Gi0/3–Gi0/5 | 30 ENG | 10.10.0.140–.142 |
| ENG-LT-01 | HQ-SW2 Gi0/6 | 30 ENG | 10.10.0.143 |
| FIN-WS-01/02 | HQ-SW2 Gi0/7–Gi0/8 | 40 FIN | 10.10.0.200–.201 |
| PRN-FIN-01 | HQ-SW2 Gi0/9 | 40 FIN | 10.10.0.205 |
| HR-WS-01 | HQ-SW2 Gi0/10 | 50 HRSALES | 10.10.1.10 |
| IP-PHONE-01 | HQ-SW2 Gi0/11 | 70 VOICE | 10.10.1.200 |
| SRV-DNS-01 | HQ-SW3 Gi0/1 | 100 SERVERS | 10.10.1.130 |
| SRV-DHCP-01 | HQ-SW3 Gi0/2 | 100 SERVERS | 10.10.1.131 |
| SRV-APP-01 | HQ-SW3 Gi0/3 | 100 SERVERS | 10.10.1.132 |
| SRV-DB-01 | HQ-SW3 Gi0/4 | 100 SERVERS | 10.10.1.133 |
| SRV-NMS-01 | HQ-SW3 Gi0/5 | 100 SERVERS | 10.10.1.134 |
| SRV-WEB-01 | HQ-SW3 Gi0/6 | 200 DMZ | 10.10.1.162 |
| SRV-MAIL-01 | HQ-SW3 Gi0/7 | 200 DMZ | 10.10.1.163 |
| BR-WS-01/02 | BR-SW1 Gi0/2–Gi0/3 | 30 ENG | 10.10.4.70–.71 |
| BR-PRN-01 | BR-SW1 Gi0/4 | 50 HRSALES | 10.10.4.140 |

## 6. Link inventory (26 rows in `network_links`)

Canonical storage: `a_interface_id < b_interface_id` (DB CHECK), `media`,
`speed_mbps`, `status` (all `UP` in seed). Endpoints are immutable after create.

| # | A device · port | B device · port | Media | Speed | Status |
|---|---|---|---|---|---|
| 1 | HQ-R1 Gi0/0/1 | HQ-SW1 Gi1/0/24 | COPPER | 1000 | UP |
| 2 | HQ-R1 Gi0/0/2 | BR-R1 Gi0/0 | SERIAL | 100 | UP |
| 3 | HQ-SW1 Gi1/0/1 | HQ-SW2 Gi0/24 | COPPER | 1000 | UP |
| 4 | HQ-SW1 Gi1/0/2 | HQ-SW3 Gi0/24 | COPPER | 1000 | UP |
| 5 | BR-R1 Gi0/1 | BR-SW1 Gi0/1 | COPPER | 1000 | UP |
| 6 | IT-WS-01 eth0 | HQ-SW2 Gi0/1 | COPPER | 1000 | UP |
| 7 | AP-01 eth0 | HQ-SW2 Gi0/2 | COPPER | 1000 | UP |
| 8 | ENG-WS-01 eth0 | HQ-SW2 Gi0/3 | COPPER | 1000 | UP |
| 9 | ENG-WS-02 eth0 | HQ-SW2 Gi0/4 | COPPER | 1000 | UP |
| 10 | ENG-WS-03 eth0 | HQ-SW2 Gi0/5 | COPPER | 1000 | UP |
| 11 | ENG-LT-01 eth0 | HQ-SW2 Gi0/6 | COPPER | 1000 | UP |
| 12 | FIN-WS-01 eth0 | HQ-SW2 Gi0/7 | COPPER | 1000 | UP |
| 13 | FIN-WS-02 eth0 | HQ-SW2 Gi0/8 | COPPER | 1000 | UP |
| 14 | PRN-FIN-01 eth0 | HQ-SW2 Gi0/9 | COPPER | 1000 | UP |
| 15 | HR-WS-01 eth0 | HQ-SW2 Gi0/10 | COPPER | 1000 | UP |
| 16 | IP-PHONE-01 eth0 | HQ-SW2 Gi0/11 | COPPER | 1000 | UP |
| 17 | SRV-DNS-01 eth0 | HQ-SW3 Gi0/1 | COPPER | 1000 | UP |
| 18 | SRV-DHCP-01 eth0 | HQ-SW3 Gi0/2 | COPPER | 1000 | UP |
| 19 | SRV-APP-01 eth0 | HQ-SW3 Gi0/3 | COPPER | 1000 | UP |
| 20 | SRV-DB-01 eth0 | HQ-SW3 Gi0/4 | COPPER | 1000 | UP |
| 21 | SRV-NMS-01 eth0 | HQ-SW3 Gi0/5 | COPPER | 1000 | UP |
| 22 | SRV-WEB-01 eth0 | HQ-SW3 Gi0/6 | COPPER | 1000 | UP |
| 23 | SRV-MAIL-01 eth0 | HQ-SW3 Gi0/7 | COPPER | 1000 | UP |
| 24 | BR-WS-01 eth0 | BR-SW1 Gi0/2 | COPPER | 1000 | UP |
| 25 | BR-WS-02 eth0 | BR-SW1 Gi0/3 | COPPER | 1000 | UP |
| 26 | BR-PRN-01 eth0 | BR-SW1 Gi0/4 | COPPER | 1000 | UP |

Composition: 5 infrastructure links (core/distribution/WAN) + 21 access links
(11 HQ-SW2 · 7 HQ-SW3 · 3 BR-SW1). Every link endpoint is a unique interface
(`INTERFACE_ALREADY_LINKED` enforced).

## 7. VLAN design (13 rows in `vlans`)

| VLAN | Name | Site | Purpose | Gateway | DHCP? |
|---|---|---|---|---|---|
| 10 | MGMT | HQ | Network management, AP management, jump access | 10.10.0.1 | partial |
| 20 | IT | HQ | IT department workstations | 10.10.0.65 | yes |
| 30 | ENG | HQ | Engineering workstations | 10.10.0.129 | yes |
| 40 | FIN | HQ | Finance workstations + printer | 10.10.0.193 | yes |
| 50 | HRSALES | HQ | HR & Sales | 10.10.1.1 | yes |
| 60 | GUEST | HQ | Guest Wi-Fi (internet-only) | 10.10.1.65 | yes |
| 70 | VOICE | HQ | IP telephony | 10.10.1.193 | yes |
| 100 | SERVERS | HQ | Internal servers | 10.10.1.129 | no (static) |
| 200 | DMZ | HQ | Internet-facing servers | 10.10.1.161 | no (static) |
| 10 | MGMT | Branch | Branch management | 10.10.4.1 | partial |
| 30 | ENG | Branch | Remote engineering | 10.10.4.65 | yes |
| 50 | HRSALES | Branch | Branch sales | 10.10.4.129 | yes |
| 60 | GUEST | Branch | Branch guest Wi-Fi | 10.10.4.193 | yes |

VLAN IDs repeat across sites but rows are distinct (`location_id` scopes them);
the API rejects the same VLAN id inside one location (`VLAN_CONFLICT`), rejects
subnets whose VLAN belongs to a different site (`VLAN_LOCATION_MISMATCH`), and
refuses to delete a VLAN still referenced by subnets or interfaces
(`VLAN_IN_USE`).

Design notes:

- VLAN 1 is left unused as the native VLAN on all trunks (security best practice);
  native VLAN is `VLAN 999` unnumbered on trunks with `native vlan 999` — documented as
  a hardening item (lab uses no untagged traffic).
- Departments are separated by VLAN so broadcast domains stay small and security policy
  (ACLs on the L3 core) can be applied per department.
- Voice (70) is separate from data so QoS marking (`EF`/`AF31`) can be demonstrated.

## 8. IP addressing table (16 rows in `subnets`)

### 8.1 HQ subnets (VLSM inside 10.10.0.0/22)

| Subnet | VLAN | Network | Broadcast | Gateway | Usable hosts | Assignments | DHCP pool |
|---|---|---|---|---|---|---|---|
| 10.10.0.0/26 | 10 MGMT | 10.10.0.0 | 10.10.0.63 | 10.10.0.1 | .1–.62 | .1 SW1, .5 SW2, .6 SW3, .7 AP-01 | .20–.62 |
| 10.10.0.64/26 | 20 IT | 10.10.0.64 | 10.10.0.127 | 10.10.0.65 | .65–.126 | .70 IT-WS-01 | .80–.126 |
| 10.10.0.128/26 | 30 ENG | 10.10.0.128 | 10.10.0.191 | 10.10.0.129 | .129–.190 | .140–.143 ENG devices | .150–.190 |
| 10.10.0.192/26 | 40 FIN | 10.10.0.192 | 10.10.0.255 | 10.10.0.193 | .193–.254 | .200/.201 FIN, .205 PRN | .210–.254 |
| 10.10.1.0/26 | 50 HRSALES | 10.10.1.0 | 10.10.1.63 | 10.10.1.1 | .1–.62 | .10 HR-WS-01 | .20–.62 |
| 10.10.1.64/26 | 60 GUEST | 10.10.1.64 | 10.10.1.127 | 10.10.1.65 | .65–.126 | — | .66–.126 |
| 10.10.1.128/27 | 100 SERVERS | 10.10.1.128 | 10.10.1.159 | 10.10.1.129 | .129–.158 | .130 DNS, .131 DHCP, .132 APP, .133 DB, .134 NMS | none |
| 10.10.1.160/28 | 200 DMZ | 10.10.1.160 | 10.10.1.175 | 10.10.1.161 | .161–.174 | .162 WEB, .163 MAIL | none |
| 10.10.1.192/27 | 70 VOICE | 10.10.1.192 | 10.10.1.223 | 10.10.1.193 | .193–.222 | .200 IP-PHONE-01 | .201–.222 |

### 8.2 Branch subnets (10.10.4.0/24)

| Subnet | VLAN | Network | Gateway | Usable hosts | DHCP pool |
|---|---|---|---|---|---|
| 10.10.4.0/26 | 10 MGMT | 10.10.4.0 | 10.10.4.1 | .1–.62 (.5 = BR-SW1) | .20–.62 |
| 10.10.4.64/26 | 30 ENG | 10.10.4.64 | 10.10.4.65 | .65–.126 (.70/.71 = BR-WS) | .80–.126 |
| 10.10.4.128/26 | 50 HRSALES | 10.10.4.128 | 10.10.4.129 | .129–.190 (.140 = BR-PRN) | .150–.190 |
| 10.10.4.192/26 | 60 GUEST | 10.10.4.192 | 10.10.4.193 | .193–.254 | .194–.254 |

### 8.3 Transit and device-management blocks (VLAN-less)

| Block | Purpose | Members |
|---|---|---|
| 10.10.255.0/30 | HQ-R1 ↔ HQ-SW1 routed link | .1 = HQ-R1 Gi0/0/1, .2 = HQ-SW1 Gi1/0/24 |
| 10.10.255.8/30 | HQ-R1 ↔ BR-R1 WAN | .9 = HQ-R1 Gi0/0/2, .10 = BR-R1 Gi0/0 |
| 10.10.255.128/28 | Router loopbacks (reserved) | .129 = HQ-R1 lo0, .133 = BR-R1 lo0, .130–.132/.134–.142 spare |

API-enforced rules: canonical CIDR only (host bits rejected with
`VALIDATION_ERROR`), gateway inside its own subnet (`GATEWAY_OUTSIDE_SUBNET`),
unique CIDR (`SUBNET_CONFLICT`), nesting allowed only when at most one side is
VLAN-mapped (`SUBNET_OVERLAP`), interface IPs must fall inside their subnet
(`IP_OUTSIDE_SUBNET`) and be unique (`IP_IN_USE`), and a subnet in use by
interfaces cannot be deleted (`SUBNET_IN_USE`).

## 9. Subnetting explanation (interview version)

1. **Start from need, not habit.** Engineering (30 people max) needs ~60 addresses →
   `/26` (64 addresses, 62 usable). A `/25` would waste 64 addresses; a `/27` would
   only allow 30 hosts — too tight as the team grows.
2. **VLSM (variable-length subnet masking):** different subnets get different mask sizes
   by role: `/26` access, `/27` servers (5 servers, 30 addresses enough), `/28` DMZ
   (2 servers, 14 addresses), `/30` point-to-point links (**exactly 2 usable addresses** —
   no waste on router links), `/32` loopbacks.
3. **Borrowed bits, shown:** `10.10.0.0/26` borrows 2 bits from the last octet
   (2² = 4 subnets of 64: .0, .64, .128, .192) — that is exactly how VLANs 10/20/30/40
   split `10.10.0.0/24`.
4. **Summary routes:** HQ summarises to `10.10.0.0/23` (covers 10.10.0.0–10.10.1.255)
   so the edge router carries one route for the whole LAN instead of nine.
5. **No overlap rule:** every subnet in §8.1/8.2/8.3 was checked for address overlap;
   this check is automated in seed validation (fails seeding if overlap detected) and
   re-checked on every API create (`SUBNET_OVERLAP`).

## 10. Routing relationships

| # | From | To | Route | Protocol |
|---|---|---|---|---|
| 1 | HQ-SW1 | all HQ VLANs | directly connected SVIs | connected |
| 2 | HQ-SW1 | internet / branch | 0.0.0.0/0 → 10.10.255.1 (HQ-R1) | static default |
| 3 | HQ-SW1 | HQ-R1 mgmt | 10.10.255.129/32 → 10.10.255.1 | static host route |
| 4 | HQ-R1 | HQ LAN | 10.10.0.0/23 → 10.10.255.2 (SW1) | static summary |
| 5 | HQ-R1 | branch LAN | 10.10.4.0/24 | **OSPF area 0** (learned from BR-R1) |
| 6 | HQ-R1 | internet | 0.0.0.0/0 → ISP next-hop + NAT PAT | static default |
| 7 | BR-R1 | branch VLANs | directly connected subinterfaces (router-on-a-stick) | connected |
| 8 | BR-R1 | HQ + internet | 0.0.0.0/0 learned from HQ-R1 | OSPF default (`default-information originate`) |
| 9 | BR-R1 | HQ-R1 mgmt | via default | OSPF |

- **Inter-VLAN routing** is performed by **HQ-SW1 SVIs** (L3 switch), not a router —
  the modern default design; router-on-a-stick is demonstrated on **BR-R1** so both
  techniques appear in the project.
- **OSPF area 0** runs only on the WAN link (hub-and-spoke, single area) — simple enough
  to explain, real enough to interview on (DR/BDR not needed on a P2P link).
- **NAT overload (PAT)** on HQ-R1 lets all private hosts share the simulated public path.
- **DHCP:** scopes on SRV-DHCP-01; `ip helper-address 10.10.1.131` on every SVI/subinterface.
  **DNS:** `corp.netvision.lab` zone on SRV-DNS-01, DHCP option 6 points clients at it,
  recursive queries forwarded upstream.
- **Security sketch:** inter-department ACLs on HQ-SW1 SVIs (FIN ↔ ENG deny, servers
  allow 443/22 from IT only), DMZ reachable from internet via R1 ACLs, guest VLAN
  internet-only. Modelled as documentation + seed metadata in v1 (no firewall device table).
  **Important:** a VLAN alone does *not* block traffic — VLANs segment at Layer 2, but
  once inter-VLAN routing exists (HQ-SW1 SVIs), any host can reach any other VLAN unless
  an ACL (or equivalent) denies it. Isolation here comes from the SVI ACLs, not from the
  VLAN numbers; a VLAN with no routed path is isolated only because there is no path.

## 11. Conceptual vs implemented

This table is the honesty check for interviews and reviews: what exists as *running
software* in NetVision versus what exists only as *design documentation*.

| Concern | Conceptual (documented design) | Implemented (running in NetVision v1) |
|---|---|---|
| Device/endpoint inventory | Device table §4 | CRUD API `/devices` with validation, RBAC, audit |
| Interfaces & addresses | §5 access-port table | CRUD API `/interfaces`, IP uniqueness + subnet containment checks |
| Locations | §3 hierarchy | CRUD API `/locations` with parent/level rules |
| VLANs | §7 | CRUD API `/vlans` with site/usage conflict rules |
| Subnets | §8 VLSM tables | CRUD API `/subnets` with CIDR/overlap/gateway rules |
| Physical links | §6 | CRUD API `/links` with endpoint-uniqueness rules |
| Topology graph | §2 diagram | `GET /topology` returning nodes `d:<id>` / edges `l:<id>` from live DB rows |
| Inter-VLAN routing, OSPF, NAT, DHCP, DNS, ACLs | §10 routing table — configs exist only as documentation | **Not implemented.** No device is configured or contacted; seed stores design metadata only |
| Cisco IOS configs / `show run` | described conceptually | **Not implemented** (no config files generated in v1) |
| Telemetry, alerts, analytics | §12/§13 (Phase 3) | Synthetic generator, alert rules, dashboards — labelled "Synthetic simulation" |
| Packet Tracer lab (`.pkt`) | §14 feasibility | **Pending approval** — not installed, not built |
| Real-device polling / SNMP / NETCONF | — | **Deliberately out of scope** (would violate the "no real device connections" rule) |

Boundary rule: **NetVision monitors a synthetic twin of this design; it never
configures, contacts, or reads from real network devices.**

## 12. Monitoring requirements (what NetVision watches)

All measurements below are **synthetic** — generated in-process by the application
(no packets are captured, no device is polled); every UI surface and API payload labels
them as such.

| Layer | What is measured | Metric keys | Default interval |
|---|---|---|---|
| Device | CPU, memory, uptime | `cpu_percent`, `memory_percent`, `uptime_seconds` | 30 s |
| Path | Latency (ICMP-like RTT simulated), packet loss | `latency_ms`, `packet_loss_percent` | 30 s |
| Interface | Throughput, utilisation, oper status | `bandwidth_in/out_mbps`, `util_percent`, `interface_oper_status` | 60 s |
| Derived | Availability, health score | computed in FR-N7 | per request |

**Bandwidth vs throughput:** `bandwidth_in/out_mbps` are *throughput* — the simulated
bits actually flowing in the interval — not link capacity. Link capacity is the
interface's `speed_mbps` (e.g. 1000 Mb/s uplink); utilisation % = throughput ÷ speed ×
100. The naming keeps the metric keys conventional; the semantics are throughput.

**Default alert thresholds (seeded rules, configurable in UI):**

| Metric | Warning | Critical | Persistence |
|---|---|---|---|
| CPU % | > 70 for 60 s | > 90 for 60 s | 3 consecutive samples |
| Memory % | > 80 for 60 s | > 95 for 60 s | 3 samples |
| Latency ms | > 80 | > 200 | 3 samples |
| Packet loss % | > 1.0 | > 5.0 | 3 samples |
| Interface util % | > 70 | > 90 | 5 samples |
| Device offline | — | unreachable > 60 s | 2 samples |
| Availability (window) | < 99.5 % / 24 h | < 99.0 % / 24 h | analytics rule |

Realistic baselines used by the generator: latency 2–15 ms intra-HQ, 25–60 ms HQ↔Branch,
loss 0–0.2 %, CPU 8–45 % idle / 55–85 % under scenario load.

## 13. Simulated failure scenarios (seeded, reproducible)

| ID | Scenario | Trigger (operator) | Telemetry signature | Expected alerts | Dashboard effect |
|---|---|---|---|---|---|
| S1 | `LINK_FAILURE` HQ-SW1↔HQ-SW2 | Start scenario | SW2-linked endpoints → `OFFLINE`, their interfaces `oper=DOWN`, SW1/SW2 uplink util → 0 | CRITICAL "device offline" × endpoints behind SW2 | Topology edge SW1–SW2 red; offline count rises |
| S2 | `DEGRADED_CPU` SRV-DB-01 | Start scenario | `cpu_percent` 75→95 for 10 min, latency on APP/DB path +20 ms | WARNING then CRITICAL CPU | Device badge DEGRADED; CPU chart spike |
| S3 | `LATENCY_SPIKE` WAN path | Start scenario | `latency_ms` 45 → 250–600 ms, jitter visible in chart | WARNING then CRITICAL latency | Latency trend chart spike; branch affected |
| S4 | `PACKET_LOSS` HQ-SW1↔HQ-SW3 | Start scenario | loss 0.1 % → 6–12 %, retransmits (bandwidth sawtooth) | CRITICAL loss; WARNING util | Loss chart spike; server-path quality card |
| S5 | `DEVICE_OFFLINE` BR-R1 | Start scenario | BR-R1 all metrics stop (missing samples), branch endpoints offline, WAN link down | CRITICAL device offline + link down | Branch subtree red; coverage gaps in charts (no fake zeros) |
| S6 | `RECOVERY` (any of S1–S5) | Stop scenario / recovery run | metrics return to baseline for `recovery_window` | alerts auto-`RECOVERED`, MTTR recorded | Green restored; alert moves to history |

Every scenario stores its **seed + params** in `simulation_scenarios` so any run can be
replayed identically (FR-N4 acceptance).

## 14. Cisco Packet Tracer feasibility assessment

Research performed 2026-12-18 (read-only web research + local read-only audit;
**nothing was downloaded or installed**):

| Question | Assessment (Phase 4, evidence-based) |
|---|---|
| Is Packet Tracer installed on this machine? | **No.** Read-only audit on 2026-12-18 found no install under Program Files / registry uninstall entries (matches the Phase 1 audit). |
| Latest version / licence | **PT 9.0.1**, announced 25 Jul 2026 (third-party sources verified Oct–Nov 2026). Free, but requires a NetAcad account: download from the official Resource Hub after enrolling in the free "Getting Started with Cisco Packet Tracer" course; first launch authenticates via Skills For All. |
| Does this machine meet the requirements? | **Yes, on paper:** Windows 11 (build 26300) ✓ (9.0.1 lists Windows 11 64-bit only), amd64 CPU ✓, 4 GB free RAM required (verify at install time), 1.4 GB disk ✓ (239 GB free). Ubuntu 22.04/24.04 and macOS 12+ are the other supported platforms; no ARM build exists. |
| Can this topology be modelled in PT? | **Yes, manually** — routers, switches, PCs, servers, VLANs, OSPF, DHCP, NAT are all core PT features (27 devices is a modest lab; verify PT's per-file device limits at build time, not assumed here). |
| Does PT export live telemetry to external apps? | **No official, stable, documented telemetry-export interface has been verified.** Findings: (a) Cisco's official *Packet Tracer Extensions API* (JavaScript/Python inside PT) exposes in-app classes incl. NetFlow exporter management — but it is a scripting API for PT itself, not a documented external feed; (b) community projects (e.g. MCP-Packet-Tracer bridges) can query topology/config from a *running* PT over HTTP/file bridges — unofficial, unverified, not treated as production-grade; (c) Cisco's Model-Driven Telemetry (NETCONF-YANG / gRPC) documentation applies to **real IOS XE devices**, not to Packet Tracer. |
| Will NetVision read from PT? | **No — not in v1.** Telemetry is 100 % synthetic, generated in-process (ARCHITECTURE §6.2). UI and docs label it "Synthetic simulation". |
| Value of PT to the project | **Optional educational artifact**: a matching `.pkt` lab + `show run`-style config excerpts + screenshots proving the design is buildable. Requires: NetAcad account (free), explicit approval to install PT 9.0.1 (~1.4 GB), and a separate approval to save the `.pkt` into the repo. |
| Revisit condition | Only if a genuine, demonstrable, officially documented integration path is verified — and then it would be labelled as such with evidence. Until then: **PT = independent lab, NetVision = synthetic monitor.** |
| Status of approval gate | **WAITING.** No install performed; Phase 4 closes with this research only. |

## 15. Mapping design → requirements

| Requirement | Where satisfied |
|---|---|
| FR-N1 inventory | §3–§6 (locations, 27 devices, 71 interfaces, 26 links) + §7 VLANs + §8 subnets — all backed by live CRUD APIs |
| FR-N2 topology | §2 diagram + `GET /topology` (stable `d:`/`l:` ids, ≤10 SELECTs); link/trunk model §6 |
| FR-N3 Cisco demo | §7–§10 (departments, VLANs, VLSM, inter-VLAN, DHCP/DNS, OSPF, routing table) |
| FR-N4 telemetry | §12 intervals/ranges + §13 scenario signatures |
| FR-N5 dashboard | §12 metrics feed KPI cards/charts/topology |
| FR-N6 alerts | §12 threshold table (seeded rules) |
| FR-N7 analytics | availability/MTTR over this inventory's windows |
| FR-N8 RBAC | operators manage scenarios/rules; viewers read §12–13 data; inventory writes need `inventory:write` |
| FR-N9 audit | every inventory create/update/delete and scenario start/stop is an audited event; audit rows are append-only at the DB trigger level (migration `b7e4f0a91c23`) |
