# AVD 6.3.0 → 6.4.0 Upgrade Verification Record

The original lab materials targeted AVD 6.3.0. This record covers rerunning the README's initial setup procedure
and every `lab guide` scenario from scratch with **AVD 6.4.0** in a fresh ATD lab, then verifying results on real devices.
Documentation errors and environment issues found during verification were fixed in the same commit (see "Changes Made" below).

| Item | Value |
|---|---|
| Date | 2026-11-01 |
| AVD | `arista.avd` collection 6.4.0, `pyavd` 6.4.0 |
| Installed dependencies | `pyavd-utils` 0.0.7 (pyavd 6.4.0 pins `==0.0.7`), `anta` 1.10.0, `arista.cvp` 3.12.0 |
| Ansible | ansible-core 2.16.14 |
| Devices | cEOS-lab 4.36.0.1F, 24 devices (per DC: 2 spines · 4 leafs · 2 border leafs · 2 cores · 2 hosts) + CVP |
| Batfish | `batfish/allinone:latest` (2026.08.27 build), Temurin JRE 25.0.5 |
| EOS MCP Server | `@aristanetworks/eos-mcp-server` 0.6.1-beta |

<br>

## Results Overview

| Stage | Command | Result |
|---|---|---|
| Environment installation | `ansible-galaxy collection install arista.avd:==6.4.0 arista.cvp:==3.12.0`, `pip install "pyavd[ansible-collection]==6.4.0"` | Successful |
| Build | `make build_dc1`, `make build_dc2` | All 16 devices succeeded without warnings. **`intended/configs/*.cfg` and `structured_configs/*.yml` were byte-for-byte identical to 6.3.0 outputs** |
| DCI deployment | `make deploy_dc1_dci`, `make deploy_dc2_dci` | Applied to 4 cores |
| Fabric deployment | `make deploy_dc1_cvp`, `make deploy_dc2_cvp` | Change controls automatically created/executed; applied to 16 devices |
| Host deployment | `make deploy_dc1_host_cvp`, `make deploy_dc2_host_cvp` | Applied to 4 hosts |
| Lab 1 | VLANs 30/40/50 | VNI 10030/10040/10050 mappings verified on all 8 leafs |
| Lab 2 | Border Leaf integration | brdr ↔ spine EVPN and brdr ↔ core IPv4 eBGP all `Established` |
| Lab 3 | EVPN Gateway | brdr ↔ remote brdr EVPN sessions `Established`; `domain remote` only on 4 brdrs; cross-DC ping 0% loss |
| Lab 4 | New-Tenant, VRF 100/200 | VLAN 100/200 cross-DC ping 0% loss; VRF 100 → 200 ping fails as intended; VRF 10 → 20 succeeds through the leaf |
| Lab 5 | DCI core CVP tags | Deployed with `-e cv_run_change_control=true`; verified `topology_hint_type=core`, `topology_hint_network_type=wan` on all 4 cores in CVP |
| Lab 6 | Connectivity Monitor | s1-leaf1/2 → s2-host2 and s2-leaf3/4 → s1-host1 all use `Loopback210`, 0% loss |
| ANTA | `make verify_dc1`, `make verify_dc2`, `make deploy_dc1_eapi` | Of 252 checks per DC: **180 passed / 16 failed / 56 skipped**. All 16 failures stem from the cEOS environment |
| Batfish | `make preflight`, `make preflight_selftest` | **PASS 28 / FAIL 0**, all injected self-test faults detected |
| Batfish §7-A | Inject edge VTEP blackhole → deploy → recover | Reproduced as documented (below) |
| EOS MCP | `./mcp/install.sh`, `probe`, `mcp/topology.py` | 24/24 responding, 62 LLDP links, BGP `Established` on 34/34 L3/DCI links |

<br>

## 1. Build — No Configuration Differences from 6.3.0

After rebuilding with AVD 6.4.0, `git diff` showed **no changes to device or structured configurations**.
Only 16 `documentation/devices/*.md` files changed, reflecting documentation template presentation updates.

- Added `Maximum-accepted-routes` and `Maximum-advertised-routes` columns to BGP Neighbors tables.
- Standardized `Routing Enabled` values from `false` to `False`.

Thus, existing `group_vars` work unchanged with 6.4.0, and redeploying 6.4.0 outputs to a lab already deployed
with 6.3.0 makes no device configuration changes.

<br>

## 2. Per-Lab Verification

### Lab 3 — Stitching Boundary (Including Documentation Corrections)

On `s2-leaf1`, the Type-2 route for `s1-host1` (`10.10.10.11`) has both an RD and next hop belonging to **DC2's own Border Leaf**.

```
s2-leaf1# show bgp evpn route-type mac-ip 10.10.10.11 detail
BGP routing table entry for mac-ip 001c.73c0.c616 10.10.10.11, Route Distinguisher: 10.1.0.102:10010
  65100 65199 65099 65000 65001
    10.1.1.102 from 10.1.0.112 (10.1.0.112)
```

The reverse direction is symmetric. `s1-leaf1` sees `s2-host1` (`10.10.10.21`) with next hop `10.1.1.2` (`s1-brdr1`/`s1-brdr2`).
Within DC1, `s1-leaf3` sees the `s1-host1` route with its original RD (`10.1.0.14:10010`).

Step 5 of Lab 3 in `evpn-vxlan-labs.md` previously stated that the DC2 leaf next hop was `10.1.1.2`/`10.1.1.4` (DC1 Border Leafs).
That contradicted actual behavior and `batfish-preflight-guide.md` §7-A. There is also no VTEP at `10.1.1.4`:
`s1-brdr1`/`s1-brdr2` are an MLAG pair sharing VTEP `10.1.1.2`. Step 5 was corrected using actual output.

### Host Connectivity

| Source | Command | Result | Expected |
|---|---|---|---|
| s1-host1 | `ping vrf 10 10.10.10.21` | 0% loss | Success |
| s1-host2 | `ping vrf 10 10.10.10.22` | 0% loss | Success |
| s2-host2 | `ping vrf 10 10.10.10.12` | 0% loss | Success |
| s1-host1 | `ping vrf 20 10.20.20.21` | 0% loss | Success |
| s1-host1 | `ping vrf 100 10.100.100.21` | 0% loss | Success |
| s1-host1 | `ping vrf 200 10.200.200.21` | 0% loss | Success |
| s1-host2 | `ping vrf 100 10.100.100.22` / `vrf 200 10.200.200.22` | 0% loss | Success |
| s1-host1 | `ping vrf 100 10.100.100.12` (same DC, different leaf pair) | 0% loss | Success |
| s1-host1 | `ping vrf 10 10.20.20.11` (VLAN10 → VLAN20 through leaf VRF A) | 0% loss | Success |
| s1-host1 | `ping vrf 100 10.200.200.11` (VRF 100 → 200) | 100% loss | **Failure is expected** |

### Lab 6 — Connectivity Monitor

```
s1-leaf1  10.10.10.22 Loopback210  8.324 ms 0.411 ms  0%
s1-leaf2  10.10.10.22 Loopback210  9.226 ms 0.206 ms  0%
s2-leaf3  10.10.10.11 Loopback210  8.953 ms 0.344 ms  0%
s2-leaf4  10.10.10.11 Loopback210  8.705 ms 0.319 ms  0%
```

<br>

## 3. ANTA — AVD 6.4.0 + ANTA 1.10.0

pyavd 6.4.0 requires `anta>=1.8.0`, so installation without a separate pin pulled ANTA 1.10.0. The `arista.avd.anta_runner`
role worked unchanged, as did the catalogs (`sites/dc{n}/anta/avd_catalogs/`).

| Test | Count (Per DC) | Cause |
|---|---|---|
| `VerifyMemoryUtilization` | 8 | cEOS reports the ATD host's memory usage directly (91–92%) |
| `VerifyLoggingErrors` | 8 | `%HARDWARE-0-SYSTEM_IDENTIFICATION_FAILED`, always logged during cEOS boot |

All BGP, interface, MLAG, and VXLAN/VNI tests passed. The eight `VerifyFileSystemUtilization` failures recorded for 6.3.0
did not occur because this lab host's disk utilization was below the 75% threshold (unrelated to configuration).

<br>

## 4. Batfish — Installation Issue and Resolution

**Issue:** After `make bf_install`, `make bf_start` ended with `stopped`. The log showed:

```
java.lang.UnsupportedClassVersionError: org/batfish/allinone/Main has been compiled by a more recent version of
the Java Runtime (class file version 65.0), this version of the Java Runtime only recognizes class file versions up to 61.0
```

Since the 2026-08 builds, `batfish/allinone:latest` requires Java 21 or later (class file 65), but the installer used apt's
`default-jre-headless` (OpenJDK 17 on Debian 12). The image includes Java 25, but its Ubuntu 26.04 base requires
glibc 2.38, so that JRE cannot run on the ATD host (glibc 2.36).

**Resolution:** Updated `install_batfish.sh` to download Eclipse Temurin JRE 25 into `../batfish-service/jre/`, and
`batfishctl.sh` to prefer that JRE. Results then matched the existing documentation.

```
[Common checks]
  [✔] Configuration parsing         All 24 files parsed as ARISTA, 24 nodes (61 warnings confirmed as unsupported Batfish syntax)
  [✔] Physical topology             58 L1 links / 628 L3 adjacencies
  [✔] BGP session compatibility     All 176 sessions UNIQUE_MATCH
  [✔] BGP session establishment (model)  All 176 sessions ESTABLISHED
  [✔] VTEP reachability             All 6 VTEPs × 12 source nodes = 72 combinations reachable
...
PASS 28 / FAIL 0 / WARN 0 / SKIP 0
```

### §7-A Fault Injection Lab

| Stage | Result |
|---|---|
| Uncomment `static_routes` → `make build_dc1` | Generates `ip route 10.1.1.102/32 Null0` |
| `make preflight` | **PASS 27 / FAIL 1** — only `VTEP reachability` fails. brdr reports `NULL_ROUTED`, leaf reports `NO_ROUTE` |
| `make deploy_dc1_eapi` | ANTA results unchanged from before the fault (only 2 additional `VerifyRunningConfigDiffs` failures) |
| `s1-brdr1# show bgp evpn summary` | s2-brdr1/2 `Estab`, 51 received prefixes |
| s1-host1 → s2-host1/s2-host2 (vrf 10, 100) | 100% loss. Local GW `10.10.10.1` has 0% loss |
| Recovery (restore `group_vars`, build, `no ip route 10.1.1.102/32 Null0`) | `make preflight` PASS 28; route returns to BGP ECMP (`172.16.255.1`/`.3`); cross-DC ping 0% loss |

<br>

## 5. Changes Made

| File | Change |
|---|---|
| `setup_env.sh`, `README.md`, `CLAUDE.md`, `AGENTS.md` | Updated to AVD 6.4.0, `pyavd-utils` `0.0.7`, and `anta` `1.10.0`. **Keeping `pyavd-utils==0.0.6` conflicts with pyavd 6.4.0 and causes pip installation to fail** |
| `CLAUDE.md`, `AGENTS.md` | Aligned `cv_run_change_control` descriptions with playbook values (fabric/host = true, DCI = false) and added extra-vars overrides |
| `lab guide/evpn-vxlan-labs.md` | Updated version references, corrected Lab 3 step 5 (stitching next hop) using actual output, and added a way to execute Lab 5 change controls without the CVP UI |
| `batfish/install_batfish.sh`, `batfish/batfishctl.sh`, `lab guide/batfish-preflight-guide.md` | Switched to Java 25 (Temurin) and added troubleshooting guidance |
| `mcp/topology.py`, `lab guide/eos-mcp-server-guide.md` §7-4, `mcp/README.md` | Added script and documentation for collecting device information with EOS MCP and generating topology HTML |
| `lab guide/claude-code-guide.md`, `codex-cli-guide.md` | Updated version references |
| `sites/dc{n}/documentation/`, `sites/dc{n}/anta/reports/` | Regenerated with AVD 6.4.0 build and ANTA 1.10.0 results |

## Not Executed in This Verification

- `make deploy_dc1_srv6_cvp` — excluded because it is a destructive appendix exercise that takes down the DC1 fabric, outside the `lab guide` scenarios.
- Codex CLI installation/login (`codex-cli-guide.md`) — excluded because it requires OpenAI account authentication. Its AVD tasks match the Claude Code guide,
  so the lab results above serve as verification.
- `git-github-guide.md` — account/token instructions with no separate scenario to execute.
