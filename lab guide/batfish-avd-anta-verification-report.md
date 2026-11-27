# Batfish Preflight → AVD Deployment → ANTA Validation → Host Connectivity: Full Execution Record

> This document records an **AVD 6.3.0** run. Results from repeating the Batfish → deployment → ANTA →
> host connectivity workflow, Labs 1–6, and the §7-A fault injection exercise after upgrading to AVD 6.4.0
> are in [`avd-6.4-upgrade-verification.md`](avd-6.4-upgrade-verification.md).

This record applies the preflight workflow from `lab guide/batfish-preflight-guide.md` to an actual ATD lab,
then continues through AVD deployment, ANTA validation, and host connectivity testing.
**Logs below come from actual executions; Korean labels and explanatory text have been translated into English** (some sections are excerpted for length).

- Execution date: 2026-08-22
- Targets: dc1 (`s1-*`) + dc2 (`s2-*`), 24 devices (4 spines, 8 leafs, 4 border leafs, 4 DCI cores, 4 hosts)
- Lab state: **All Labs 1–6 applied** from `evpn-vxlan-labs.md`

| Component | Version |
|---|---|
| Batfish service | `batfish/allinone:latest` (2025.07.07 build), running directly on OpenJDK 17.0.20 |
| pybatfish | 2025.07.07.2423 |
| AVD | 6.3.0 (`pyavd` 6.3.0, `arista.avd` collection 6.3.0) |
| ANTA | 1.8.0 |
| ansible-core | 2.16.14 |
| EOS | 4.36.0.1F (cEOS-lab) |

## Execution Order and Results Overview

| # | Stage | Command | Result |
|---|---|---|---|
| 1 | AVD configuration build | `make build_dc1`, `make build_dc2` | Success (16 device configurations regenerated, failed=0) |
| 2 | **Batfish preflight** | `make preflight` | **PASS 28 / FAIL 0** |
| 3 | AVD deployment (DC1) | `make deploy_dc1_eapi` | Configuration push succeeded; **2 BGP failures** in ANTA |
| 4 | Remediation | `make deploy_dc1_dci`, `make deploy_dc2_dci` | Deployed configurations to 4 DCI cores (changed=1) |
| 5 | AVD deployment (DC2) | `make deploy_dc2_eapi` | Configuration push succeeded |
| 6 | ANTA revalidation | `make verify_dc1` | **All protocol checks passed** (remaining failures caused by the lab environment) |
| 7 | Host connectivity | 32 `ping vrf <n> <ip>` tests | **28 successes + 4 failures** (expected VRF isolation), all matching expectations |
| 8 | Fault scenario (§10) | Inject edge VTEP blackhole → recover | Batfish **detected** it; BGP/ANTA **missed** it; inter-DC traffic had 100% loss |

<br>

## 1. Build AVD Configurations

```
$ make build_dc1
...
PLAY RECAP *********************************************************************
s1-brdr1                   : ok=4    changed=0    unreachable=0    failed=0
s1-brdr2                   : ok=4    changed=0    unreachable=0    failed=0
s1-leaf1                   : ok=4    changed=0    unreachable=0    failed=0
s1-leaf2                   : ok=4    changed=0    unreachable=0    failed=0
s1-leaf3                   : ok=4    changed=0    unreachable=0    failed=0
s1-leaf4                   : ok=4    changed=0    unreachable=0    failed=0
s1-spine1                  : ok=12   changed=0    unreachable=0    failed=0   skipped=1
s1-spine2                  : ok=4    changed=0    unreachable=0    failed=0

$ make build_dc2
...
s2-spine1                  : ok=12   changed=0    unreachable=0    failed=0   skipped=1
(Remaining output equivalent, failed=0)
```

All 16 `sites/dc{1,2}/intended/configs/*.cfg` files are now current. No devices have been
changed at this point.

<br>

## 2. Batfish Preflight — Before Deployment

`make preflight` combines the 16 generated AVD configurations with static configurations for four
DCI cores (`dci_configs/`) and four hosts (`host_configs/`) into a **24-node snapshot** for validation.
No device connections occur.

```
$ make preflight

Snapshot: /home/coder/project/labfiles/atd_avd_l3_dc/batfish/snapshots/dc1-dc2
24 nodes: s1-brdr1, s1-brdr2, s1-core1, s1-core2, s1-host1, s1-host2, s1-leaf1, s1-leaf2, s1-leaf3, s1-leaf4, s1-spine1, s1-spine2, s2-brdr1, s2-brdr2, s2-core1, s2-core2, s2-host1, s2-host2, s2-leaf1, s2-leaf2, s2-leaf3, s2-leaf4, s2-spine1, s2-spine2

[Common checks]
  [✔] Configuration parsing         All 24 files parsed as ARISTA, 24 nodes (61 warnings confirmed as unsupported Batfish syntax)
  [✔] Undefined references          No references to nonexistent ACLs/route-maps/peer-groups/prefix-lists
  [✔] Duplicate IPs                 No duplicates except intentionally shared addresses (7 anycast GWs, 6 shared MLAG VTEPs)
        10.1.1.115: s2-leaf3/s2-leaf4 shared VTEP
        10.1.1.102: s2-brdr1/s2-brdr2 shared VTEP
        10.1.1.114: s2-leaf1/s2-leaf2 shared VTEP
        10.1.1.14: s1-leaf1/s1-leaf2 shared VTEP
        10.1.1.2: s1-brdr1/s1-brdr2 shared VTEP
        10.1.1.15: s1-leaf3/s1-leaf4 shared VTEP
  [✔] Physical topology             58 L1 links / 628 L3 adjacencies, remote endpoints identified for all Ethernet interfaces
  [✔] L3 link MTU                   Matching MTUs at both ends of every P2P link with IP addresses
  [✔] BGP session compatibility     All 176 sessions UNIQUE_MATCH (consistent AS/IP/peer-group)
  [✔] BGP session establishment (model) All 176 sessions ESTABLISHED (including underlay reachability)
  [✔] VTEP reachability             All 6 VTEPs × 12 source nodes = 72 combinations reachable

[Lab 1 scenario checks]
  [✔] VLAN 30/40/50 SVI/gateway      All 8 leafs have VLAN 30,40,50 SVIs, with identical anycast GW/VRF across both DCs
  [✔] VLAN 30/40/50 VXLAN VNI mapping VLAN 30->VNI 10030  VLAN 40->VNI 10040  VLAN 50->VNI 10050

[Lab 2 scenario checks]
  [✔] Border Leaf integration       4 Border Leafs rendered: s1-brdr1, s1-brdr2, s2-brdr1, s2-brdr2
  [✔] Border Leaf ↔ DCI core underlay 8 P2P eBGP sessions established (172.16.255.0/24 range)
  [✔] Border Leaf local EVPN overlay 8 EVPN sessions established with spines

[Lab 3 scenario checks]
  [✔] EVPN Gateway remote peering   8 inter-DC EBGP_MULTIHOP EVPN sessions established (Loopback0 10.1.0.x ↔ 10.1.0.1xx)
  [✔] EVPN route re-origination markers 'domain remote' appears only on 4 Border Leafs: s1-brdr1, s1-brdr2, s2-brdr1, s2-brdr2
  [✔] Inter-VTEP underlay reachability s1-leaf1(10.1.1.14) → s2-leaf1(10.1.1.114) has 32 ACCEPTED paths
        s1-leaf1 → s1-spine1 → s1-brdr1 → s1-core1 → s2-core1 → s2-brdr1 → s2-spine1 → s2-leaf1

[Lab 4 scenario checks]
  [✔] VLAN 100/200 SVI/gateway       All 8 leafs have VLAN 100,200 SVIs, with identical anycast GW/VRF across both DCs
  [✔] VLAN 100/200 VXLAN VNI mapping VLAN 100->VNI 20100  VLAN 200->VNI 20200
  [✔] Tenant VRF separation         All 8 leafs have vrf 100 / vrf 200 instances (a dedicated VRF per VLAN)
  [✔] VRF 100/200 isolation         No route to VLAN 200 subnet (10.200.200.0/24) in the VRF 100 routing table

[Lab 5 scenario checks]
  [✔] DCI core configuration parsing Parsing/routing models valid for 4 cores: s1-core1, s1-core2, s2-core1, s2-core2
  [✔] CVP topology tag variables    cv_device_tags enabled: sites/dc1/group_vars/dc1_dci.yml, sites/dc2/group_vars/dc2_dci.yml (tags themselves are outside Batfish validation — CVP metadata)

[Lab 6 scenario checks]
  [✔] Probe source Loopback210      Unique /32 addresses dedicated to VRF A on 4 leafs
        s1-leaf1: 10.255.10.14/32 (vrf A)
        s1-leaf2: 10.255.10.16/32 (vrf A)
        s2-leaf3: 10.255.10.115/32 (vrf A)
        s2-leaf4: 10.255.10.117/32 (vrf A)
  [✔] virtual source-nat pairing    All 4 devices have paired Loopback210 + source-nat configurations
  [✔] Probe path s1-leaf1 → s2-host2 10.255.10.14 → 10.10.10.22 ACCEPTED
        s1-leaf1 → s2-host2
  [✔] Probe path s1-leaf2 → s2-host2 10.255.10.16 → 10.10.10.22 ACCEPTED
        s1-leaf2 → s2-host2
  [✔] Probe path s2-leaf3 → s1-host1 10.255.10.115 → 10.10.10.11 ACCEPTED
        s2-leaf3 → s1-host1
  [✔] Probe path s2-leaf4 → s1-host1 10.255.10.117 → 10.10.10.11 ACCEPTED
        s2-leaf4 → s1-host1

========================================================================
PASS 28 / FAIL 0 / WARN 0 / SKIP 0
Report: /home/coder/project/labfiles/atd_avd_l3_dc/batfish/reports/preflight_dc1-dc2_20260822_115617.md
========================================================================
```

### What This Stage Verified

- **All 24 configurations parsed as ARISTA:** all 61 warnings came from unsupported EOS-specific syntax
  (`rd evpn domain remote`, `monitor connectivity`, `ip address virtual source-nat`, etc.) and matched
  the previously classified list.
- **All 176 BGP sessions ESTABLISHED in the model:** this checks both configuration consistency and
  calculated underlay reachability to peer addresses, including eight inter-DC multihop EVPN sessions
  between Border Leafs.
- **All 20 Lab 1–6 scenario checks PASS:** verified matching SVI/anycast GW/VNI settings for VLANs
  30/40/50 and 100/200 across DCs, isolated VRFs 100/200, unique per-leaf Lab 6 probe sources,
  and routes to monitored hosts, all before deployment.
- **Inter-DC VTEP paths follow the intended route:** `s1-leaf1(10.1.1.14) → s2-leaf1(10.1.1.114)`
  follows `s1-spine1 → s1-brdr1 → s1-core1 → s2-core1 → s2-brdr1 → s2-spine1 → s2-leaf1`,
  confirming transit through Border Leafs and DCI cores (32 ECMP combinations).

<br>

## 3. AVD Deployment (DC1) — A Problem Preflight Could Not See

```
$ make deploy_dc1_eapi

TASK [load configuration from file] ********************************************
ok: [s1-spine1]
ok: [s1-spine2]
ok: [s1-leaf1] ... ok: [s1-brdr2]        <- changed=0: live configuration already matches intended

PLAY [validate states on EOS devices] ******************************************
TASK [arista.avd.anta_runner : Run ANTA] ***************************************
fatal: [s1-spine1 -> localhost]: FAILED! => {"anta_tests_summary": {
    "devices_with_test_failures": ["s1-brdr1", "s1-brdr2", "s1-leaf1", "s1-leaf2",
                                   "s1-leaf3", "s1-leaf4", "s1-spine1", "s1-spine2"],
    "tests_error": 0, "tests_failed": 26, "tests_passed": 170,
    "tests_skipped": 56, "tests_unset": 0, "total_tests": 252}, ...
```

Of the 26 failures, **two represented a real problem**.

```
s1-brdr1 | VerifyBGPPeerSession | ['Peer: 172.16.255.1 VRF: default - Incorrect session state -
                                    Expected: Established Actual: Active',
                                   'Peer: 172.16.255.3 VRF: default - ... Actual: Active']
s1-brdr2 | VerifyBGPPeerSession | ['Peer: 172.16.255.5 ... Actual: Active',
                                   'Peer: 172.16.255.7 ... Actual: Active']
```

Border Leaf → DCI core eBGP sessions were `Active` (not established), despite Batfish predicting
`ESTABLISHED` for the same sessions. Direct inspection showed:

```
$ ansible -i sites/dc1/inventory.yml dc1_dci -m arista.eos.eos_command \
    -a "commands='show ip interface brief'"

s1-core1 | SUCCESS =>
    Interface       IP Address           Status     Protocol         MTU
    --------------- -------------------- ---------- ------------- ---------
    Management0     192.168.0.102/24     up         up              1500
```

**All four DCI cores had no configuration beyond Management0.** After the ATD restart, `dci_configs/`
had not been deployed. Cores use static configurations outside CVP/eos_designs management and require
a separate `make deploy_dc{n}_dci` run.

> **This illustrates the complementary roles of Batfish and ANTA.** Batfish correctly read the
> `dci_configs/s1-core1.cfg` **file** and predicted that those configurations would establish the sessions.
> It cannot know whether the configurations were actually deployed; ANTA detected that gap.
> Preflight catches configuration mistakes before deployment, but does not replace deployment itself.

<br>

## 4. Remediation — Deploy DCI Core Configurations

```
$ make deploy_dc1_dci
TASK [load configuration from file] ********************************************
changed: [s1-core1]
changed: [s1-core2]
PLAY RECAP *********************************************************************
s1-core1  : ok=2  changed=1  unreachable=0  failed=0
s1-core2  : ok=2  changed=1  unreachable=0  failed=0

$ make deploy_dc2_dci
changed: [s2-core1]
changed: [s2-core2]
s2-core1  : ok=2  changed=1  unreachable=0  failed=0
s2-core2  : ok=2  changed=1  unreachable=0  failed=0
```

Immediately after deployment, Border Leaf sessions established as Batfish predicted.

```
$ ansible -i sites/dc1/inventory.yml s1-brdr1 -m arista.eos.eos_command \
    -a "commands='show ip bgp summary vrf default'"

BGP summary information for VRF default
Router identifier 10.1.0.2, local AS number 65099
  Description              Neighbor     V AS       MsgRcvd MsgSent InQ OutQ Up/Down State  PfxRcd
  s1-spine1_Ethernet7      10.255.0.4   4 65000        148     145   0    0 01:47:38 Estab  7
  s1-spine2_Ethernet7      10.255.0.6   4 65000        146     142   0    0 01:47:38 Estab  7
  s1-core1 VRF Default     172.16.255.1 4 65501          9      14   0    0 00:00:11 Estab  11
  s1-core2 VRF Default     172.16.255.3 4 65501          9      10   0    0 00:00:11 Estab  11
  s1-brdr2_Vlan4093        192.1.1.3    4 65099        139     138   0    0 01:47:37 Estab  21
```

Inter-DC EVPN Gateway remote peering (Lab 3) also recovered.

```
$ ansible -i sites/dc1/inventory.yml s1-brdr1 -m arista.eos.eos_command \
    -a "commands='show bgp evpn summary'"

BGP summary information for VRF default
Router identifier 10.1.0.2, local AS number 65099
  Description          Neighbor   V AS       MsgRcvd MsgSent InQ OutQ Up/Down State  PfxRcd
  s1-spine1_Loopback0  10.1.0.10  4 65000        292     314   0    0 01:50:01 Estab  92
  s1-spine2_Loopback0  10.1.0.12  4 65000        297     267   0    0 01:50:01 Estab  92
  s2-brdr1             10.1.0.102 4 65199         94      94   0    0 00:02:28 Estab  72
  s2-brdr2             10.1.0.104 4 65199         95      88   0    0 00:02:29 Estab  72
```

Sessions to `10.1.0.102`/`10.1.0.104` (remote DC Border Leafs) show `Estab`: these are the same
sessions Batfish predicted as eight established `EBGP_MULTIHOP` EVPN sessions during preflight.

<br>

## 5. AVD Deployment (DC2)

```
$ make deploy_dc2_eapi

TASK [load configuration from file] ********************************************
ok: [s2-spine1] ... ok: [s2-brdr2]       <- changed=0

PLAY RECAP *********************************************************************
s2-brdr1 ~ s2-spine2         : ok=2  changed=0  unreachable=0  failed=0
```

<br>

## 6. ANTA Post-Deployment Validation

Results after redeploying DCI core configurations and rerunning validation:

```
$ make verify_dc1
TASK [arista.avd.anta_runner : Run ANTA] ***************************************
{"anta_tests_summary": {"devices_with_test_errors": [],
  "tests_error": 0, "tests_failed": 24, "tests_passed": 172,
  "tests_skipped": 56, "tests_unset": 0, "total_tests": 252}}
```

| | DC1 | DC2 |
|---|---|---|
| Total tests | 252 | 252 |
| Passed | 172 | 172 |
| Failed | 24 | 24 |
| Skipped | 56 | 56 |

### Passed Tests (DC1 Shown; DC2 Identical)

`VerifyAgentLogs`×8; `VerifyBGPPeerSession`×8; `VerifyCoredump`×8; `VerifyIllegalLACP`×6; `VerifyInterfaceDiscards`×8; `VerifyInterfaceErrDisabled`×8; `VerifyInterfaceErrors`×8; `VerifyInterfaceUtilization`×8; `VerifyInterfacesStatus`×8; `VerifyLLDPNeighbors`×8; `VerifyMaintenance`×8; `VerifyMlagConfigSanity`×6; `VerifyMlagInterfaces`×6; `VerifyMlagStatus`×6; `VerifyNTP`×8; `VerifyPortChannels`×6; `VerifyReachability`×8; `VerifyReloadCause`×8; `VerifyRoutingProtocolModel`×8; `VerifyRunningConfigDiffs`×8; `VerifySTPCounters`×8; `VerifyVxlanConfigSanity`×6; `VerifyZeroTouch`×8

All protocol/design checks passed, including:

- `VerifyBGPPeerSession` ×8 — the failures from section 3; all devices pass after DCI deployment.
- `VerifyVxlanConfigSanity` ×6 — VXLAN/VNI configuration consistency.
- `VerifyMlagStatus`/`VerifyMlagInterfaces`/`VerifyMlagConfigSanity` ×6 each — MLAG state.
- `VerifyRunningConfigDiffs` ×8 — **device running-config matches AVD intended configuration exactly**.
- `VerifyInterfacesStatus`/`VerifyLLDPNeighbors` ×8 — interface/neighbor state.
- `VerifyReachability` ×8 — management reachability.

### Remaining 24 Failures — All Caused by the Lab Environment

| Test | Count | Actual Message | Cause |
|---|---|---|---|
| `VerifyFileSystemUtilization` | 8 | `overlay 60G 46G 15G 77% / - Expected: 75% Actual: 77%` | cEOS containers **share the ATD host filesystem**, rather than having switch disks |
| `VerifyMemoryUtilization` | 8 | `high memory usage - Expected: < 75% Actual: 92.59%` | Likewise reports the host's memory usage directly |
| `VerifyLoggingErrors` | 8 | `%HARDWARE-0-SYSTEM_IDENTIFICATION_FAILED: Failed to identify this system` | Always logged at boot because cEOS-lab has no physical hardware |

These are **cEOS container environment characteristics**, rather than configuration or fabric failures.
They do not occur on physical switches. The 56 skipped checks have the same explanation:
`VerifyEnvironmentCooling`, `VerifyEnvironmentPower`, `VerifyTemperature`, `VerifyInventory`, etc. require physical sensors.

<br>

## 7. Host Connectivity Validation

Host VLAN SVIs reside in matching local VRFs (`10`/`20`/`100`/`200`), so always use
`ping vrf <n> <ip>`. Eight tests on each of four hosts give 32 tests total.

**Expected** indicates whether the design should permit or block traffic; **Result** is the actual ping
outcome. VRF isolation works correctly when both expected and actual results are `Failure`.

### DC1 → DC2

| Source Host | Test | VRF → Destination | Received | Loss | Expected | Result |
|---|---|---|---|---|---|---|
| `s1-host1` | → s2-host1 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → s2-host1 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → s2-host2 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.22` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → s2-host2 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.22` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → s2-host1 VLAN20 (inter-DC stretch) | `vrf 20 -> 10.20.20.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → s2-host1 VLAN20 (inter-DC stretch) | `vrf 20 -> 10.20.20.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → s2-host1 VLAN100 (New-Tenant VRF 100) | `vrf 100 -> 10.100.100.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → s2-host1 VLAN100 (New-Tenant VRF 100) | `vrf 100 -> 10.100.100.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → s2-host1 VLAN200 (New-Tenant VRF 200) | `vrf 200 -> 10.200.200.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → s2-host1 VLAN200 (New-Tenant VRF 200) | `vrf 200 -> 10.200.200.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → local anycast GW VLAN10 | `vrf 10 -> 10.10.10.1` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → local anycast GW VLAN10 | `vrf 10 -> 10.10.10.1` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → s2-host1 VLAN20 from VRF10 (via leaf VRF A) | `vrf 10 -> 10.20.20.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host2` | → s2-host1 VLAN20 from VRF10 (via leaf VRF A) | `vrf 10 -> 10.20.20.21` | 5 received | 0% packet loss | Success | Success |
| `s1-host1` | → s2-host1 VLAN200 from VRF100 (VRF isolation) | `vrf 100 -> 10.200.200.21` | 0 received | 100% packet loss | Failure | Failure |
| `s1-host2` | → s2-host1 VLAN200 from VRF100 (VRF isolation) | `vrf 100 -> 10.200.200.21` | 0 received | 100% packet loss | Failure | Failure |

### DC2 → DC1

| Source Host | Test | VRF → Destination | Received | Loss | Expected | Result |
|---|---|---|---|---|---|---|
| `s2-host1` | → s1-host1 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → s1-host1 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → s1-host2 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.12` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → s1-host2 VLAN10 (inter-DC stretch) | `vrf 10 -> 10.10.10.12` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → s1-host1 VLAN20 (inter-DC stretch) | `vrf 20 -> 10.20.20.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → s1-host1 VLAN20 (inter-DC stretch) | `vrf 20 -> 10.20.20.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → s1-host1 VLAN100 (New-Tenant VRF 100) | `vrf 100 -> 10.100.100.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → s1-host1 VLAN100 (New-Tenant VRF 100) | `vrf 100 -> 10.100.100.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → s1-host1 VLAN200 (New-Tenant VRF 200) | `vrf 200 -> 10.200.200.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → s1-host1 VLAN200 (New-Tenant VRF 200) | `vrf 200 -> 10.200.200.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → local anycast GW VLAN10 | `vrf 10 -> 10.10.10.1` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → local anycast GW VLAN10 | `vrf 10 -> 10.10.10.1` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → s1-host1 VLAN20 from VRF10 (via leaf VRF A) | `vrf 10 -> 10.20.20.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host2` | → s1-host1 VLAN20 from VRF10 (via leaf VRF A) | `vrf 10 -> 10.20.20.11` | 5 received | 0% packet loss | Success | Success |
| `s2-host1` | → s1-host1 VLAN200 from VRF100 (VRF isolation) | `vrf 100 -> 10.200.200.11` | 0 received | 100% packet loss | Failure | Failure |
| `s2-host2` | → s1-host1 VLAN200 from VRF100 (VRF isolation) | `vrf 100 -> 10.200.200.11` | 0 received | 100% packet loss | Failure | Failure |

### Interpreting the Results

- **Cross-DC VXLAN stretch works for all four VLANs:** VLANs 10/20 (`ATD_DC`, VRF `A`) and
  VLANs 100/200 (`New-Tenant`, VRFs `100`/`200`) all reach the opposite DC with 0% loss.
  This requires Lab 2 (Border Leafs), Lab 3 (EVPN Gateway), and Lab 4 (New-Tenant) to work together.
- **VRF isolation works:** all four tests from VRF `100` to VRF `200` addresses (`10.200.200.x`)
  show 100% loss. This **expected failure** matches Batfish's pre-deployment finding:
  "No route to 10.200.200.0/24 in the VRF 100 routing table."
- **VRF 10 → VLAN 20 succeeds:** host VRFs are separate, but VLANs 10/20 share leaf VRF `A`,
  allowing communication through the leaf. This differs from VLANs 100/200.

<br>

## 8. Lab 6 — Verify Connectivity Monitor Operation

The probe Batfish predicted as `Probe path s1-leaf1 → s2-host2: 10.255.10.14 → 10.10.10.22 ACCEPTED`
also works on actual devices.

```
$ ansible -i sites/dc1/inventory.yml s1-leaf1 -m arista.eos.eos_command \
    -a "commands='show monitor connectivity'"

VRF: A
Host: s2-host2
Payload size: 56
ICMP ping count: 5
Network statistics:
IP Address  Local Interface Latency   Jitter Packet Loss Probe Error
----------- --------------- ------- -------- ----------- -----------
10.10.10.22 Loopback210     12.2 ms 0.637 ms          0% n/a
```

```
$ ansible -i sites/dc2/inventory.yml s2-leaf3 -m arista.eos.eos_command \
    -a "commands='show monitor connectivity'"

VRF: A
Host: s1-host1
Network statistics:
IP Address  Local Interface   Latency   Jitter Packet Loss Probe Error
----------- --------------- --------- -------- ----------- -----------
10.10.10.11 Loopback210     10.954 ms 0.577 ms          0% n/a
```

`Local Interface` showing `Loopback210` confirms that the dedicated per-leaf source address and
`virtual_source_nat_vrfs` from Lab 6 work as intended. Both directions show `Packet Loss 0%`.

<br>

## 9. Validator Self-Tests

An all-PASS result is meaningful only if the checker can detect faults. These results come from
cloning a valid snapshot and injecting faults into the copies only (`make preflight_selftest`).

| Injected Fault | Result |
|---|---|
| Remove remote EVPN peering/`domain remote` from Border Leafs | ✔ Two Lab 3 checks FAIL — "No inter-DC brdr↔brdr EVPN sessions (uncomment the evpn_gateway block)" |
| Lower MTU from 9214 to 1500 on one end of a DCI P2P link | ✔ L3 link MTU FAIL — 1 mismatched link |
| Assign the same Loopback0 address to different leafs | ✔ Duplicate IPs FAIL + 4 BGP session failures as a consequence |
| Shut down one inter-core DCI link | ✔ 2 BGP establishment failures (compatibility still PASS). VTEP reachability stays PASS while paths drop from 32 to 16, confirming **redundancy works** |


<br>

## 10. Additional Scenario — Break Inter-DC Connectivity at the Edge and Compare Detection

Sections 1–9 verified a healthy network. This section **deliberately injects a fault and compares each
tool's detection ability**. The fault was applied to the actual lab and fully reverted afterward.

### Scenario Design

A particularly difficult inter-DC failure is **a healthy control plane with a broken data plane**.
The two planes use different addresses in this fabric.

| | Address Used | Value |
|---|---|---|
| EVPN peering (control plane) | `Loopback0` — router ID | `10.1.0.2` ↔ `10.1.0.102` |
| VXLAN encapsulation (data plane) | `Loopback1` — VTEP | `10.1.1.2` ↔ `10.1.1.102` |

The edge (Border Leafs) was chosen because all inter-DC traffic crosses it. Lab 3 EVPN Gateways
re-originate routes, so DC1 leafs see **their own DC's Border Leaf VTEP** as next hop for DC2 hosts,
rather than the actual DC2 leaf.

```
$ ansible -i sites/dc1/inventory.yml s1-leaf1 -m arista.eos.eos_command \
    -a "commands='show bgp evpn route-type mac-ip vni 10010'"

          Network                        Next Hop     ...  Path
 * >Ec    RD: 10.1.0.2:10010 mac-ip 001c.73c0.c627 10.10.10.22
                                       10.1.1.2      ...  65000 65099 65199 65100 65102 i
```

`10.10.10.22` is DC2's `s2-host2`, but its next hop is `10.1.1.2` (DC1 Border Leaf VTEP).
That Border Leaf re-encapsulates toward `10.1.1.102` (DC2 Border Leaf VTEP) across the DCI.
Thus, **blocking only `10.1.1.102` at the edge** breaks all DC1 ↔ DC2 connectivity.

### Fault Injection — One Route in `group_vars`

Because Border Leafs are AVD-managed, the AVD input was changed rather than editing devices directly:
the `BrdrLeafs` block in `sites/dc1/group_vars/dc1_fabric.yml`, normally prepared as a commented example.

```yaml
      structured_config:
        static_routes:
          - prefix: 10.1.1.102/32
            interface: 'null0'
```

```
$ make build_dc1
$ grep "^ip route" sites/dc1/intended/configs/s1-brdr1.cfg
ip route 0.0.0.0/0 192.168.0.1
ip route 10.1.1.102/32 Null0
```

> AVD 6.0.0 renamed `destination_address_prefix` to `prefix`. The old key causes schema validation
> to fail during `make build_dc1`; this error was encountered while preparing the scenario.

### Before Deployment — Batfish Results

```
$ make preflight

[Common checks]
  [✔] BGP session compatibility        All 176 sessions UNIQUE_MATCH
  [✔] BGP session establishment (model) All 176 sessions ESTABLISHED           <- Control plane healthy
  [✘] VTEP reachability                6 unreachable combinations among 6 VTEPs — VXLAN tunnels broken
        s1-brdr1 10.1.1.2  → 10.1.1.102: NULL_ROUTED (s1-brdr1)
        s1-brdr2 10.1.1.2  → 10.1.1.102: NULL_ROUTED (s1-brdr2)
        s1-leaf1 10.1.1.14 → 10.1.1.102: NO_ROUTE (s1-leaf1)
        s1-leaf2 10.1.1.14 → 10.1.1.102: NO_ROUTE (s1-leaf2)
        s1-leaf3 10.1.1.15 → 10.1.1.102: NO_ROUTE (s1-leaf3)
        s1-leaf4 10.1.1.15 → 10.1.1.102: NO_ROUTE (s1-leaf4)

[Lab 3 scenario checks]
  [✔] EVPN Gateway remote peering       8 inter-DC EBGP_MULTIHOP EVPN sessions established  <- Also healthy
  [✔] Inter-VTEP underlay reachability  s1-leaf1 → s2-leaf1 has 32 ACCEPTED paths           <- Leaf↔leaf still reachable

PASS 27 / FAIL 1 / WARN 0 / SKIP 0
```

- **`NULL_ROUTED` at the edge, `NO_ROUTE` at leafs:** one cause produces location-dependent symptoms.
  The edge discards traffic via its Null0 static route, while leafs have no route because the edge
  no longer advertises it into the underlay.
- **All three BGP checks pass:** sessions really are healthy, so this is correct. Control-plane-only
  checks cannot detect this kind of fault.
- **Lab 3's leaf↔leaf VTEP check also passes:** the route to `10.1.1.114` (DC2 leaf VTEP) was not blocked.
  The scenario demonstrated why checking one representative path is insufficient and **all VTEP
  combinations** must be checked, motivating the common `VTEP reachability` check.

### After Deployment — Other Tools' Responses

The fault was then deployed to observe the operational results.

```
$ make deploy_dc1_eapi
changed: [s1-brdr1]
changed: [s1-brdr2]

{"anta_tests_summary": {"tests_failed": 26, "tests_passed": 170, "tests_skipped": 56, "total_tests": 252}}
```

ANTA reported two more failures than the healthy baseline of 24. Both were `VerifyRunningConfigDiffs`,
which report running/startup configuration differences rather than detecting the outage.

```
s1-brdr1 -> ['--- flash:/startup-config
             +++ system:/running-config
              ip route 0.0.0.0/0 192.168.0.1
             +ip route 10.1.1.102/32 Null0']
```

All protocol checks pass.

```
s1-brdr1  VerifyBGPPeerSession      success
s1-brdr1  VerifyVxlanConfigSanity   success
s1-leaf1  VerifyBGPPeerSession      success
s1-leaf1  VerifyVxlanConfigSanity   success
```

EVPN sessions also appear healthy, exchanging 51 routes each.

```
$ ansible -i sites/dc1/inventory.yml s1-brdr1 -m arista.eos.eos_command \
    -a "commands='show bgp evpn summary'"

  Description   Neighbor    V AS      MsgRcvd MsgSent Up/Down State  PfxRcd
  s2-brdr1      10.1.0.102  4 65199       319     308 01:50:18 Estab   51
  s2-brdr2      10.1.0.104  4 65199       317     303 01:50:19 Estab   51
```

Yet all inter-DC host connectivity is broken.

| Test | VRF → Destination | Received | Loss |
|---|---|---|---|
| → s2-host1 VLAN10 | `vrf 10 -> 10.10.10.21` | 0 received | 100% packet loss |
| → s2-host2 VLAN10 | `vrf 10 -> 10.10.10.22` | 0 received | 100% packet loss |
| → s2-host1 VLAN20 | `vrf 20 -> 10.20.20.21` | 0 received | 100% packet loss |
| → s2-host1 VLAN100 | `vrf 100 -> 10.100.100.21` | 0 received | 100% packet loss |
| → s2-host1 VLAN200 | `vrf 200 -> 10.200.200.21` | 0 received | 100% packet loss |
| → Local anycast GW | `vrf 10 -> 10.10.10.1` | 5 received | **0% packet loss** |

The final row matters: **intra-DC** connectivity works, while **inter-DC** traffic fails.
The cause is one route in the edge routing table.

```
s1-brdr1# show ip route 10.1.1.102
 S        10.1.1.102/32
           directly connected, Null0
```

### Recovery

The comments in `group_vars` were restored and configurations rebuilt. The static route was explicitly
removed from devices because `eos_config` adds missing lines without removing stale ones.

```
$ ansible -i sites/dc1/inventory.yml s1-brdr1,s1-brdr2 \
    -m arista.eos.eos_config -a "lines='no ip route 10.1.1.102/32 Null0'"
s1-brdr1 | CHANGED
s1-brdr2 | CHANGED

s1-brdr1# show ip route 10.1.1.102
 B E      10.1.1.102/32 [20/0]
           via 172.16.255.1, Ethernet4
           via 172.16.255.3, Ethernet5
```

BGP-learned ECMP paths returned, and all 32 host tests returned to the section 7 results:
28 successes with 0% loss and 4 expected VRF isolation failures with 100% loss.

### Detection Results by Tool

| Tool | Stage | Detection |
|---|---|---|
| **Batfish `VTEP reachability`** | Before deployment | **Detected**, including cause/location (`s1-brdr1` Null0) |
| Batfish BGP compatibility/establishment | Before deployment | Missed — all 176 sessions reported healthy (correctly) |
| Batfish Lab 3 leaf↔leaf VTEP paths | Before deployment | Missed — checked only an unaffected path |
| ANTA `VerifyBGPPeerSession` | After deployment | Missed — passed |
| ANTA `VerifyVxlanConfigSanity` | After deployment | Missed — passed |
| `show bgp evpn summary` | After deployment | Missed — `Estab`, 51 received routes |
| Host `ping` | After deployment | Detected — 100% loss, but **after the outage occurred** |

Control-plane-only checks have no evidence of this fault. A check that calculates data plane paths
detects it before deployment; this is why Batfish belongs in the pipeline.

<br>

## 11. Conclusions

1. **Preflight is effective.** Before deployment, all 24 device configurations were simulated to verify
   establishment of 176 BGP sessions, inter-DC VTEP paths, VRF isolation, MTU consistency, and duplicate IPs.
   Predictions matched post-deployment ANTA and actual ping results.
2. **Preflight does not replace deployment verification.** Four DCI cores had not been configured,
   which configuration-only analysis could not detect. ANTA caught the omission.
3. **The tools validate each other's findings.** Batfish predicted no route to `10.200.200.0/24` in VRF 100,
   matching actual 100% ping loss. Its `ACCEPTED` probe paths matched
   `show monitor connectivity` showing `0% loss`.
4. **Separate lab environment effects from fabric issues.** All 24 remaining ANTA failures came from
   cEOS container characteristics: shared host filesystem/memory and absent physical hardware.
5. **Control plane checks alone are insufficient.** In §10, an edge VTEP blackhole left BGP/EVPN sessions
   and ANTA checks healthy while inter-DC connectivity failed completely. Only the data plane
   `VTEP reachability` check detected this before deployment.

Related documents: [Batfish Preflight Guide](batfish-preflight-guide.md) · [EVPN VXLAN Labs](evpn-vxlan-labs.md)
