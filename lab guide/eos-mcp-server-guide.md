# EOS MCP Server Guide — Query Lab Device State with Claude Code

Post-deployment verification in `lab guide/evpn-vxlan-labs.md` repeats the same work:
SSH to each device, run `show bgp evpn summary`, `show vxlan vtep`, and `show mlag`, then compare
the results manually. Across 24 devices, this takes considerable time.

[EOS MCP Server](https://github.com/aristanetworks/eos-mcp-server) is Arista's
**read-only** MCP (Model Context Protocol) server. It lets AI agents such as Claude Code run `show`
commands directly on devices over eAPI and interpret the results.

```
User: "Are all dc1 leaf EVPN sessions up?"
   ↓
Claude Code  ──(MCP, stdio)──▶  eos-mcp-server  ──(eAPI, HTTPS)──▶  s1-leaf1 ~ s1-leaf4
   ↓
"All four leafs have Established sessions with both spines, but s1-leaf3 has zero received prefixes …"
```

> This guide assumes Claude Code is already installed as described in `claude-code-guide.md`.
> This server is **beta** and is not supported by Arista TAC.

<br>

## 1. Capabilities and Limits

The server provides seven tools, all for querying information.

| Tool | Purpose |
|---|---|
| `eos_get_server_info` | Server version, limits, TLS settings, and inventory summary |
| `eos_list_inventory` | Devices and groups in the inventory |
| `eos_probe_devices` | Check eAPI connectivity with harmless device commands |
| `eos_run_show` | Run `show` commands (up to 5 per request, JSON or text output) |
| `eos_show_logging` | Query logs by severity |
| `eos_get_facts` | Basic facts from `show version` (model, EOS version, serial number, etc.) |
| `eos_get_running_config` | Query running-config, optionally by section such as `router bgp` |

**Unsupported operations**

- Configuration changes. The server rejects commands such as `configure`, `write`, `clear`, and `reload`.
  Continue making changes through `group_vars` → `make build_dc{n}` → `make deploy_dc{n}_*`.
- Pipes (`| include`, `| json`), redirection, and multiline commands. Only individual `show` command lines are executed.
- CVP queries. Only EOS devices are supported.

Comparison with ANTA and Batfish:

| | **Batfish** | **ANTA** | **EOS MCP Server** |
|---|---|---|---|
| Targets | Configuration files | Live devices | Live devices |
| Method | Simulation | Defined test catalog | Natural-language question → AI selects and runs relevant `show` commands |
| Strength | Pre-deployment validation | Repeatable pass/fail decisions | Ad hoc investigation, root cause analysis, and multi-device comparison/summaries |

MCP complements ANTA. `make verify_dc{n}` remains the acceptance check; use MCP to investigate
why a check failed.

<br>

## 2. Files Included in the Repository

Configuration files reside in `mcp/`.

| File | Purpose |
|---|---|
| `mcp/install.sh` | Install Node.js 24 in `~/.local/node` and `@aristanetworks/eos-mcp-server@0.6.1-beta` |
| `mcp/inventory.yml` | 24 devices and 15 groups, excluding CVP |
| `mcp/eos-mcp-server.yml` | Runtime settings, including timeouts and concurrency |
| `mcp/run-eos-mcp.sh` | Startup wrapper: read the lab password, inject it as an environment variable, and start the server |
| `mcp/topology.py` | Collect key information from 24 devices with MCP tools and render one HTML topology (`mcp/topology.html`), §7-4 |
| `.mcp.json` (repository root) | Project configuration registering the `eos` server in Claude Code |

<br>

## 3. Installation

### 3-1. ATD Environment Constraints

EOS MCP Server requires Node.js 24 or later, but Node.js is absent from the ATD Programmability IDE
(`node: command not found`). The installer extracts official binaries from `nodejs.org` into
`~/.local/node`, avoiding the system package manager and any need for `sudo`.

### 3-2. Run the Installer

Run this once at the start of each ATD lab session, from the repository root.

```bash
./mcp/install.sh
```

Installation is complete when the inventory validation result appears.

```
Inventory valid: inventory.yml
Schema: simplified-yaml
Hosts: 24
Groups: 15
```

For manual installation, these are the steps performed by `install.sh`:

```bash
V=$(curl -s https://nodejs.org/dist/index.json | python3 -c \
  "import json,sys; print(next(r['version'] for r in json.load(sys.stdin) if r['version'].startswith('v24.')))")
mkdir -p ~/.local/node
curl -sL https://nodejs.org/dist/$V/node-$V-linux-x64.tar.xz | tar -xJ -C ~/.local/node --strip-components=1
export PATH=~/.local/node/bin:$PATH
npm install -g @aristanetworks/eos-mcp-server@0.6.1-beta
```

<br>

## 4. Inventory and Passwords

### 4-1. Inventory

`mcp/inventory.yml` contains the same devices as `sites/dc{1,2}/inventory.yml`, but **uses a different format**.
EOS MCP Server uses its own "simplified" format rather than reading Ansible inventory directly.

```yaml
version: 1
vars:
  ansible_user: arista
  ansible_network_os: eos          # Required to recognize an EOS target
  mcp_password_env: EOS_MCP_PASSWORD
  mcp_validate_certs: false        # Lab devices use self-signed certificates

hosts:
  s1-spine1:
    ansible_host: 192.168.0.10
  ...

groups:
  dc1:        { hosts: [...] }     # All 12 DC1 devices
  dc1_fabric: { hosts: [...] }     # spine + leaf + brdr
  dc1_spines / dc1_leafs / dc1_brdrs / dc1_dci / dc1_hosts
  dc2 ...                          # DC2 uses the same structure
```

Use **device or group names** in questions rather than IP addresses. For example, asking for
"MLAG status on dc2_leafs" queries all four devices, `s2-leaf1`–`s2-leaf4`, concurrently.

> Ansible inventory leaves `ansible_host` unset for `s{n}-core1/2` and uses DNS. This inventory specifies
> `192.168.0.102/103` and `192.168.0.202/203` explicitly.

### 4-2. Why Passwords Are Not Stored in Files

Lab passwords change with every ATD session and must never be committed (Ansible uses `vault.yml`
for the same reason; see `CLAUDE.md`). The inventory stores only the **environment variable name**
(`EOS_MCP_PASSWORD`). Each time `mcp/run-eos-mcp.sh` starts the server, it reads the password
from the code-server configuration and sets that environment variable.

```bash
EOS_MCP_PASSWORD="$(awk '/^password:/ {print $2}' /home/coder/.config/code-server/config.yaml)"
```

If `EOS_MCP_PASSWORD` is already set, the wrapper uses its existing value.

<br>

## 5. Verify Installation before Connecting Claude Code

First check connectivity directly with the wrapper script.

```bash
./mcp/run-eos-mcp.sh probe --target dc1
./mcp/run-eos-mcp.sh probe --target dc2
```

Every device should report `success`.

```
Probe target: dc1
Devices: 12/12 succeeded
- s1-brdr1: success
- s1-brdr2: success
- s1-core1: success
...
```

For devices reporting `failed`, see troubleshooting in §8. Claude Code cannot use the server successfully
until this check passes.

<br>

## 6. Connect to Claude Code

### 6-1. Registration (Already Configured)

The repository root `.mcp.json` already contains:

```json
{
  "mcpServers": {
    "eos": {
      "type": "stdio",
      "command": "./mcp/run-eos-mcp.sh",
      "args": ["serve"],
      "env": {}
    }
  }
}
```

To register it from scratch, this command creates the same configuration:

```bash
claude mcp add -s project eos -- ./mcp/run-eos-mcp.sh serve
```

> Because `command` is a relative path, **run Claude Code from the repository root**.

### 6-2. Approval and Connection Check

```bash
cd /home/coder/project/labfiles/atd_avd_l3_dc
claude
```

On first launch, approve the prompt asking whether to use this project's `eos` MCP server.
Enter `/mcp` in Claude Code and verify that `eos` shows `connected`.

```bash
claude mcp list
# eos: ./mcp/run-eos-mcp.sh serve - ✓ Connected
```

> If `.mcp.json` was added while Claude Code was running, restart it to load the tools.

<br>

## 7. Usage Examples

Ask Claude Code in natural language. It selects the `show` commands and target devices.
Approve the permission prompt when a tool is first used.

### 7-1. Basic Checks

```
Create a table of model and EOS version for all devices in dc1 and dc2.
```

```
Show only the router bgp section of s1-leaf1's running-config.
```

### 7-2. Post-Deployment Checks per Lab

Use these questions alongside `make verify_dc{n}` after `make deploy_dc{n}_*` in each
`evpn-vxlan-labs.md` exercise.

| Lab | Example Question |
|---|---|
| Initial deployment | `Check that all BGP underlay/EVPN overlay sessions on dc1_fabric devices are Established.` |
| Initial deployment | `Summarize MLAG and port-channel status on dc1_leafs.` |
| Lab 1 (VLANs 30/40/50) | `Check that VLANs 30, 40, and 50 and their VNI mappings exist on dc1_leafs and dc2_leafs.` |
| Lab 2 (Border Leafs) | `Show P2P link and BGP session status between s1-brdr1/s1-brdr2 and s1-core1/s1-core2.` |
| Lab 3 (EVPN Gateway) | `Check that s1-brdr1 has EVPN Gateway sessions to the s2 border leafs and receives DC2 MAC/IP routes.` |
| Lab 3 | `Check whether DC2 VTEPs appear in s1-leaf1's VXLAN VTEP list.` |
| Lab 4 (New-Tenant) | `Check that dc2_leafs have VRFs 100/200 and that VLAN 100/200 SVIs belong to the corresponding VRFs.` |
| Lab 6 (Connectivity Monitor) | `Show monitor connectivity results from s1-leaf1 and s1-leaf2.` |

### 7-3. Troubleshooting

MCP is particularly useful when something is broken but the failure location is unknown.

```
Ping from s1-host1 to s2-host1 fails. Trace EVPN routes, VXLAN VTEPs, and routing tables
through dc1 leaf → border leaf → core → dc2 to find where connectivity breaks.
```

```
The failed tests from make verify_dc1 are in sites/dc1/anta/reports/.
Read the report, connect to the affected devices, and investigate the cause.
```

```
Collect recent warning-or-higher logs from all dc2 devices and summarize them per device.
```

Claude Code can also read repository files (`group_vars`, `intended/configs/*.cfg`), enabling
**comparisons between intended configurations and live device state**.

```
Compare sites/dc1/intended/configs/s1-brdr1.cfg with s1-brdr1's actual running-config
and identify any lines that have not been deployed.
```

> This helps find missed deployments like the case in `batfish-avd-anta-verification-report.md`,
> where all Batfish checks passed but the DCI cores had not actually been configured.

### 7-4. Render Key Device Information as a Single HTML Topology

> **Key point:** `python3 mcp/topology.py` renders connectivity, interface, BGP, and VXLAN state for 24 devices in one diagram.
> It calls the same read-only `eos-mcp-server` as Claude Code and does not change device configurations.

```bash
python3 mcp/topology.py                                 # Collect data + generate mcp/topology.html (about 2 seconds)
python3 mcp/topology.py --targets dc1                   # DC1 only
python3 mcp/topology.py --from-json mcp/topology.json   # Regenerate the diagram without collecting again
```

Open `mcp/topology.html` in the IDE with right-click → **Open Preview**, or in a browser.

**Diagram Layout**

```
 DC1 (spine / leaf·border leaf / host)  │  DCI·CORE  │  DC2
                                         │ s1-core1 ━━ DCI ━━ s2-core1
                                         │   ┆Po16          ┆Po16
                                         │ s1-core2 ━━ DCI ━━ s2-core2
```

| Display | Meaning |
|---|---|
| `Et4` port badge on a box edge | That device's interface. Links start at badges, whose border color matches the link (Et=Ethernet) |
| Solid green line | L3 P2P, BGP Established |
| **Thick purple line with center label** | DCI (core↔core) — `DCI · 1.1.1.0/31 ↔ .1`, `eBGP up` |
| Gray dashed line + `Po1000` | MLAG peer-link / inter-core Po16 / host port-channel member |
| Red dashed line, red border | Interface down or BGP down |
| Orange curve (toggle) | VXLAN tunnel (`show vxlan vtep`, MLAG pairs grouped together) |

**Controls**

| Feature | Method |
|---|---|
| Device details (interfaces/IPs/Po/state/peers/BGP) | Click a device to highlight its links and open a detail table below |
| Display toggles | `L3 link IPs` · `VXLAN tunnels` |
| Size | `Fit to screen` / `Actual size` |

Device boxes show only name, Loopback0, VTEP, and role/AS. Click for BGP session counts.

Tables below the diagram:

| Table | Contents |
|---|---|
| **Service VLANs** | VXLAN-mapped VLAN × VTEP device matrix: VLAN/name/L2VNI/VRF (L3VNI)/Anycast GW; cells show host-facing ports (`Po4`); inconsistent device configurations show `mismatch` |
| DCI · core connections | core↔core and border↔core links with eBGP state |
| VXLAN tunnels | VTEP pair list |
| Device summary / link list | All devices and LLDP links |

**Collected Data**

| MCP Call | Usage |
|---|---|
| `eos_get_facts` | Model, EOS version |
| `show lldp neighbors` | Physical links and endpoint interfaces |
| `show ip interface brief` | Link IPs, Loopback0/1 |
| `show interfaces status` | Interface up/down and descriptions |
| `show port-channel` | Port-channel members (`Po` labels) |
| `show bgp summary` | ASN, per-link BGP state |
| `show mlag`, `show vxlan vtep` | MLAG state, VXLAN tunnels |
| `show vlan`, `show interfaces vxlan 1`, `show vrf` | Service VLAN table (VLAN↔VNI, VRF↔L3VNI, host-facing ports) |

**Observed Results (AVD 6.4.0, Labs 1–6 Deployed)**

| Item | Result |
|---|---|
| Responding devices / links up | 24/24 · 62/62 |
| L3 link BGP / DCI eBGP | 32/32 · 2/2 |
| VXLAN tunnels | 7 — **only one inter-DC tunnel, between border leafs** (EVPN Gateway re-origination prevents leafs from forming tunnels directly to remote DC VTEPs) |
| Service VLANs | 7 (10/20/30/40/50 → VRF A, 100 → VRF 100, 200 → VRF 200), identical on all 12 devices, stretched across both DCs |

**Ask Claude Code**

```
Run python3 mcp/topology.py to generate the topology HTML, and report any down links or BGP sessions.
```

> `mcp/topology.html` and `mcp/topology.json` are regenerated on every run and are listed in `.gitignore`.

<br>

## 8. Troubleshooting

| Symptom | Cause and Action |
|---|---|
| `eos-mcp-server: command not found` / `node: command not found` | ATD restarted and `~/.local/node` was lost. Rerun `./mcp/install.sh` |
| No `eos` in `/mcp` | `claude` was started outside the repository root, or approval was declined. Restart from the root and approve |
| `eos` shows `failed` | Run `./mcp/run-eos-mcp.sh validate-inventory` in a terminal and inspect the error |
| Probe authentication failure | Password changed but an old `EOS_MCP_PASSWORD` remains in the shell. Run `unset EOS_MCP_PASSWORD` and retry |
| Probe timeout | Device is still booting or eAPI (`management api http-commands`) is disabled. Check `show management api http-commands` on the device |
| `BGP inactive` error | Fabric configuration has not been deployed. Follow the README's initial build/deployment procedure (`make build_dc{n}` → `make deploy_dc{n}_cvp`) |
| Inventory edits have no effect | Inventory is read once at server startup. In Claude Code, select `/mcp` → `eos` → reconnect |
| Response size exceeded | Reduce targets (`dc1` → `dc1_leafs`) or request a specific section instead of the full `show running-config` |
| Commands containing `\| include` are rejected | Expected behavior. Run without pipes and let Claude filter the results |

<br>

## 9. Security Notes

- The server is read-only, but the lab account `arista` has **administrator privileges**, so devices do not enforce
  read-only access. In production, use a separate AAA account restricted to `show` commands.
- The project's documentation describes agents attempting configuration changes through other paths, such as SSH,
  outside MCP restrictions. Review commands before approving Claude Code requests to run `ssh` or `ansible-playbook`.
- `mcp_validate_certs: false` is appropriate here because lab devices use self-signed certificates. In production,
  specify a CA through `caFile`.
