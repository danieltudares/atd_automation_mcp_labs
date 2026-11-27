# SRv6 uSID Demo (Repurposing DC1 Devices)

The original is the containerlab + cEOS topology at https://github.com/brokenpackets/clab_Topos/tree/main/srv6_uSID
(9 nodes: spine1/2, leaf1/2/3, host1–4). This ATD lab has no spare devices for the original nine-node topology,
so the demo repurposes **devices actively used by the DC1 EVPN-VXLAN fabric** (`s1-spine1`, `s1-spine2`,
`s1-leaf1`, `s1-leaf2`, `s1-leaf3`, `s1-host1`, `s1-host2`).

Like dc1/dc2, this site has a fully independent inventory/group_vars tree. These non-AVD devices do not use
eos_designs/eos_cli_config_gen; they follow the static configuration pattern used by dci_configs/host_configs:

- Configuration files: `sites/srv6-dc1/srv6_configs/*.cfg`
- Inventory: `sites/srv6-dc1/inventory.yml` (`dc1_srv6` group)
- Connection settings: `sites/srv6-dc1/group_vars/dc1_srv6.yml` — as with the other sites, first replace
  `ansible_password` with the lab password (see the setup instructions in the root README.md).
- Deployment: `make deploy_dc1_srv6_cvp` (→ `playbooks/deploy_dc1_srv6_cvp.yml`)

## Mapping and Changes for the Physical Wiring

The lab wiring is fixed, so the original container link map cannot be used directly. The mapping is:

| Original Node | Actual Device | Notes |
|---|---|---|
| spine1 | s1-spine1 | Unchanged |
| spine2 | s1-spine2 | Unchanged |
| leaf1 | s1-leaf1 | Unchanged, host1 attached |
| leaf2 | s1-leaf2 | No physical host attached; only its SRv6 uplinks are active, otherwise idle |
| leaf3 | s1-leaf3 | Attaches host2 using the original leaf3 host3 port role |
| host1 | s1-host1 | Unchanged (physically connected to leaf1) |
| host2 | **Uses the original host3 addressing** | Only s1-host2 is physically connected to s1-leaf3, so it inherits the original host3 role (addresses `fc00:1:333`, `2001:db8:1::23`, usid 819). This exactly reproduces the original test scenario (host1 → fc00:1:333 ping). |
| host3, host4 | (None) | Omitted because no physical devices are available. The `Host24` micro-segment domain (originally for host2/host4) is removed entirely: leaf2 was its only potential participant, but it has no attached host. |

Interfaces are also renumbered to match the physical wiring (for example, original `ethernet1/2/3` → actual `Ethernet2/3/4`).
Each interface `description` in `sites/srv6-dc1/srv6_configs/*.cfg` records the original-to-physical mapping.

## Important — Read Before Deploying

`make deploy_dc1_srv6_cvp` **takes down the entire DC1 EVPN-VXLAN fabric.**

- Repurposing `s1-spine1`/`s1-spine2` for SRv6 breaks underlay BGP for all of DC1 (leaf1–4).
- Repurposing `s1-leaf3` breaks `LeafPair2` (leaf3+leaf4) MLAG and affects the dual-homed connection to `s1-host2`.
- Repurposing `s1-leaf1`/`s1-leaf2` removes all of `LeafPair1` and affects `s1-host1`.
- Each static configuration starts with commands such as `no router bgp ...`, `no interface Vxlan1`, `no mlag configuration`,
  and `no vlan ...` to explicitly remove previous EVPN-VXLAN/MLAG settings. However, **check the CVP UI after deployment
  to ensure the existing AVD designed configlet has not remained attached alongside the new configlet**.
  If both configlets remain instead of being replaced correctly, some EVPN-VXLAN settings may remain
  and conflict with the SRv6 configuration.
- To restore: run `make build_dc1` → `make deploy_dc1_cvp` to redeploy the original AVD EVPN-VXLAN configurations, then
  run `make deploy_dc1_host_cvp` to restore the original static configurations on `s1-host1`/`s1-host2`.

## Post-Deployment Verification (Test Scenarios)

`s1-host1`/`s1-host2` are EOS switches rather than Linux hosts, so all commands below use EOS CLI syntax.
Run them directly through console/SSH, or remotely with Ansible ad-hoc (`arista.eos.eos_command`).

### Helper Function (Paste into Your Shell Once)

The default Ansible output from `arista.eos.eos_command` is a JSON block, which makes individual values hard to find.
Paste this function into your shell once to display **only the relevant lines for each host** in subsequent checks
(requires jq, which is preinstalled in this IDE):

```bash
eos_check() {
  local pattern="$1" cmd="$2" filter="${3:-.}"
  ansible -i sites/srv6-dc1/inventory.yml "$pattern" -o -m arista.eos.eos_command -a "commands='$cmd'" |
  while IFS= read -r line; do
    host="${line%% |*}"
    json="${line#*=> }"
    echo "=== $host ==="
    jq -r '.stdout[0]' <<<"$json" | grep -E "$filter"
  done
}
```
Usage: `eos_check "<target pattern>" "<show/ping command>" "<grep pattern for lines to display>"`. Use commas to select
multiple devices; omit the filter to display all output.

### 0. Check eAPI Access

```bash
eos_check dc1_srv6 "show hostname" "Hostname"
```
All seven devices (spine1/2, leaf1/2/3, host1/2) should respond with their own hostnames.

### 1. Verify the Transition from EVPN-VXLAN to SRv6

`s1-host1`/`s1-host2` never had `router bgp` configured, so this command returns an error (`BGP inactive`) on them.
Run it only on the five spine/leaf devices:
```bash
eos_check "s1-spine1,s1-spine2,s1-leaf1,s1-leaf2,s1-leaf3" "show ip bgp summary" "BGP is"
```
All five should show `BGP is disabled for VRF default`, indicating that the static configurations have fully
removed the BGP configuration used by EVPN-VXLAN.

### 2. Check SRv6 uSID Routing (Operational Show Commands)

Each node identifies itself with its usid (the third hextet of its uSID address) within the shared block `fc00:1::/32`:

| Node | usid (hex) | uSID Address |
|---|---|---|
| s1-spine1 | 0x11 | `fc00:1:11::` |
| s1-spine2 | 0x12 | `fc00:1:12::` |
| s1-leaf1  | 0x101 | `fc00:1:101::` |
| s1-leaf3  | 0x103 | `fc00:1:103::` |
| s1-host1  | 0x111 | `fc00:1:111::` |
| s1-host2  | 0x333 | `fc00:1:333::` |

Spot-check routes and interfaces:
```bash
# Check that nodes along the path from host1 have a /48 route to host2 (fc00:1:333::); show only "via ..." lines
eos_check "s1-leaf1,s1-spine1,s1-spine2" "show ipv6 route fc00:1:333::" "via "

# Check that nodes along the path from host2 have a /48 route to host1 (fc00:1:111::)
eos_check "s1-leaf3,s1-spine1,s1-spine2" "show ipv6 route fc00:1:111::" "via "

# Show configured IPv6 addresses (uSID, local address, P2P) on each device; exclude link-local lines
eos_check dc1_srv6 "show ipv6 interface brief" "config"

# Show only SRV6_P2P_* and SRV6_SERVER_* link status
eos_check dc1_srv6 "show interfaces description" "SRV6_P2P|SRV6_SERVER"
```
A successful route lookup displays `via <next-hop>, Ethernet<N>`. If a target device has no `via` lines
(the route table contains no entry), proceed to the troubleshooting checklist in step 4.

### 3. host1 ↔ host2 Ping (Primary Verification)

On `s1-host1`:
```
ping ipv6 fc00:1:333:: source Loopback0
```
On `s1-host2` (reverse direction):
```
ping ipv6 fc00:1:111:: source Loopback0
```
Both directions should show `5 packets transmitted, 5 received, 0% packet loss`.

Run remotely with Ansible ad-hoc (summary lines only):
```bash
eos_check s1-host1 "ping ipv6 fc00:1:333:: source Loopback0" "packets transmitted"
eos_check s1-host2 "ping ipv6 fc00:1:111:: source Loopback0" "packets transmitted"
```

### 4. Troubleshooting Checklist

- `ping: connect: Network is unreachable` → The **source device** (host1/host2) is missing an `ipv6 route`
  to the remote usid address. Check `srv6_configs/s1-host{1,2}.cfg` for the remote `/48` route
  (`ipv6 route fc00:1:xxx::/48 <next-hop toward its leaf>`).
- `100% packet loss` without an error → An **intermediate hop** (spine1/spine2/leaf1/leaf3) is missing the remote `/48`
  route. Use the `eos_check ... "via "` commands in step 2 to check the next hop on each node.
  Each node automatically knows only its own uSID `/48` route; `/48` routes for hosts behind other nodes
  must be explicitly included in the static configuration. These routes are easy to overlook.
- `show ip bgp summary` still shows active BGP → The CVP change control has not run yet, or the existing
  AVD designed configlet is still attached alongside the new configlet (see "Important — Read Before Deploying"
  above).
