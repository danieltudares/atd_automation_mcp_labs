# Batfish Preflight Validation Guide

Labs 1–6 in `lab guide/evpn-vxlan-labs.md` follow the same sequence: edit `group_vars`, generate
configurations with `make build_dc{n}`, push them with `make deploy_dc{n}_*`, and only then check
the results with `show` commands or ANTA. The drawback is **discovering mistakes after deployment**.
If a Border Leaf has MTU 9214 on only one end, or two leafs share a router ID, the problem appears
only after configurations are applied and sessions fail.

This guide adds a step between building and deploying.

```
Edit group_vars
     ↓
make build_dc{n}          ← AVD generates intended/configs/*.cfg
     ↓
make preflight            ← ★ Batfish: validate configurations without touching devices
     ↓
make deploy_dc{n}_*       ← Actual device changes begin here
     ↓
make verify_dc{n}         ← ANTA: validate live device state
```

> Use this guide **alongside** `evpn-vxlan-labs.md`. Work through Labs 1–6 in order, running the relevant
> checks from §6 immediately after `make build_dc{n}` in each lab.

<br>

## 1. What Is Batfish, and How Does It Differ from ANTA?

| | **Batfish** | **ANTA** |
|---|---|---|
| Validation target | Configuration files (`intended/configs/*.cfg`) | Actual live device state |
| When to run | **Before deployment** | After deployment |
| Device access | None | Connects over eAPI |
| Method | Parse configurations and **simulate** routing/forwarding | Compare `show` results against expectations |
| Detects | Configuration inconsistencies (MTU/AS/IP mismatches, unreachable destinations) | Actual failures (down links/sessions, resource shortages) |
| Cannot detect | Miswiring, hardware problems, missed deployments | Mistakes before deployment |

The tools **work together**. Batfish asks whether the configurations form a logically valid network;
ANTA checks whether the deployed network actually behaves that way. A case where each tool found
different problems is recorded in `lab guide/batfish-avd-anta-verification-report.md` §5.

Batfish **only reads configuration files**. It neither connects to devices nor changes configurations,
so it can be run safely against configurations for a live fabric.

<br>

## 2. Installation

### 2-1. ATD Constraints and This Repository's Installation Method

Batfish is officially distributed as a Docker container.

```bash
docker run --name batfish -v batfish-data:/data -p 9997:9997 -p 9996:9996 batfish/allinone
```

However, **the ATD Programmability IDE itself runs inside a container** with no Docker daemon (`docker`
and `/var/run/docker.sock` are absent). This repository's `batfish/install_batfish.sh` therefore
**downloads and extracts the same `batfish/allinone` image through the Docker Registry API**,
then runs its `allinone-bundle.jar` directly with the host JVM. Batfish is a pure Java service
and works without container isolation.

The installer performs four steps:

1. Install Java 25 JRE (Eclipse Temurin), required for Batfish, into `../batfish-service/jre/`.
   Since 2026-08, `batfish/allinone:latest` jars require Java 21 or later (class file 65). OpenJDK 17
   from ATD's Debian 12 apt repository is too old; the image's JRE requires glibc 2.38 and cannot run on the host.
   Download Temurin binaries with a lower glibc requirement instead; `batfishctl.sh` prefers this JRE.
2. Download the `batfish/allinone:latest` image manifest/layers and extract them into `rootfs/`.
3. Verify that `allinone-bundle.jar` is present.
4. Install the bundled `pybatfish` wheel, ensuring **an exact client/service version match**.
   Use the wheel from the image rather than PyPI.

### 2-2. Run the Installer

```bash
cd /home/coder/project/labfiles/atd_avd_l3_dc
make bf_install
```

The download is about 600 MB and takes a few minutes. Installation files reside outside the repository
in `../batfish-service/`, following the same sibling-directory convention as `ansible-avd`/`ansible-cvp`.

```
/home/coder/project/labfiles/
├── atd_avd_l3_dc/        <- This repository
│   └── batfish/          <- Validation tools (tracked in the repository)
└── batfish-service/      <- Batfish service files (outside the repository; reinstallable)
    ├── jre/bin/java      <- Temurin JRE 25 (preferred by batfishctl.sh)
    ├── rootfs/allinone-bundle.jar
    ├── data/containers/  <- Snapshot storage
    └── logs/
```

Final output after successful installation:

```
pybatfish 2026.08.27.3685

Installation complete. Next steps:
  ./batfish/batfishctl.sh start     # Start the Batfish service
  ./batfish/batfishctl.sh status    # Check status
  make preflight                    # Run pre-deployment validation
```

> **If Docker is available**, start the service with the `docker run` command above and run `pip install pybatfish`.
> Skip `make bf_install`/`bf_start` and continue from §4. The validation scripts only need access to
> `localhost:9996`, regardless of how the service was started.

<br>

## 3. Start the Service and Verify Installation

### 3-1. Start the Service

```bash
make bf_start
```

```
running (pid 9159, port 9996)
```

`batfishctl.sh` provides these commands:

| Command | Description |
|---|---|
| `./batfish/batfishctl.sh start` | Start the service (wait up to 2 minutes for a port response) |
| `./batfish/batfishctl.sh stop` | Stop |
| `./batfish/batfishctl.sh restart` | Restart |
| `./batfish/batfishctl.sh status` | Check status |
| `./batfish/batfishctl.sh log` | Follow service logs |

`make bf_start`, `make bf_stop`, and `make bf_status` perform the same actions.

> An ATD restart stops the service process but preserves `../batfish-service/`.
> Run `make bf_start` again without reinstalling. If Java is also missing, rerun `make bf_install`;
> previously downloaded layers are reused.

### 3-2. Verify the Installation

First check that the client can connect to the service.

```bash
python3 -c "
from pybatfish.client.session import Session
bf = Session(host='localhost')
bf.set_network('smoke-test')
print('Connected OK, networks:', bf.list_networks())
"
```

```
Connected OK, networks: ['smoke-test']
```

The definitive check is creating a snapshot from actual configurations. Run only the common checks,
skipping lab scenarios.

```bash
python3 batfish/preflight.py --labs none
```

```
Snapshot: /home/coder/project/labfiles/atd_avd_l3_dc/batfish/snapshots/dc1-dc2
24 nodes: s1-brdr1, s1-brdr2, s1-core1, s1-core2, s1-host1, s1-host2, s1-leaf1, ...

[Common checks]
  [✔] Configuration parsing         All 24 files parsed as ARISTA, 24 nodes (61 warnings confirmed as unsupported Batfish syntax)
  [✔] Undefined references          No references to nonexistent ACLs/route-maps/peer-groups/prefix-lists
  [✔] Duplicate IPs                 No duplicates except intentionally shared addresses (7 anycast GWs, 6 shared MLAG VTEPs)
  [✔] Physical topology             58 L1 links / 628 L3 adjacencies, remote endpoints identified for all Ethernet interfaces
  [✔] L3 link MTU                   Matching MTUs at both ends of every P2P link with IP addresses
  [✔] BGP session compatibility     All 176 sessions UNIQUE_MATCH (consistent AS/IP/peer-group)
  [✔] BGP session establishment (model)  All 176 sessions ESTABLISHED (including underlay reachability)
  [✔] VTEP reachability             All 6 VTEPs × 12 source nodes = 72 combinations reachable

========================================================================
PASS 8 / FAIL 0 / WARN 0 / SKIP 0
========================================================================
```

If **all 24 nodes appear and all eight common checks PASS**, installation and startup are working.
Then proceed to the scenario checks in §6.

<br>

## 4. How Snapshots Are Built

Batfish operates on snapshots: a set of configuration files plus physical topology. `batfish/bf_lib.py`
collects repository configurations into a snapshot, applying two transformations. Understand these
to interpret the results correctly.

### 4-1. Configuration Normalization — Original Files Stay Untouched

This repository has three different configuration sources.

| Source | Type |
|---|---|
| `sites/dc{n}/intended/configs/*.cfg` | AVD-generated **complete** running-config (spine/leaf/border-leaf) |
| `sites/dc{n}/dci_configs/*.cfg` | Handwritten **configuration snippets** (DCI core) |
| `sites/dc{n}/host_configs/*.cfg` | Handwritten **configuration snippets** (server endpoints) |

The latter two are snippets pushed through `eos_config`, without `hostname` lines, and with
lowercase interface names such as `interface ethernet1`. Snapshot creation applies these fixes
to copies only:

- Add `hostname <filename>` if absent.
- Normalize interface names to standard EOS forms, such as `interface ethernet1` → `interface Ethernet1`.
- Add `! device: <hostname> (cEOS-lab, EOS-4.36.0F)` at the start of **every** configuration file.

The last header is essential. It is the first line of EOS `show running-config`; without it, Batfish
**misidentifies the configuration as Cisco IOS** and cannot parse EOS-specific syntax such as
`vrf instance A` or `neighbor X peer group Y`. Without the header, entire spine configurations
fail parsing and other devices produce hundreds of warnings. With it, all 24 files are recognized as `ARISTA`.

> These transformations apply **only to copies under `batfish/snapshots/`**. Original configurations
> under `sites/` are never modified.

### 4-2. Automatic Physical Topology Generation

Without port-to-port wiring information, Batfish infers L3 adjacencies from IP subnets. This can
predict connectivity where no cable exists, making results unreliable.

This repository's interface descriptions contain the remote endpoint information.

```
description P2P_s1-spine1_Ethernet2            <- AVD-generated (leaf -> spine)
description MLAG_s1-leaf2_Ethernet1            <- AVD-generated (MLAG peer-link)
description SERVER_s1-host1_Ethernet1          <- AVD-generated (host-facing)
description P2P_LINK_TO_s1-brdr1_Ethernet4     <- Handwritten in dci_configs
description DCI_P2P_LINK_TO_s2-core1_Ethernet4 <- Handwritten in dci_configs (DC1 <-> DC2)
description PortChan1_s1-leaf1_Ethernet4       <- Handwritten in host_configs
```

`bf_lib.build_layer1()` parses these descriptions to generate `layer1_topology.json` automatically (58 links).
Links without descriptions, such as `s{n}-core1`↔`s{n}-core2` port-channel members with only `channel-group 16`
and no remote endpoint information, are manually listed in `L1_OVERRIDES` in `bf_lib.py`.

> If the **Physical topology** check warns about interfaces with unknown remote endpoints after adding a device/link,
> those interfaces lack descriptions in the expected format. AVD adds descriptions automatically,
> so the usual fix is to add descriptions to static configurations or add an entry
> to `L1_OVERRIDES`.

<br>

## 5. Eleven Common Checks — Always Run, Regardless of Lab

`make preflight` starts with these eleven checks for every lab.

| Check | What It Examines | Meaning of Failure |
|---|---|---|
| **Configuration parsing** | Are all 24 files recognized as ARISTA and modeled as nodes? Are any unparsed lines **absent from the known unsupported syntax list**? | Configuration syntax error, or AVD has started rendering a new feature |
| **Undefined references** | References to nonexistent ACLs/route-maps/prefix-lists/peer-groups | Typo or incorrect name in `group_vars` |
| **Duplicate IPs** | Same IP on different devices, excluding intentional **anycast GWs** (`ip address virtual`) and **shared MLAG VTEP addresses** | Router ID/loopback conflict, a common BGP establishment failure |
| **Physical topology** | Remote endpoint identified for every Ethernet interface (§4-2) | Missing description or incorrect link definition |
| **L3 link MTU** | Matching MTUs on both ends of P2P links with IP addresses | A common cause of VXLAN fragmentation or OSPF/BGP establishment problems |
| **BGP session compatibility** | Matching AS numbers, peer IPs, and peer-group settings for 176 sessions (`UNIQUE_MATCH`) | Neighbor configured on only one side, or incorrect remote-as |
| **BGP session establishment (model)** | Can sessions establish **including underlay reachability** (`ESTABLISHED`)? | No route to the peer IP: shutdown link, missing underlay routing, etc. |
| **VTEP reachability** | Mutual underlay reachability among all VXLAN endpoints (Loopback1), using ICMP across 72 combinations | VXLAN destination blocked: **BGP is healthy but traffic fails** |
| **VXLAN (UDP 4789) reachability** | Repeat the 72 combinations with **actual VXLAN packets (UDP 4789)** | Routes exist but an ACL blocks UDP 4789: **even ping works while traffic fails** (§7-B) |
| **ACL line reachability** | Lines that can never match because earlier lines shadow them; SKIP if no ACLs exist | ACL ordering error: intended permits/denies do not work |
| **DCI ACL policy** | If inbound ACLs exist on Border Leaf DCI-facing interfaces, verify complete coverage plus PERMIT for ICMP/BGP/BFD multihop/VXLAN and DENY for SSH/Telnet/SNMP; SKIP if no ACLs exist | Missing policy or excessive blocking (§7-B) |

The distinction between BGP checks matters. **Compatibility** compares configurations for consistency;
**establishment** calculates underlay routing to determine whether packets can actually reach peer IPs.
Shutting down an inter-core DCI link leaves compatibility PASS but makes establishment FAIL.

**VTEP reachability** must also be checked even if every BGP check passes. EVPN peering uses
`Loopback0` (router ID), while VXLAN encapsulation uses `Loopback1` (VTEP). Blocking only the VTEP
address leaves **all BGP sessions Established while host traffic fails**.
`show bgp evpn summary` reveals no problem. Section §7-A reproduces this condition.

**VXLAN (UDP 4789) reachability** is separate from ICMP for the same reason: an ACL may allow
ICMP/BGP while blocking UDP 4789. VTEP ping and BGP then work while VXLAN traffic is discarded.
An ICMP-only check would PASS, so validate the data plane protocol separately (§7-B).

<br>

## 6. Validation per Lab Scenario

Run the relevant lab checks **immediately after** editing `group_vars` and running
`make build_dc1` / `make build_dc2`, before deployment.

```bash
python3 batfish/preflight.py --labs 3        # Lab 3 only
python3 batfish/preflight.py --labs 2,3      # Lab 2, 3
make preflight                               # Common checks + all Labs 1–6
```

All eleven common checks always run as well.

### Lab 1 — Add VLANs 30/40/50

```bash
make build_dc1 && make build_dc2
python3 batfish/preflight.py --labs 1
```

```
[Lab 1 scenario checks]
  [✔] VLAN 30/40/50 SVI/gateway       All 8 leafs have VLAN 30,40,50 SVIs, with identical anycast GW/VRF across both DCs
  [✔] VLAN 30/40/50 VXLAN VNI mapping  VLAN 30->VNI 10030  VLAN 40->VNI 10040  VLAN 50->VNI 10050
```

- **SVI/gateway:** All eight leafs across both DCs must have `Vlan30`/`Vlan40`/`Vlan50`, in VRF `A`,
  with identical anycast gateway IPs `10.30.30.1`/`10.40.40.1`/`10.50.50.1` in **both DCs**.
  This stretch design requires matching gateway IPs, so editing only one DC's `fabric_services.yml`
  is detected here.
- **VNI mapping:** Verify `mac_vrf_vni_base: 10000` + VLAN ID mappings.
  Different VNIs place the same VLAN in different Layer 2 domains.

### Lab 2 — Integrate Border Leafs

```bash
python3 batfish/preflight.py --labs 2
```

```
[Lab 2 scenario checks]
  [✔] Border Leaf integration           4 Border Leafs rendered: s1-brdr1, s1-brdr2, s2-brdr1, s2-brdr2
  [✔] Border Leaf ↔ DCI core underlay   8 P2P eBGP sessions established (172.16.255.0/24 range)
  [✔] Border Leaf local EVPN overlay    8 EVPN sessions established with spines
```

- **Integration:** Uncomment both `inventory.yml` entries and `BrdrLeafs` to generate `s{n}-brdr*.cfg`.
  If either is omitted, configuration files are missing and this check fails.
- **DCI core underlay:** Validate the `172.16.255.x/31` P2P links created by `core_interfaces`
  and whether all eight eBGP sessions can establish. Missing `core_interfaces` makes this check fail
  while the other integration checks pass, identifying which of the three edit locations was missed.
- **Local EVPN overlay:** Verify sessions between Border Leafs and their local spines.
  Sessions to the opposite DC should **not yet exist**; those belong to Lab 3.

### Lab 3 — Enable EVPN Gateway

```bash
python3 batfish/preflight.py --labs 3
```

```
[Lab 3 scenario checks]
  [✔] EVPN Gateway remote peering       8 inter-DC EBGP_MULTIHOP EVPN sessions established (Loopback0 10.1.0.x ↔ 10.1.0.1xx)
  [✔] EVPN route re-origination markers 'domain remote' appears only on 4 Border Leafs: s1-brdr1, s1-brdr2, s2-brdr1, s2-brdr2
  [✔] Inter-VTEP underlay reachability  s1-leaf1(10.1.1.14) → s2-leaf1(10.1.1.114) has 32 ACCEPTED paths
        s1-leaf1 → s1-spine1 → s1-brdr1 → s1-core1 → s2-core1 → s2-brdr1 → s2-spine1 → s2-leaf1
```

This lab illustrates Batfish's value particularly well.

- **Remote peering:** Verify that inter-DC EVPN sessions created by enabling `evpn_gateway` can establish.
  These are **multihop** eBGP sessions: an underlay path must cross the DCI from `10.1.0.2`
  (s1-brdr1 Loopback0) to `10.1.0.102` (s2-brdr1 Loopback0). Batfish calculates that path,
  predicting session establishment before deployment.
- **Re-origination markers:** Verify `rd evpn domain remote` / `route-target ... domain remote` appear
  **only on Border Leafs**. Appearance on ordinary leafs suggests incorrect `filter.tenants` or node_group placement.
  (Batfish does not model EVPN re-origination itself, so this check inspects configuration text.)
- **VTEP reachability:** Simulate traceroutes from a DC1 leaf VTEP to a DC2 leaf VTEP.
  Full paths (spine → brdr → core → core → brdr → spine → leaf) show whether traffic traverses
  the intended Border Leafs and DCI. The 32 paths represent ECMP combinations of
  two spines × two Border Leafs × two core pairs × two destination MLAG members.

### Lab 4 — New-Tenant, Dedicated VRF per VLAN

```bash
python3 batfish/preflight.py --labs 4
```

```
[Lab 4 scenario checks]
  [✔] VLAN 100/200 SVI/gateway         All 8 leafs have VLAN 100,200 SVIs, with identical anycast GW/VRF across both DCs
  [✔] VLAN 100/200 VXLAN VNI mapping   VLAN 100->VNI 20100  VLAN 200->VNI 20200
  [✔] Tenant VRF separation           All 8 leafs have vrf 100 / vrf 200 instances (a dedicated VRF per VLAN)
  [✔] VRF 100/200 isolation           No route to VLAN 200 subnet (10.200.200.0/24) in the VRF 100 routing table
```

- **SVI/VNI/VRF instances:** As in Lab 1, but expecting VRFs `100`/`200` rather than `A`.
  This catches Lab 4's main pitfall: uncommenting the tenant in `fabric_services.yml` but failing to
  add `New-Tenant` to `filter.tenants` in `fabric.yml`, so **no leaf renders the services**.
  Three checks fail together in that case.
- **VRF isolation:** Inspect the VRF `100` routing table for leaked `10.200.200.0/24` routes.
  This detects accidental VRF connectivity from incorrect route-targets before deployment.
  Checking the same issue with `show` commands requires visiting each leaf after deployment.

### Lab 5 — DCI Core CloudVision Tags

```bash
python3 batfish/preflight.py --labs 5
```

```
[Lab 5 scenario checks]
  [✔] DCI core configuration parsing   Parsing/routing models valid for 4 cores: s1-core1, s1-core2, s2-core1, s2-core2
  [✔] CVP topology tag variables      cv_device_tags enabled: sites/dc1/group_vars/dc1_dci.yml, sites/dc2/group_vars/dc2_dci.yml
```

Lab 5 changes CVP metadata (tags), without changing device configurations, so **Batfish cannot
validate the tags directly**. Instead, check:

- All four core configurations still parse correctly (no accidental configuration changes during tagging).
- `cv_device_tags` is uncommented and active in `dc{n}_dci.yml` (inspect YAML directly).

### Lab 6 — Connectivity Monitoring

```bash
python3 batfish/preflight.py --labs 6
```

```
[Lab 6 scenario checks]
  [✔] Probe source Loopback210        Unique /32 addresses dedicated to VRF A on 4 leafs
        s1-leaf1: 10.255.10.14/32 (vrf A)
        s1-leaf2: 10.255.10.16/32 (vrf A)
        s2-leaf3: 10.255.10.115/32 (vrf A)
        s2-leaf4: 10.255.10.117/32 (vrf A)
  [✔] virtual source-nat pairing       All 4 devices have paired Loopback210 + source-nat configurations
  [✔] Probe path s1-leaf1 → s2-host2    10.255.10.14 → 10.10.10.22 ACCEPTED
  [✔] Probe path s1-leaf2 → s2-host2    10.255.10.16 → 10.10.10.22 ACCEPTED
  [✔] Probe path s2-leaf3 → s1-host1    10.255.10.115 → 10.10.10.11 ACCEPTED
  [✔] Probe path s2-leaf4 → s1-host1    10.255.10.117 → 10.10.10.11 ACCEPTED
```

- **Loopback210:** Check both requirements highlighted by the lab guide: unique per-leaf addresses
  and VRF `A`. Accidentally copying the same `/32` address to two leafs fails this check.
- **source-nat pairing:** `loopback_interfaces` and `virtual_source_nat_vrfs` must be configured together.
  Missing one is common. Compare the sets of devices with Loopback210 and source-nat;
  they must be identical.
- **Probe paths:** Simulate packet delivery from each leaf's probe source to its monitored host.
  This predicts whether `show monitor connectivity` will report `Packet Loss 0%`
  after deployment.

<br>

## 7. Checking the Checker — Self-Tests

An all-PASS report could also come from checks that do nothing. The self-tests confirm
that **deliberately broken configurations actually fail**.

```bash
make preflight_selftest
```

Clone a valid snapshot, inject seven faults into the copies, and verify that the relevant checks fail.
Original repository configurations remain untouched.

| Injected Fault | Expected Result | Actual Result |
|---|---|---|
| Remove remote EVPN peering/`domain remote` from Border Leafs (reproduce incomplete Lab 3) | Two Lab 3 checks FAIL | FAIL — "No inter-DC brdr↔brdr EVPN sessions (uncomment the evpn_gateway block)" |
| Lower MTU from 9214 to 1500 on only one end of a DCI P2P link | L3 link MTU FAIL | FAIL — 1 link with mismatched MTUs |
| Assign the same Loopback0 address to different leafs | Duplicate IPs FAIL | FAIL — 1 duplicate IP, plus 4 BGP sessions fail as a consequence |
| Shut down inter-core DCI links | BGP session establishment FAIL | FAIL — 2 sessions cannot establish (compatibility still PASS) |
| Blackhole remote VTEP `10.1.1.102` to Null0 at the edge (Border Leaf) | VTEP reachability FAIL | FAIL — 6 unreachable combinations. **BGP establishment/EVPN Gateway peering remain PASS** |
| Omit VXLAN (UDP 4789) permit rule from DCI ACL (`DCI-EDGE-IN`) | VXLAN (UDP 4789) reachability + DCI ACL policy FAIL | FAIL — 6 unreachable UDP 4789 combinations hit `1000 deny ip any any`. **ICMP VTEP/BGP establishment remain PASS** |
| Insert `15 deny tcp any any` in the DCI ACL to shadow BGP permit rules | ACL line reachability + DCI ACL policy + BGP establishment FAIL | FAIL — 2 shadowed rules, 16 BGP sessions cannot establish; VTEP reachability also fails as a consequence |

Two additional observations from these scenarios:

- **Duplicate router IDs** fail both duplicate IP checks and BGP compatibility/establishment.
  One mistake appearing in multiple checks is expected.
- **Disabling one DCI core path** still leaves Lab 3's inter-VTEP underlay reachability PASS,
  because `s1-core2 ↔ s2-core2` remains available. This demonstrates that the design's
  **intended redundancy works**; the path count drops from 32 to 16.


<br>

## 7-A. Exercise — Break Connectivity at the Edge and Verify Batfish Detects It

Self-tests modify only snapshot copies. This exercise **creates a fault in the actual lab** to compare
Batfish's pre-deployment detection with what other tools observe after deployment.

### Why This Scenario?

An inter-DC outage where **the control plane is healthy but the data plane fails** is particularly hard to find.
The two planes use different addresses in this fabric.

| | Address Used | Lab Values |
|---|---|---|
| EVPN peering (control plane) | `Loopback0` — router ID | `10.1.0.2` ↔ `10.1.0.102` |
| VXLAN encapsulation (data plane) | `Loopback1` — VTEP | `10.1.1.2` ↔ `10.1.1.102` |

**Blocking only the route to a VTEP address** leaves all BGP sessions `Established` and exchanging
routes, while host traffic disappears. `show bgp evpn summary` shows no problem.

The edge (Border Leafs `s1-brdr1`/`s1-brdr2`) is the fault location because **all inter-DC traffic passes
through it**. Lab 3 EVPN Gateways re-originate routes, so a DC1 leaf sees its local Border Leaf VTEP
(`10.1.1.2`) as the next hop for DC2 hosts. The Border Leaf then re-encapsulates toward
`10.1.1.102` (DC2 Border Leaf VTEP) across the DCI. Verify this on a device:

```
$ ssh s1-leaf1
s1-leaf1# show bgp evpn route-type mac-ip vni 10010

          Network                        Next Hop     ...  Path
 * >Ec    RD: 10.1.0.2:10010 mac-ip 001c.73c0.c627 10.10.10.22
                                       10.1.1.2      ...  65000 65099 65199 65100 65102 i
```

`10.1.1.2` is **DC1's own Border Leaf VTEP**, despite the destination being a DC2 host. Blocking just
`10.1.1.102` at the edge therefore breaks all DC1 ↔ DC2 traffic.

### 1) Inject the Fault — One Incorrect Static Route in `group_vars`

Border Leafs are AVD-managed, so **edit the AVD input file** rather than the device directly,
reproducing how a real configuration error could occur. The block is already present and commented
out under `BrdrLeafs` in `sites/dc1/group_vars/dc1_fabric.yml`; simply uncomment it.

```yaml
    - group: BrdrLeafs
      structured_config:
        router_bgp:
          address_family_ipv4:
            networks:
              - prefix: 10.231.0.2/32
              ...
        static_routes:
          - prefix: 10.1.1.102/32
            interface: 'null0'
```

> Since AVD 6.0.0, `destination_address_prefix` has been renamed to `prefix`. Using the old key
> makes `make build_dc1` fail schema validation immediately.

```bash
make build_dc1
grep "^ip route" sites/dc1/intended/configs/s1-brdr1.cfg
```

```
ip route 0.0.0.0/0 192.168.0.1
ip route 10.1.1.102/32 Null0        <- Injected fault
```

### 2) Before Deployment — Batfish Detects the Fault

```bash
make preflight
```

```
[Common checks]
  [✔] Configuration parsing            All 24 files parsed as ARISTA, 24 nodes
  [✔] Duplicate IPs                    No duplicates except intentionally shared addresses
  [✔] Physical topology                58 L1 links / 624 L3 adjacencies
  [✔] L3 link MTU                      Matching MTUs at both ends of every P2P link with IP addresses
  [✔] BGP session compatibility        All 176 sessions UNIQUE_MATCH
  [✔] BGP session establishment (model) All 176 sessions ESTABLISHED          <- Control plane healthy
  [✘] VTEP reachability                ICMP: 6 unreachable combinations among 6 VTEPs — VXLAN tunnels broken
        s1-brdr1 10.1.1.2  → 10.1.1.102: NULL_ROUTED (s1-brdr1)
        s1-brdr2 10.1.1.2  → 10.1.1.102: NULL_ROUTED (s1-brdr2)
        s1-leaf1 10.1.1.14 → 10.1.1.102: NO_ROUTE (s1-leaf1)
        s1-leaf2 10.1.1.14 → 10.1.1.102: NO_ROUTE (s1-leaf2)
        s1-leaf3 10.1.1.15 → 10.1.1.102: NO_ROUTE (s1-leaf3)
        s1-leaf4 10.1.1.15 → 10.1.1.102: NO_ROUTE (s1-leaf4)
  [✘] VXLAN (UDP 4789) reachability     UDP 4789: 6 unreachable combinations among 6 VTEPs — same cause
  [-] ACL line reachability            No IP ACLs in the snapshot
  [-] DCI ACL policy                   No inbound ACL on 8 Border Leaf DCI-facing interfaces

[Lab 3 scenario checks]
  [✔] EVPN Gateway remote peering       8 inter-DC EBGP_MULTIHOP EVPN sessions established  <- Also healthy
  [✔] Inter-VTEP underlay reachability  s1-leaf1 → s2-leaf1 has 32 ACCEPTED paths            <- Leaf↔leaf still reachable

PASS 27 / FAIL 2 / SKIP 2
```

This output reveals several useful details.

- **`NULL_ROUTED` at the edge:** pinpoints the static route discarding traffic through Null0.
- **`NO_ROUTE` at leafs:** the edge no longer advertises that route into the underlay, so leafs have no route.
  One cause produces different symptoms at different locations.
- **All three BGP checks PASS:** control-plane-only checks cannot detect this fault.
- **Lab 3's leaf↔leaf VTEP check also PASS:** the route to `10.1.1.114` (DC2 leaf VTEP) is unaffected.
  Checking a single representative path is insufficient; examine **all VTEP combinations**.
  The common VTEP reachability check does that.

If you stop here and restore the comments, the fault never reaches devices. Continue below only
to observe what happens if it is deployed.

### 3) After Deployment — Other Checks Miss the Fault

```bash
make deploy_dc1_eapi
```

ANTA results are **identical** to the healthy baseline. The two additional `VerifyRunningConfigDiffs`
failures only report running/startup configuration differences; they do not detect the outage.

```
s1-brdr1  VerifyBGPPeerSession      success
s1-brdr1  VerifyVxlanConfigSanity   success
s1-leaf1  VerifyBGPPeerSession      success
s1-leaf1  VerifyVxlanConfigSanity   success
```

EVPN sessions also appear healthy.

```
s1-brdr1# show bgp evpn summary
  Description   Neighbor    V AS      MsgRcvd MsgSent Up/Down State  PfxRcd
  s2-brdr1      10.1.0.102  4 65199       319     308 01:50:18 <Estab>  51
  s2-brdr2      10.1.0.104  4 65199       317     303 01:50:19 <Estab>  51
```

Yet all cross-DC host connectivity is broken.

```
s1-host1 → s2-host1 VLAN10   vrf 10  -> 10.10.10.21    0 received | 100% packet loss
s1-host1 → s2-host2 VLAN10   vrf 10  -> 10.10.10.22    0 received | 100% packet loss
s1-host1 → s2-host1 VLAN20   vrf 20  -> 10.20.20.21    0 received | 100% packet loss
s1-host1 → s2-host1 VLAN100  vrf 100 -> 10.100.100.21  0 received | 100% packet loss
s1-host1 → s2-host1 VLAN200  vrf 200 -> 10.200.200.21  0 received | 100% packet loss
s1-host1 → local anycast GW   vrf 10  -> 10.10.10.1     5 received | 0% packet loss   <- Intra-DC connectivity healthy
```

The cause is one route in the edge routing table.

```
s1-brdr1# show ip route 10.1.1.102
 S        10.1.1.102/32
           directly connected, Null0
```

### 4) Restore the Original State

Restore the comments in `group_vars` and rebuild. However, `eos_config` **adds missing lines without
removing stale lines**, so if the fault was deployed, explicitly remove the static route from devices.

```bash
# 1) Comment out static_routes in group_vars again
make build_dc1

# 2) If already deployed, remove the route directly from devices
ansible -i sites/dc1/inventory.yml s1-brdr1,s1-brdr2 \
  -m arista.eos.eos_config -a "lines='no ip route 10.1.1.102/32 Null0'"

# 3) Verify
make preflight        # PASS 29 / FAIL 0 / SKIP 2
```

```
s1-brdr1# show ip route 10.1.1.102
 B E      10.1.1.102/32 [20/0]
           via 172.16.255.1, Ethernet4
           via 172.16.255.3, Ethernet5
```

The BGP-learned ECMP routes return, and all host connectivity recovers with 0% loss.

### What This Exercise Demonstrates

| Tool | Detected This Fault? |
|---|---|
| **Batfish preflight** (before deployment) | ✔ `VTEP reachability`, including the cause/location (`s1-brdr1` Null0) |
| Batfish BGP checks | ✘ All 176 sessions healthy (correct, since BGP is healthy) |
| ANTA (after deployment) | ✘ BGP/VXLAN configuration checks all pass |
| `show bgp evpn summary` | ✘ Sessions `Estab`, 51 routes received, no issue |
| Host `ping` | ✔ 100% loss, but **after the outage has occurred** |

Control-plane-only checks have no evidence of this fault. Calculating data plane paths detects it
**before deployment**, which is why Batfish belongs in the pipeline.

<br>

## 7-B. Exercise — DCI Edge ACL: Ping Works but VXLAN Is Blocked

> **Key point:** An ACL that permits ICMP/BGP but blocks VXLAN (UDP 4789) leaves ping and BGP healthy
> while inter-DC host traffic fails. Detect it by **testing UDP 4789**, rather than ICMP alone.

### Traffic Crossing the DCI — What the ACL Must Permit

| Traffic | Port |
|---|---|
| Underlay eBGP (brdr ↔ core), EVPN peering (brdr ↔ remote brdr) | TCP 179 |
| EVPN peer BFD | UDP 4784 |
| VXLAN data plane | UDP 4789 |
| Troubleshooting | ICMP |

### Procedure

Use the commented §7-B block (`DCI-EDGE-IN`) under `BrdrLeafs` in `sites/dc1/group_vars/dc1_fabric.yml`.

| Step | Action | `make build_dc1 && make preflight` Result |
|---|---|---|
| 1. Valid policy | Uncomment the entire block | All PASS (`DCI ACL policy` PASS) |
| 2. Inject fault | Comment out only `sequence: 50` (4789) | `VXLAN (UDP 4789) reachability` ✘ · `DCI ACL policy` ✘ / **`VTEP reachability` (ICMP) ✔ · BGP ✔** |
| 3. Restore | Comment out the entire block again | PASS 29 / SKIP 2 |

At step 2, Batfish identifies the exact cause:

```
  [✘] DCI ACL policy   2 policy violations across 4 interfaces
        s1-brdr1 DCI-EDGE-IN: VXLAN (UDP 4789) expected PERMIT / actual DENY (1000 deny ip any any)
```

> To verify on actual devices, run `make deploy_dc1_cvp` after each step. CVP replaces the full configuration,
> so deploying step 3 removes the ACL cleanly.

### Live Device Results (ATD, cEOS 4.36.0.1F) — Match Batfish Predictions

| Check | Valid Policy | seq 50 Omitted |
|---|---|---|
| `show bgp evpn summary` (s1-brdr1 ↔ s2-brdr1) | Estab | **Estab** |
| VTEP ping `ping 10.1.1.102 source Loopback1` | Success | **Success** |
| ACL counters | `50 permit udp ... 4789` increases | `1000 deny` increases |
| Cross-DC host ping (4 devices × 4 VRFs) | 16/16 | **0/16** |

The bold cells show the trap: routine checks all appear healthy.

### Reference — Rule Ordering Error (Self-Test 7)

Adding `deny tcp any any` at seq 15 in the valid ACL shadows later BGP permit rules.
→ `ACL line reachability` ✘ (2 shadowed rules) · 16 BGP sessions ✘ · VTEP reachability also fails

### Results Overview

| Tool | Detects the Missing VXLAN Rule? |
|---|---|
| Batfish `VXLAN (UDP 4789) reachability` / `DCI ACL policy` | ✔ Before deployment, including the responsible rule |
| Batfish `VTEP reachability` (ICMP), `show bgp`, ANTA BGP, VTEP ping | ✘ |
| Host ping | ✔ After the outage occurs |

> Implementation note: `core_interfaces` has no ACL key, so apply it through `structured_config`
> (`ethernet_interfaces` merge by name). The deny rule omits `log` because cEOS warns that it is unsupported.

<br>

## 8. Add Preflight to the Lab Workflow

Use this sequence in any of Labs 1–6.

```bash
# 0) Once initially (or after an ATD restart)
make bf_install          # After a restart, bf_start alone is usually enough
make bf_start

# 1) After editing group_vars
make build_dc1
make build_dc2

# 2) Pre-deployment validation ★
python3 batfish/preflight.py --labs <lab-number>
#    If any checks FAIL, fix group_vars and repeat from step 1

# 3) Deploy
make deploy_dc1_cvp && make deploy_dc2_cvp     # Or _eapi

# 4) Post-deployment validation
make verify_dc1 && make verify_dc2             # ANTA
#    Check actual host connectivity (ping vrf <n> <ip>)
```

Results are printed to the console and saved to `batfish/reports/preflight_<target>_<timestamp>.md`
(summary table plus check details). This directory and `batfish/snapshots/` contain regenerated outputs
and are listed in `.gitignore`.

<br>

## 9. What Batfish Cannot See

Reliable use requires understanding its limits. These were observed in this lab environment.

- **Whether configurations were deployed:** Batfish reads `intended/configs/` and cannot know whether
  those configurations reached devices. In this repository, all preflight checks once passed while four DCI
  cores remained unconfigured; ANTA detected the resulting BGP failures.
  (`lab guide/batfish-avd-anta-verification-report.md` §5).
- **Detailed EVPN control plane behavior:** It calculates EVPN session establishment but does not model
  Type-2/Type-5 route propagation or Border Leaf re-origination. `domain remote` checks only verify
  the presence of configuration text.
- **Exact VXLAN data plane paths:** It reads VNIs/flood-lists but treats same-subnet host traffic
  (for example, `s1-host1` → `s2-host1`, both in `10.10.10.0/24`) as directly reachable at Layer 2.
  **Do not take host-to-host traceroutes at face value.** In §7-A, Lab 6 probe paths remained
  `ACCEPTED` even during a complete real-world outage.
  Instead, independently validate the prerequisites: **VTEP reachability**, matching VNIs, and EVPN sessions.
  VTEP reachability, rather than host paths, detected the §7-A fault. Final confirmation still requires
  real `ping` tests after deployment.
- **EOS-specific features such as `monitor connectivity` and `ip address virtual source-nat`:** These
  cannot be parsed (known unsupported syntax in §5). Lab 6 therefore checks the supported components,
  including loopback addresses and route reachability.
- **Physical layer:** Miswiring, faulty transceivers, and link flaps are invisible. The §4-2 topology
  reflects intent inferred from interface descriptions, rather than actual cabling.

<br>

## 10. Troubleshooting

**`make bf_start` reports `stopped`**
Check `../batfish-service/logs/batfish_service.log`. `UnsupportedClassVersionError ... class file version 65.0`
means Java is too old (for example, running a recent jar with OpenJDK 17). Rerun `make bf_install`
to download Java 25 into `../batfish-service/jre/`; `batfishctl.sh` uses it. `NoSuchFileException: allinone-bundle.jar`
means installation is incomplete; rerun `make bf_install`. For `OutOfMemoryError`,
try lowering `-Xmx3g` in `batfishctl.sh`.

**Checks stop with `Work terminated abnormally`**
The service restarted or the snapshot path changed. Run `make bf_stop && make bf_start` and retry.

**Configuration parsing reports WARN with unclassified warnings**
An AVD upgrade or newly enabled feature produced syntax Batfish does not recognize. Inspect the lines;
if valid, add a pattern to `KNOWN_UNSUPPORTED` in `batfish/preflight.py`.

**Physical topology warns about interfaces with unknown remote endpoints**
Following §4-2, add a description in the form `..._<remote-device>_<remote-interface>` or add the link
to `L1_OVERRIDES` in `bf_lib.py`.

**BGP establishment FAILs even though sessions establish on live devices**
Batfish could not calculate underlay paths, usually due to incomplete topology (see above).
Conversely, **if Batfish PASSes but actual sessions fail**, suspect a missed deployment or physical fault.
Use ANTA to investigate that operational state.

<br>

## Appendix — Added Repository Files

| Path | Purpose |
|---|---|
| `batfish/install_batfish.sh` | Install JRE + Batfish service + pybatfish (`make bf_install`) |
| `batfish/batfishctl.sh` | Service start/stop/restart/status/log (`make bf_start`, etc.) |
| `batfish/bf_lib.py` | Snapshot builder: normalize configurations, generate `layer1_topology.json`, extract anycast/MLAG information |
| `batfish/preflight.py` | Validator: eleven common checks + Lab 1–6 scenarios, Markdown report generation |
| `batfish/selftest.py` | Seven validator self-tests (`make preflight_selftest`) |
| `sites/dc1/group_vars/dc1_fabric.yml` | Commented `static_routes` block for §7-A and `DCI-EDGE-IN` ACL block for §7-B under `BrdrLeafs` |
| `batfish/snapshots/` | Generated snapshots (gitignored) |
| `batfish/reports/` | Validation reports (gitignored) |

Makefile targets: `bf_install` `bf_start` `bf_stop` `bf_status` `preflight` `preflight_dc1` `preflight_dc2` `preflight_selftest`
