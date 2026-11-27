# Multi-Domain EVPN/VXLAN Architecture Guide

This learning guide explains the **Multi-Domain EVPN/VXLAN** design implemented in this repository: two independent datacenter fabrics connected through EVPN Gateways. It covers the concepts, actual configurations, and IP addresses. Installation/deployment instructions are in `README.md`; exercises are in `lab guide/evpn-vxlan-labs.md`.

> **Note:** This document describes the **completed topology through Lab 3**. In a fresh clone, both dc1/dc2 build `LeafPair1`/`LeafPair2` (four leafs), but Border Leafs (`s{n}-brdr1`/`s{n}-brdr2`) and DCI-facing `core_interfaces` are commented out in `sites/dc{n}/inventory.yml`/`dc{n}_fabric.yml`. The DCs therefore operate as **independent single-datacenter EVPN/VXLAN fabrics**. **Lab 2** adds Border Leafs, but the `evpn_gateway` sub-block for remote-domain re-origination (§5) remains commented out. After Lab 2, the DCI underlays are connected, but the EVPN overlays are not stitched (`s1-host1 → s2-host1` ping still fails). **Lab 3** enables `evpn_gateway` to activate the multi-domain stretch described below. Lab 4 (`New-Tenant`, VLANs 100/200) is outside this document's scope.
>
> **Lab 3** in `lab guide/evpn-vxlan-labs.md` enables `evpn_gateway` and uses actual commands to verify the EVPN Gateway peering, domain re-origination, packet path, and ANTA validation discussed in §5, §8, and §9. Use that lab to verify these concepts yourself.

<br>

## 1. What Is Multi-Domain EVPN/VXLAN?

There are two main ways to extend an EVPN/VXLAN fabric across datacenters.

- **Single (flat) fabric:** All spines/leafs in DC1 and DC2 share one underlay and control plane (the same route-reflector/BGP policies). This is simple, but underlay failures and control plane issues such as route flapping or MAC moves can propagate between DCs. Combining both DCs into one IGP/BGP domain also limits scalability and failure isolation.
- **Multi-domain (multi-fabric) design:** This repository uses **fully independent EVPN/VXLAN domains** for DC1 and DC2. Each has its own underlay BGP AS range and route-distinguisher/loopback address space, with no knowledge of the other domain's spines/leafs. The domains connect only through **EVPN Gateways on Border Leafs (`s1-brdr*`, `s2-brdr*`)**. Benefits include:
  - **Failure isolation:** DC1 underlay reconvergence does not affect DC2's control plane.
  - **Loop prevention boundary:** Border Leafs **re-originate** EVPN routes between domains with `domain_remote` markers, preventing routes learned from DC2 from looping back into DC2.
  - **Independent addressing/VNI design:** The domains do not have to use the same VLAN IDs or VNIs. This lab uses identical VLANs 10/20 and subnets in both DCs for simplicity (§6).
  - **Pure IP transit across the DCI:** `s1-core*`/`s2-core*` are ordinary IP routers with no VXLAN awareness; they only provide reachability between Border Leaf loopbacks.

<br>

## 2. Underlay/Overlay Design per Domain

The domains are defined almost symmetrically in `sites/dc1/group_vars/dc1_fabric.yml` and `sites/dc2/group_vars/dc2_fabric.yml`, but use **different AS ranges**.

| Item | DC1 (`dc1_fabric.yml`) | DC2 (`dc2_fabric.yml`) |
| --- | --- | --- |
| Underlay/overlay protocols | eBGP / eBGP (`dc1_fabric.yml:4-5`) | eBGP / eBGP (`dc2_fabric.yml:4-5`) |
| Spine AS | 65000 (`dc1_fabric.yml:34`) | 65100 (`dc2_fabric.yml:31`) |
| LeafPair1 AS | 65001 (`dc1_fabric.yml:148`) | 65101 (`dc2_fabric.yml:145`) |
| LeafPair2 AS | 65002 (`dc1_fabric.yml:166`) | 65102 (`dc2_fabric.yml:163`) |
| Border Leaf AS | 65099 (`dc1_fabric.yml:94`) | 65199 (`dc2_fabric.yml:91`) |
| Loopback0 pool (Router-ID) | `10.1.0.0/24` (`dc1_fabric.yml:35,56`) | `10.1.0.0/24` (`dc2_fabric.yml:32,53`) |
| Loopback1 pool (VTEP source) | `10.1.1.0/24` (`dc1_fabric.yml:57`) | `10.1.1.0/24` (`dc2_fabric.yml:54`) |
| Uplink P2P pool | `10.255.0.0/22` (`dc1_fabric.yml:60`) | `10.255.0.0/22` (`dc2_fabric.yml:57`, actual allocations in `10.255.1.0/24`) |
| MLAG L2 peer pool | `192.0.0.0/24` (`dc1_fabric.yml:62`) | `192.0.0.0/24` (`dc2_fabric.yml:59`) |
| MLAG L3 (underlay) pool | `192.1.1.0/24` (`dc1_fabric.yml:63`) | `192.1.1.0/24` (`dc2_fabric.yml:60`) |
| MLAG iBGP (VRF A) pool | `192.2.2.0/23` (`dc1_fabric_services.yml:11`) | `192.2.2.0/23` (`dc2_fabric_services.yml:11`) |

> Both files specify identical loopback/MLAG pools, such as `10.1.0.0/24`, but switches use different `id:` values (for example, 14–17 for DC1 leafs and 114–117 for DC2 leafs). AVD therefore assigns non-overlapping IP addresses. See the actual allocations in §3.

Each switch's `id:` (`dc1_fabric.yml:44,47,107,124,151,155,169,173` / `dc2_fabric.yml:41,44,104,121,148,152,166,170`) determines the actual octets allocated from loopback/MLAG pools. `uplink_switch_interfaces:` identifies the spine-side physical ports used by leaf/brdr uplinks.

<br>

## 3. Actual Addresses per Node (Build Outputs)

These addresses are allocated from the pools/policies in §2 by `arista.avd.eos_designs` + `arista.avd.eos_cli_config_gen`, run through `make build_dc1` / `make build_dc2` (from `sites/dc{n}/intended/structured_configs/*.yml`).

### DC1

| Device | Mgmt IP | AS | Loopback0 (Router-ID) | Loopback1 (VTEP) |
| --- | --- | --- | --- | --- |
| s1-spine1 | 192.168.0.10 | 65000 | 10.1.0.10/32 | — |
| s1-spine2 | 192.168.0.11 | 65000 | 10.1.0.12/32 | — |
| s1-leaf1 | 192.168.0.12 | 65001 | 10.1.0.14/32 | 10.1.1.14/32 |
| s1-leaf2 | 192.168.0.13 | 65001 | 10.1.0.16/32 | 10.1.1.14/32 |
| s1-leaf3 | 192.168.0.14 | 65002 | 10.1.0.15/32 | 10.1.1.15/32 |
| s1-leaf4 | 192.168.0.15 | 65002 | 10.1.0.17/32 | 10.1.1.15/32 |
| s1-brdr1 | 192.168.0.100 | 65099 | 10.1.0.2/32 | 10.1.1.2/32 |
| s1-brdr2 | 192.168.0.101 | 65099 | 10.1.0.4/32 | 10.1.1.2/32 |

### DC2

| Device | Mgmt IP | AS | Loopback0 (Router-ID) | Loopback1 (VTEP) |
| --- | --- | --- | --- | --- |
| s2-spine1 | 192.168.0.20 | 65100 | 10.1.0.110/32 | — |
| s2-spine2 | 192.168.0.21 | 65100 | 10.1.0.112/32 | — |
| s2-leaf1 | 192.168.0.22 | 65101 | 10.1.0.114/32 | 10.1.1.114/32 |
| s2-leaf2 | 192.168.0.23 | 65101 | 10.1.0.116/32 | 10.1.1.114/32 |
| s2-leaf3 | 192.168.0.24 | 65102 | 10.1.0.115/32 | 10.1.1.115/32 |
| s2-leaf4 | 192.168.0.25 | 65102 | 10.1.0.117/32 | 10.1.1.115/32 |
| s2-brdr1 | 192.168.0.200 | 65199 | 10.1.0.102/32 | 10.1.1.102/32 |
| s2-brdr2 | 192.168.0.201 | 65199 | 10.1.0.104/32 | 10.1.1.102/32 |

Members of the same leaf pair (such as `s1-leaf1`/`s1-leaf2` or `s1-brdr1`/`s1-brdr2`) **share Loopback1 (VTEP)** because an MLAG pair acts as one logical anycast VTEP in EVPN. Each member has a unique Loopback0 (BGP router ID).

<br>

## 4. DCI Backbone — Pure IP Transit

`s1-core1/2` and `s2-core1/2` are **non-AVD devices**, outside `eos_designs`/`eos_cli_config_gen`. Their static configurations reside in `sites/dc{n}/dci_configs/*.cfg` and are deployed with `make deploy_dc{n}_dci*`. Border Leaf P2P links are defined under `core_interfaces.p2p_links` in `dc1_fabric.yml:180-207` / `dc2_fabric.yml:177-204`. With `include_in_underlay_protocol: false`, **these links are not automatically included in the AVD underlay routing protocol**. Core devices use separately maintained static BGP configurations.

| Link | Subnet | AS |
| --- | --- | --- |
| s1-brdr1 ↔ s1-core1 | `172.16.255.0/31` | 65099 ↔ 65501 |
| s1-brdr1 ↔ s1-core2 | `172.16.255.2/31` | 65099 ↔ 65501 |
| s1-brdr2 ↔ s1-core1 | `172.16.255.4/31` | 65099 ↔ 65501 |
| s1-brdr2 ↔ s1-core2 | `172.16.255.6/31` | 65099 ↔ 65501 |
| s1-core1 ↔ s1-core2 (internal iBGP, PO16) | `172.17.0.0/31` | 65501 (iBGP) |
| **s1-core1 ↔ s2-core1 (DCI WAN)** | `1.1.1.0/31` | 65501 ↔ 65502 |
| **s1-core2 ↔ s2-core2 (DCI WAN)** | `2.2.2.0/31` | 65501 ↔ 65502 |
| s2-core1 ↔ s2-core2 (internal iBGP, PO16) | `172.17.10.0/31` | 65502 (iBGP) |
| s2-brdr1 ↔ s2-core1 | `172.16.255.128/31` | 65199 ↔ 65502 |
| s2-brdr1 ↔ s2-core2 | `172.16.255.130/31` | 65199 ↔ 65502 |
| s2-brdr2 ↔ s2-core1 | `172.16.255.132/31` | 65199 ↔ 65502 |
| s2-brdr2 ↔ s2-core2 | `172.16.255.134/31` | 65199 ↔ 65502 |

Cores enable only IPv4 unicast (`address-family ipv4`), with no VXLAN/EVPN configuration. They route Border Leaf Loopback0/Loopback1 addresses solely to provide **IP reachability from DC1 Border Leafs to DC2 Border Leaf loopbacks**. Border Leafs exchange EVPN routes and encapsulate VXLAN directly over this IP connectivity (§5).

<br>

## 5. Connecting Domains — EVPN Gateway

Only the Border Leaf node group contains this configuration (`dc1_fabric.yml:95-104`, mirrored in DC2 at `dc2_fabric.yml:92-101`).

```yaml
# dc1_fabric.yml
evpn_gateway:
  evpn_l2:
    enabled: true
  remote_peers:
    - hostname: s2-brdr1
      ip_address: 10.1.0.102
      bgp_as: 65199
    - hostname: s2-brdr2
      ip_address: 10.1.0.104
      bgp_as: 65199
```

This configuration has three effects:

1. `s1-brdr1`/`s1-brdr2` establish **direct eBGP EVPN sessions** to Loopback0 on `s2-brdr1` (10.1.0.102) and `s2-brdr2` (10.1.0.104), using peer group `EVPN-OVERLAY-REMOTE-PEERS` and `ebgp_multihop 15`. This is higher than the local-peer value of `ebgp_multihop 3` because traffic crosses several spine/core hops. Spines and cores do not participate in these sessions; they only route IP packets between the loopbacks.
2. `evpn_l2.enabled: true` makes the Border Leaf an **EVPN Gateway**. Instead of forwarding MAC/IP (Type-2) and IMET (Type-3) routes learned in DC1 unchanged, it **re-originates them with its own Loopback1 (VTEP) as the new next hop** before advertising them to DC2. Thus, the remote VTEP exposed toward DC2 is `s1-brdr1`/`s1-brdr2` Loopback1 (10.1.1.2), hiding the actual DC1 leaf VTEPs (`s1-leaf1`, etc.). This creates a **stitching boundary** that hides each domain's VTEP and encapsulation details.
3. `EVPN-OVERLAY-REMOTE-PEERS` is enabled with `domain_remote: true` under `router_bgp.address_family_evpn.peer_groups` in the structured configuration. This retains domain information on remotely learned routes, preventing them from returning to their originating domain and forming loops.

A Border Leaf therefore acts as a normal leaf in its domain's underlay and as an overlay gateway that rewrites EVPN next hops to itself.

<br>

## 6. Tenant/VXLAN Service Design

Services are defined in `dc1_fabric_services.yml:4-26`; DC2 uses identical values in `dc2_fabric_services.yml`.

```yaml
tenants:
  - name: ATD_DC
    mac_vrf_vni_base: 10000        # VNI = 10000 + VLAN ID
    vrfs:
      - name: A
        vrf_vni: 50001
        svis:
          - id: 10
            ip_address_virtual: 10.10.10.1/24   # Identical on every leaf/brdr (anycast gateway)
          - id: 20
            ip_address_virtual: 10.20.20.1/24
```

| VLAN | VNI (`mac_vrf_vni_base` + id) | Subnet | Anycast Gateway |
| --- | --- | --- | --- |
| 10 (`ten`) | 10010 | `10.10.10.0/24` | `10.10.10.1` (identical on all DC1/DC2 leafs/brdrs) |
| 20 (`twenty`) | 10020 | `10.20.20.0/24` | `10.20.20.1` (identical on all DC1/DC2 leafs/brdrs) |

| VRF | VNI | RD/RT Basis |
| --- | --- | --- |
| A | 50001 | Per-device `Loopback0:VNI` |

> **Note:** As described in §1, identical values in both DCs are an **intentional design choice** to present one extended Layer 2 network with shared subnets, rather than a multi-domain requirement. Production designs can use different VNIs/RDs per domain and selectively stitch only required services at Border Leafs.

<br>

## 7. Endpoint (Host) Connections

`s{n}-host1/2` are deployed from static configurations (`sites/dc{n}/host_configs/*.cfg`, `make deploy_dc{n}_host_cvp`), outside `eos_designs`, and are dual-homed to leaf pairs with MLAG.

| Host | Connected Leaf Pair | Vlan10 IP | Vlan20 IP |
| --- | --- | --- | --- |
| s1-host1 | s1-leaf1 / s1-leaf2 | 10.10.10.11/24 | 10.20.20.11/24 |
| s1-host2 | s1-leaf3 / s1-leaf4 | 10.10.10.12/24 | 10.20.20.12/24 |
| s2-host1 | s2-leaf1 / s2-leaf2 | 10.10.10.21/24 | 10.20.20.21/24 |
| s2-host2 | s2-leaf3 / s2-leaf4 | 10.10.10.22/24 | 10.20.20.22/24 |

After running `make deploy_dc1_host_cvp`/`make deploy_dc2_host_cvp`, bidirectional `s1-host1 → s2-host1` and `s1-host2 → s2-host2` pings succeeded with 0% loss on both Vlan10 and Vlan20. Although the DCs have independent underlays and AS domains, EVPN Gateway stitching provides connectivity as if they shared one Layer 2/3 network.

> **Note:** Each host's `vlan10`/`vlan20`/`vlan100`/`vlan200` SVI is in a host-local VRF named for its VLAN ID (`vrf 10`/`20`/`100`/`200`). Each VRF has a default route (`ip route vrf ... 0.0.0.0/0 ...`) to the corresponding leaf anycast VIP (`10.10.10.1`, `10.20.20.1`, `10.100.100.1`, `10.200.200.1`). These local routing tables are separate from the leaf/fabric VRF design, where VLANs 10/20 still share VRF `A`. Always specify the host VRF when pinging: use `ping vrf 20 10.20.20.21`, rather than default-VRF `ping 10.20.20.21`.

<br>

## 8. A Packet's Journey — `s1-host1 → s2-host1` (Vlan10, 10.10.10.11 → 10.10.10.21)

1. **s1-host1:** Identifies the destination as local to the subnet and uses ARP on the Vlan10 SVI, then sends an Ethernet frame over Port-Channel1 (trunk, VLAN 10).
2. **s1-leaf1/s1-leaf2 (MLAG):** If the destination MAC is not local, look up the remote VTEP learned through EVPN Type-2 (MAC/IP). Encapsulate with VXLAN (VNI 10010), using their Loopback1 (10.1.1.14) as source and **the learned remote next hop** as destination VTEP.
3. **s1-spine1/2:** Perform only underlay IP routing, without inspecting VXLAN payloads. Forward toward the destination Loopback1 over the best route.
4. **s1-brdr1/s1-brdr2 (EVPN Gateway):** As DC1's remote VTEP for VLAN 10, **terminate (decapsulate) VXLAN**, look up the route toward DC2, and **re-encapsulate with their own Loopback1 (10.1.1.2) as source** before forwarding to the DCI. This is the domain boundary.
5. **s1-core1/2 → DCI WAN (1.1.1.0/31 or 2.2.2.0/31) → s2-core1/2:** Pure IP routing. VXLAN headers pass through unchanged; cores do not interpret their contents.
6. **s2-brdr1/s2-brdr2 (EVPN Gateway):** Decapsulate incoming VXLAN, then re-encapsulate with VNI 10010 using a Type-2 route learned within DC2. Source is their Loopback1 (10.1.1.102).
7. **s2-spine1/2:** Perform only underlay routing.
8. **s2-leaf1/s2-leaf2 (MLAG):** Decapsulate VXLAN and bridge into local VLAN 10.
9. **s2-host1:** Receives the frame.

Although the subnet (`10.10.10.0/24`) is shared, the key multi-domain concept is that **VXLAN encapsulation is performed independently per domain**. Endpoints and leafs see what looks like one large VXLAN network, while each domain has its own VTEP space, stitched at the Border Leafs.

<br>

## 9. Validating Deployment State with ANTA

Sections §7–§8 describe manual ping verification. This repository also includes **ANTA** (Arista Network Test Automation) to automate validation.

### What Is ANTA?

ANTA is an open-source Python framework for verifying EOS operational state ([anta.arista.com](https://anta.arista.com)). AVD integrates it with Ansible through `arista.avd.anta_runner`. The role **reads AVD-generated structured configurations (the source for §3) to generate per-device test catalogs automatically**, without requiring you to write tests. Configured BGP neighbors, interfaces, MLAG, and VXLAN/VNI mappings become test targets. You can also add custom test catalogs.

### Where It Runs in This Repository

- `playbooks/deploy_dc1_eapi.yml` contains a second play that runs `arista.avd.anta_runner` after deploying configurations. Thus, `make deploy_dc1_eapi` performs **deployment and validation together**.
- `playbooks/deploy_dc2_eapi.yml` does not yet contain this validation play. Adding the DC1 equivalent to DC2 is one of the implementation exercises mentioned in the README.
- CVP playbooks (`deploy_dc{n}_cvp.yml`, `deploy_dc{n}_host_cvp.yml`, `deploy_dc{n}_dci_cvp.yml`) do not include ANTA. CVP change control success and ANTA state validation are separate checks.

### Output Locations

| Path | Contents |
| --- | --- |
| `sites/dc1/anta/avd_catalogs/*.json` | Per-device test catalogs generated from structured configurations |
| `sites/dc1/anta/reports/anta_report.json` | Full results for automation/CI parsing |
| `sites/dc1/anta/reports/anta_report.csv` | Tabular results suitable for spreadsheets |
| `sites/dc1/anta/reports/anta_report.md` | Human-readable summary report |

### Reviewing Results

1. Run `make deploy_dc1_eapi`. The "Run ANTA on EOS devices" task follows the configuration deployment tasks.
2. The task **fails if any test reports a failure or error**. Check the play recap in the console first to see whether all tests passed.
3. Open `sites/dc1/anta/reports/anta_report.md` for details and review these summaries in order:
   - **Summary Totals:** total success/skipped/failure/error counts.
   - **Summary Totals Device Under Test:** per-device breakdown to identify affected devices.
   - **Summary Totals Per Category:** breakdown by BGP/Interfaces/Routing and other categories to narrow the problem area.
   - Then find failed tests in **Test Results** and inspect `Message(s)`. Actual EOS output or configuration diffs provide evidence of the cause; for example, `VerifyRunningConfigDiffs` shows the running/startup configuration differences.
4. To rerun for a device or category, limit the target with `ansible-playbook ... --limit <hostname>`, or filter categories/tests with `anta_runner`'s `avd_catalogs_filters` variable.

> The repository includes a previous `sites/dc1/anta/reports/anta_report.md` as an example. It is a point-in-time snapshot; rerun `make deploy_dc1_eapi` to generate a report for the current deployment.

<br>

## 10. Reference — Related Files

| File | Contents |
| --- | --- |
| `sites/dc1/group_vars/dc1_fabric.yml`, `sites/dc2/group_vars/dc2_fabric.yml` | Node topology, AS numbers, loopback/MLAG pools, `evpn_gateway` (§5), `core_interfaces.p2p_links` (§4) |
| `sites/dc1/group_vars/dc1_fabric_services.yml`, `sites/dc2/group_vars/dc2_fabric_services.yml` | Tenants/VRFs/VLANs/VNIs (§6) |
| `sites/dc1/group_vars/dc1_fabric_ports.yml`, `sites/dc2/group_vars/dc2_fabric_ports.yml` | AVD-generated host-facing leaf port configurations (§7) |
| `sites/dc{n}/dci_configs/*.cfg` | Static core router configurations (§4) |
| `sites/dc{n}/host_configs/*.cfg` | Static host endpoint configurations (§7) |
| `sites/dc{n}/intended/structured_configs/*.yml` | Final IP/AS allocations generated by AVD (source for §3) |
| `playbooks/deploy_dc1_eapi.yml`, `sites/dc1/anta/` | ANTA validation and outputs (§9) |
