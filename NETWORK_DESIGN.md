# NetVision — Network Design (Educational Enterprise Topology)

**Phase:** 1 · **Status:** Draft for approval · **Date:** 2026-12-17
**Nature:** Synthetic / educational design. No real devices are contacted by NetVision.

---

## 1. Design overview

A two-site enterprise network in the style of a CCNA/CCNP lab, sized for a mid-size
organisation and for a monitoring platform to make interesting:

- **HQ — Bengaluru**: L3 core switch performing inter-VLAN routing, edge router for WAN
  and internet, access switches per floor, server room, DMZ.
- **Branch — Pune**: single router (router-on-a-stick) + access switch.
- **WAN**: point-to-point link between HQ edge router and branch router (OSPF area 0).
- **Internet**: simulated ISP cloud behind NAT (PAT) on the HQ edge router.

Every address below is RFC1918 private space (`10.10.0.0/16` corporate block).
The design is the single source of truth for seed data (DATABASE_DESIGN §8).

## 2. Topology diagram

```mermaid
flowchart TB
    ISP[[ISP Cloud - simulated]]

    subgraph HQ["HQ Bengaluru"]
        R1["HQ-R1<br/>edge router"]
        SW1["HQ-SW1<br/>L3 core switch<br/>SVIs = gateways"]
        SW2["HQ-SW2<br/>access switch FL2"]
        SW3["HQ-SW3<br/>access switch<br/>server/DMZ"]
        R1 ---|"Gi0/0/0 1G"| ISP
        R1 ---|"Gi0/0/1 trunk<br/>10.10.255.0/30"| SW1
        SW1 ---|"Gi1/0/1 trunk 1G"| SW2
        SW1 ---|"Gi1/0/2 trunk 1G"| SW3

        subgraph VLAN20["VLAN 20 IT"]
            ITWS["IT-WS-01"]
            AP["AP-01"]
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
        SW3 --- VLAN100
        SW3 --- VLAN200
    end

    subgraph BR["Branch Pune"]
        BR1["BR-R1<br/>branch router"]
        BRS["BR-SW1<br/>access switch"]
        BR1 ---|"Gi0/1 trunk"| BRS
        BRS --- BEND["BR-WS-01..02<br/>BR-PRN-01<br/>VLAN 30/50"]
    end

    R1 ---|"WAN link 100M<br/>10.10.255.8/30<br/>OSPF area 0"| BR1
```

## 3. Device inventory example (seed data)

| Hostname | Type | Vendor / model (simulated) | Management IP | Location | Notes |
|---|---|---|---|---|---|
| HQ-R1 | ROUTER | Cisco ISR 4331 | 10.10.255.129 (lo0) | HQ-BLR-IDF1 | Edge: NAT, OSPF, WAN |
| HQ-SW1 | SWITCH | Cisco Catalyst 9300 | 10.10.0.1 (SVI10) | HQ-BLR-IDF1 | L3 core, all SVI gateways |
| HQ-SW2 | SWITCH | Cisco Catalyst 9200 | 10.10.0.5 (SVI10) | HQ-BLR-FL2 | Access, floors 1–2 endpoints |
| HQ-SW3 | SWITCH | Cisco Catalyst 9200 | 10.10.0.6 (SVI10) | HQ-BLR-SRV | Server/DMZ access |
| BR-R1 | ROUTER | Cisco ISR 4321 | 10.10.255.133 (lo0) | BR-PUN-IDF1 | Router-on-a-stick, OSPF |
| BR-SW1 | SWITCH | Cisco Catalyst 9200 | 10.10.4.5 (SVI10) | BR-PUN-FL1 | Branch access |
| SRV-DNS-01 | SERVER | x86 VM (simulated) | 10.10.1.130 | HQ-BLR-SRV | Internal DNS `corp.netvision.lab` |
| SRV-DHCP-01 | SERVER | x86 VM | 10.10.1.131 | HQ-BLR-SRV | All DHCP scopes |
| SRV-APP-01 | SERVER | x86 VM | 10.10.1.132 | HQ-BLR-SRV | Business app |
| SRV-DB-01 | SERVER | x86 VM | 10.10.1.133 | HQ-BLR-SRV | Database |
| SRV-NMS-01 | SERVER | x86 VM | 10.10.1.134 | HQ-BLR-SRV | Monitoring collector (conceptual) |
| SRV-WEB-01 | SERVER | x86 VM | 10.10.1.162 | HQ-BLR-DMZ | Public website |
| SRV-MAIL-01 | SERVER | x86 VM | 10.10.1.163 | HQ-BLR-DMZ | Mail relay |
| IT-WS-01 | ENDPOINT | PC | 10.10.0.70 (static) | HQ-BLR-FL2 | VLAN 20 |
| AP-01 | ENDPOINT | Wireless AP | 10.10.0.7 (static) | HQ-BLR-FL2 | Mgmt VLAN 10, broadcasts guest SSID → VLAN 60 |
| ENG-WS-01/02/03 | ENDPOINT | PC ×3 | 10.10.0.140–.142 | HQ-BLR-FL2 | VLAN 30 |
| ENG-LT-01 | ENDPOINT | Laptop | 10.10.0.143 | HQ-BLR-FL2 | VLAN 30 |
| FIN-WS-01/02 | ENDPOINT | PC ×2 | 10.10.0.200–.201 | HQ-BLR-FL2 | VLAN 40 |
| PRN-FIN-01 | ENDPOINT | Printer | 10.10.0.205 | HQ-BLR-FL2 | VLAN 40 |
| HR-WS-01 | ENDPOINT | PC | 10.10.1.10 | HQ-BLR-FL2 | VLAN 50 |
| IP-PHONE-01 | ENDPOINT | IP phone | 10.10.1.200 | HQ-BLR-FL2 | VLAN 70 voice |
| BR-WS-01/02 | ENDPOINT | PC ×2 | 10.10.4.70–.71 | BR-PUN-FL1 | Branch VLAN 30 |
| BR-PRN-01 | ENDPOINT | Printer | 10.10.4.140 | BR-PUN-FL1 | Branch VLAN 50 |

**Totals:** 27 devices · 6 network devices · 7 servers · 14 endpoints · ~64 interfaces ·
9 access VLANs + 2 transit/loopback blocks.

## 4. VLAN design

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

Design notes:

- VLAN 1 is left unused as the native VLAN on all trunks (security best practice);
  native VLAN is `VLAN 999` unnumbered on trunks with `native vlan 999` — documented as
  a hardening item (lab uses no untagged traffic).
- Departments are separated by VLAN so broadcast domains stay small and security policy
  (ACLs on the L3 core) can be applied per department.
- Voice (70) is separate from data so QoS marking (`EF`/`AF31`) can be demonstrated.

## 5. IP addressing table

### 5.1 HQ subnets (VLSM inside 10.10.0.0/22)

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

### 5.2 Branch subnets (10.10.4.0/24)

| Subnet | VLAN | Network | Gateway | Usable hosts | DHCP pool |
|---|---|---|---|---|---|
| 10.10.4.0/26 | 10 MGMT | 10.10.4.0 | 10.10.4.1 | .1–.62 (.5 = BR-SW1) | .20–.62 |
| 10.10.4.64/26 | 30 ENG | 10.10.4.64 | 10.10.4.65 | .65–.126 (.70/.71 = BR-WS) | .80–.126 |
| 10.10.4.128/26 | 50 HRSALES | 10.10.4.128 | 10.10.4.129 | .129–.190 (.140 = BR-PRN) | .150–.190 |
| 10.10.4.192/26 | 60 GUEST | 10.10.4.192 | 10.10.4.193 | .193–.254 | .194–.254 |

### 5.3 Transit and device-management blocks

| Block | Purpose | Members |
|---|---|---|
| 10.10.255.0/30 | HQ-R1 ↔ HQ-SW1 routed link | .1 = HQ-R1 Gi0/0/1, .2 = HQ-SW1 Gi1/0/24 |
| 10.10.255.8/30 | HQ-R1 ↔ BR-R1 WAN | .9 = HQ-R1 Gi0/0/2, .10 = BR-R1 Gi0/0 |
| 10.10.255.128/28 | Router loopbacks (reserved) | .129 = HQ-R1 lo0, .133 = BR-R1 lo0, .130–.132/.134–.142 spare |

## 6. Subnetting explanation (interview version)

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
5. **No overlap rule:** every subnet in §5.1/5.2/5.3 was checked for address overlap;
   this check is automated in seed validation (fails seeding if overlap detected).

## 7. Routing relationships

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

## 8. Monitoring requirements (what NetVision watches)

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

## 9. Simulated failure scenarios (seeded, reproducible)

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

## 10. Cisco Packet Tracer feasibility assessment

| Question | Assessment (Phase 1, evidence-based) |
|---|---|
| Is Packet Tracer installed on this machine? | **No.** Read-only audit on 2026-12-17 found no install under Program Files / registry uninstall entries. Any installation requires explicit approval. |
| Can this topology be modelled in PT? | **Yes, manually** — routers, switches, PCs, servers, VLANs, OSPF, DHCP, NAT are all core PT features. Large labs may need splitting (HQ / Branch) if PT device limits are hit — verify at build time, not assumed here. |
| Does PT export live telemetry to external apps? | **Not claimed.** No official, stable, documented telemetry-export interface has been verified in this phase. Community/automation experiments exist but are unverified here and would not be treated as production-grade. |
| Will NetVision read from PT? | **No — not in v1.** Telemetry is 100 % synthetic, generated in-process (ARCHITECTURE §6.2). UI and docs label it "Synthetic simulation". |
| Value of PT to the project | **Optional educational artifact**: a matching `.pkt` lab + `show run`-style config excerpts + screenshots proving the design is buildable. Delivered only if PT is installed with approval (roadmap Phase 4 optional item). |
| Revisit condition | Only if a genuine, demonstrable, officially documented integration path is verified — and then it would be labelled as such with evidence. Until then: **PT = independent lab, NetVision = synthetic monitor.** |

## 11. Mapping design → requirements

| Requirement | Where satisfied |
|---|---|
| FR-N1 inventory | §3 device table (27 devices, types, locations, status, metadata) |
| FR-N2 topology | §2 diagram + link/trunk model; VLAN/subnet overlay §4–5 |
| FR-N3 Cisco demo | §3–§7 (departments, VLANs, VLSM, inter-VLAN, DHCP/DNS, OSPF, routing table) |
| FR-N4 telemetry | §8 intervals/ranges + §9 scenario signatures |
| FR-N5 dashboard | §8 metrics feed KPI cards/charts/topology |
| FR-N6 alerts | §8 threshold table (seeded rules) |
| FR-N7 analytics | availability/MTTR over this inventory's windows |
| FR-N8 RBAC | operators manage scenarios/rules; viewers read §8–9 data |
| FR-N9 audit | scenario start/stop and rule edits are audited events |
