# EVPN VXLAN Labs

These six labs demonstrate how AVD simplifies Day 2 network operations.

> The examples follow this repository's actual AVD 6.5.0 schema (the current `sites/dc{n}/group_vars/dc{n}_fabric.yml` and `dc{n}_fabric_services.yml`). Open the files first to check the existing structure and indentation before adding values.

> **To validate configurations before deployment**, run Batfish preflight immediately after `make build_dc{n}`
> in each lab. It uses configuration files alone to detect MTU mismatches, duplicate router IDs, BGP sessions
> that cannot establish, and VRF isolation violations before devices are changed. For installation and per-lab
> checks, see [`lab guide/batfish-preflight-guide.md`](batfish-preflight-guide.md). A record of applying this
> workflow through deployment, ANTA validation, and host connectivity testing is available in
> [`lab guide/batfish-avd-anta-verification-report.md`](batfish-avd-anta-verification-report.md).
>
> Recommended workflow per lab: edit `group_vars` → `make build_dc{n}` → **`python3 batfish/preflight.py --labs <lab-number>`**
> → `make deploy_dc{n}_*` → `make verify_dc{n}`

<br>
<br>

## Lab 1 - Add VLANs to the EVPN VXLAN Topology

This lab demonstrates how easily VLAN additions can be automated in an EVPN VXLAN topology. Without automation, each new VLAN must be created on every switch, mapped to VXLAN, and added to BGP configurations on relevant devices. Here, edit `dc1_fabric_services.yml` and `dc2_fabric_services.yml` to add the VLANs below.

In both files, add entries under `tenants[0].vrfs[0].svis`, following the existing VLAN 10/20 structure. This example matches `dc1_fabric_services.yml` and `dc2_fabric_services.yml`:

```yaml
tenants:
  - name: ATD_DC
    mac_vrf_vni_base: 10000
    vrfs:
      - name: A
        vrf_vni: 50001
        mlag_ibgp_peering_vlan: 4001
        mlag_ibgp_peering_ipv4_pool: 192.2.2.0/23
        svis:
          - id: 10
            name: ten
            description: ten
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.10.10.1/24
          - id: 20
            name: twenty
            description: twenty
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.20.20.1/24
          - id: 30
            name: thirty
            description: thirty
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.30.30.1/24
          - id: 40
            name: forty
            description: forty
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.40.40.1/24
          - id: 50
            name: fifty
            description: fifty
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.50.50.1/24
```

Only the final three `svis` entries (`id: 30`, `id: 40`, `id: 50`) are new. Keep the existing `tenants`/`vrfs` structure and VLAN 10/20 entries. `ip_address_virtual` is the VLAN's anycast gateway IP; use the same value in both datacenters for a consistent VXLAN stretch.

After editing and saving the variable files, continue:

1) Run `make build_dc1` and `make build_dc2` to generate structured and device configurations.

2) Review the configurations in each directory to verify the changes.

3) Review the generated documentation changes.

4) Run `make deploy_dc1_cvp` and `make deploy_dc2_cvp`, then review and approve the change controls created in CVP.

5) Log in to the leaf switches and verify the new VLANs and SVIs.

<br>
<br>


## Lab 2 - Add Border Leafs to the Fabric without EVPN Gateway

In a fresh clone, dc1/dc2 build as **independent single-datacenter EVPN/VXLAN fabrics**. Border Leaf (`s{n}-brdr1`/`s{n}-brdr2`) settings are commented out with `#` in three locations:

- `sites/dc{n}/inventory.yml` — inventory entries for `s{n}-brdr1`/`s{n}-brdr2`
- `sites/dc{n}/group_vars/dc{n}_fabric.yml` — the `BrdrLeafs` block under `l3leaf.node_groups` (the `evpn_gateway` sub-block is commented out separately; leave it for Lab 3)
- `sites/dc{n}/group_vars/dc{n}_fabric.yml` — the `core_interfaces` section at the bottom (Border Leaf ↔ DCI core P2P links)

Add Border Leafs as regular fabric leafs with **only the basic underlay and local EVPN overlay**. Leave `evpn_gateway` (remote-domain re-origination peering) disabled, so dc1/dc2 remain independent EVPN domains. This assumes the DC1 static DCI configurations (`sites/dc1/dci_configs/`) were deployed with `make deploy_dc1_dci` (README initial setup steps 1–2).

1) Open `sites/dc1/inventory.yml` and uncomment `s1-brdr1`/`s1-brdr2` under `dc1_leafs`.

```yaml
            s1-leaf4:
              ansible_host: 192.168.0.15
            s1-brdr1:
              ansible_host: 192.168.0.100
            s1-brdr2:
              ansible_host: 192.168.0.101
```

2) Open `sites/dc1/group_vars/dc1_fabric.yml` and uncomment `BrdrLeafs` at the top of `l3leaf.node_groups`. **Keep the separately marked `evpn_gateway` sub-block commented out.** The result should initially look like this:

```yaml
    ####################################################
    # DC1 Border Leafs                                 #
    ####################################################
    - group: BrdrLeafs
      platform: ceos
      structured_config:
        router_bgp:
          address_family_ipv4:
            networks:
              - prefix: 10.231.0.2/32
              - prefix: 10.231.0.4/32
              - prefix: 10.231.1.2/32
      filter:
        tenants: [ATD_DC]
        tags: ['DC']
      bgp_as: 65099
      # evpn_gateway:                <- Keep commented out until Lab 3
      #   evpn_l2:
      #     enabled: true
      #   remote_peers:
      #     - hostname: s2-brdr1
      #       ip_address: 10.1.0.102
      #       bgp_as: 65199
      #     - hostname: s2-brdr2
      #       ip_address: 10.1.0.104
      #       bgp_as: 65199
      nodes:
        - name: s1-brdr1
          id: 2
          mgmt_ip: 192.168.0.100/24
          uplink_switch_interfaces: [Ethernet7, Ethernet7]
          uplink_interfaces: [Ethernet2, Ethernet3]
          mlag_interfaces: [Ethernet1, Ethernet6]
          structured_config:
            router_bgp:
              neighbors:
                - ip_address: 172.16.255.1
                  remote_as: 65501
                  description: s1-core1 VRF Default
                  peer_group: IPV4-UNDERLAY-PEERS
                - ip_address: 172.16.255.3
                  remote_as: 65501
                  description: s1-core2 VRF Default
                  peer_group: IPV4-UNDERLAY-PEERS
        - name: s1-brdr2
          id: 4
          mgmt_ip: 192.168.0.101/24
          uplink_switch_interfaces: [Ethernet8, Ethernet8]
          uplink_interfaces: [Ethernet2, Ethernet3]
          mlag_interfaces: [Ethernet1, Ethernet6]
          structured_config:
            router_bgp:
              neighbors:
                - ip_address: 172.16.255.5
                  remote_as: 65501
                  description: s1-core1 VRF Default
                  peer_group: IPV4-UNDERLAY-PEERS
                - ip_address: 172.16.255.7
                  remote_as: 65501
                  description: s1-core2 VRF Default
                  peer_group: IPV4-UNDERLAY-PEERS
```

3) Uncomment the entire `core_interfaces` section at the bottom of the same file. These are pure IP P2P links between Border Leafs and DCI core routers (`s1-core1`/`s1-core2`).

```yaml
####################################################
# External Fabric PtP L3 Conncectivity             #
####################################################
core_interfaces:
  p2p_links:
    ############################################################
    # s1-brdr1 to s1-cores UNDERLAY (Default VRF) Peerings     #
    ############################################################
    - ip: [ 172.16.255.0/31, 172.16.255.1/31 ]
      nodes: [ s1-brdr1, s1-core1 ]
      interfaces: [ Ethernet4, Ethernet2 ]
      include_in_underlay_protocol: false
      mtu: 9214
    - ip: [ 172.16.255.2/31, 172.16.255.3/31 ]
      nodes: [ s1-brdr1, s1-core2 ]
      interfaces: [ Ethernet5, Ethernet2 ]
      include_in_underlay_protocol: false
      mtu: 9214
    ############################################################
    # s1-brdr2 to s1-cores UNDERLAY (Default VRF) Peerings     #
    ############################################################
    - ip: [ 172.16.255.4/31, 172.16.255.5/31 ]
      nodes: [ s1-brdr2, s1-core1 ]
      interfaces: [ Ethernet4, Ethernet3 ]
      include_in_underlay_protocol: false
      mtu: 9214
    - ip: [  172.16.255.6/31, 172.16.255.7/31 ]
      nodes: [ s1-brdr2, s1-core2 ]
      interfaces: [ Ethernet5, Ethernet3 ]
      include_in_underlay_protocol: false
      mtu: 9214
```

4) Repeat for DC2: uncomment `s2-brdr1`/`s2-brdr2` in `sites/dc2/inventory.yml`, and `BrdrLeafs` (keeping `evpn_gateway` commented out) plus `core_interfaces` in `sites/dc2/group_vars/dc2_fabric.yml`. Values differ from DC1: `bgp_as` 65199, `id` 102/104, and `mgmt_ip` .200/.201. Use the existing values and only remove comments; do not copy DC1 values.

After uncommenting and saving, continue:

1) Run `make build_dc1` and `make build_dc2` to regenerate structured and device configurations. New `s{n}-brdr1.cfg`/`s{n}-brdr2.cfg` files appear, and `s{n}-spine1.cfg`/`s{n}-spine2.cfg` gain Border Leaf-facing BGP neighbors and interfaces.

2) Review the configurations in each directory to verify the changes.

3) Review the generated documentation changes.

4) Run `make deploy_dc1_cvp` and `make deploy_dc2_cvp`, then review and approve the change controls created in CVP.

5) Log in to Border Leafs and verify fabric membership. `show bgp evpn summary` should show only local spine/leaf `EVPN-OVERLAY-LOCAL-PEERS` sessions as `Established`; no `EVPN-OVERLAY-REMOTE-PEERS` configuration should exist yet. Ping from `s1-host1` to `s2-host1` should **still fail**: the DCI underlay is connected, but without EVPN Gateway the overlays remain separate. Lab 3 continues from this state.

<br>
<br>


## Lab 3 - Enable EVPN Gateway and Verify Multi-Domain Connectivity

Lab 2 added Border Leafs while leaving `evpn_gateway` commented out. This lab enables that block to connect dc1/dc2 as a stretched EVPN/VXLAN network, then verifies the behavior with operational commands. See `lab guide/multi-domain-evpn-vxlan-guide.md` for background. **Complete Lab 2 first.**

1) In `sites/dc1/group_vars/dc1_fabric.yml`, uncomment `evpn_gateway` inside `BrdrLeafs`, immediately below `bgp_as: 65099`.

```yaml
      bgp_as: 65099
      evpn_gateway:
        evpn_l2:
          enabled: true
        evpn_l3:
          enabled: true
        remote_peers:
          - hostname: s2-brdr1
            ip_address: 10.1.0.102
            bgp_as: 65199
          - hostname: s2-brdr2
            ip_address: 10.1.0.104
            bgp_as: 65199
      nodes:
```

2) In `sites/dc2/group_vars/dc2_fabric.yml`, likewise uncomment `evpn_gateway` inside `BrdrLeafs`. The remote `bgp_as` (65099) and `remote_peers` (`s1-brdr1`/`s1-brdr2`) mirror DC1 but use different values. Keep the prefilled values and only remove comments.

```yaml
      bgp_as: 65199
      evpn_gateway:
        evpn_l2:
          enabled: true
        evpn_l3:
          enabled: true
        remote_peers:
        - hostname: s1-brdr1
          ip_address: 10.1.0.2
          bgp_as: 65099
        - hostname: s1-brdr2
          ip_address: 10.1.0.4
          bgp_as: 65099
      nodes:
```

`evpn_l2` handles VLAN 10/20 stretch (Type-2/3 routes). `evpn_l3` (Type-5/IP-prefix relay) is unnecessary for the host-to-host tests here, but is enabled to support additional route types across domains. It carries the dedicated per-leaf loopback addresses used by Lab 6 (Connectivity Monitoring) across the DC boundary.

Save the changes, run `make build_dc1` and `make build_dc2`, then deploy/approve with `make deploy_dc1_cvp`/`make deploy_dc2_cvp`. Verify operation with the steps below.

3) Check remote EVPN Gateway peering. Log in to `s1-brdr1` (or `s1-brdr2`) and run:

```
show bgp evpn summary
```

`10.1.0.102` (`s2-brdr1`) and `10.1.0.104` (`s2-brdr2`) should be `Established` in `EVPN-OVERLAY-REMOTE-PEERS`. These sessions did not exist after Lab 2. On `s2-brdr1`/`s2-brdr2`, verify the reverse peers `10.1.0.2`/`10.1.0.4` (`s1-brdr1`/`s1-brdr2`).

4) Check the generated configurations for EVPN route re-origination settings.

```bash
grep -A3 "address-family evpn" sites/dc1/intended/configs/s1-brdr1.cfg
grep "domain remote" sites/dc1/intended/configs/s1-brdr1.cfg
```

Look for `neighbor EVPN-OVERLAY-REMOTE-PEERS domain remote` (marking the peer group as a remote domain), plus `rd evpn domain remote ...` and `route-target import export evpn domain remote ...` under each VLAN. These domain markers prevent loops as discussed in §6. Verify they are absent from `s{n}-leaf*.cfg`: only Border Leafs re-originate routes.

5) Verify the stitching boundary: the remote VTEP seen by a DC2 leaf should be **its own DC's Border Leaf** (`s2-brdr1`/`s2-brdr2`). Log in to `s2-leaf1` (or `s2-leaf2`) and run:

```
show bgp evpn route-type mac-ip vni 10010
```

Find the VLAN 10 (VNI 10010) Type-2 route for `s1-host1` (`10.10.10.11`) and inspect its RD and next hop. Use `show bgp evpn route-type mac-ip 10.10.10.11 detail` for details.

```
BGP routing table entry for mac-ip 001c.73c0.c616 10.10.10.11, Route Distinguisher: 10.1.0.102:10010
  65100 65199 65099 65000 65001
    10.1.1.102 from 10.1.0.112 (10.1.0.112)
```

- **RD `10.1.0.102:10010` / `10.1.0.104:10010`** — `s2-brdr1`/`s2-brdr2` **re-originate the route under their own identities** after learning it from DC1 (the original RD is `s1-leaf1`'s `10.1.0.14:10010`).
- **Next hop `10.1.1.102`** — the shared Loopback1 (VTEP) of `s2-brdr1`/`s2-brdr2`. This differs from both `s1-leaf1`'s actual VTEP (`10.1.1.14`) and `s1-brdr1`/`s1-brdr2`'s VTEP (`10.1.1.2`).
- `show vxlan vtep` likewise shows only `10.1.1.102` (local Border Leafs) and other leaf pairs within DC2 as remote VTEPs, with no DC1 VTEPs.

DC2 leafs therefore know no DC1 VTEPs: **they see only their own domain's Border Leafs as the remote VTEP**. Packets are re-encapsulated at each boundary: `s2-leaf → s2-brdr` (DC2 VXLAN) → `s2-brdr → s1-brdr` (DCI VXLAN, `10.1.1.102 ↔ 10.1.1.2`) → `s1-brdr → s1-leaf` (DC1 VXLAN). This is stitching. On DC1, `show bgp evpn route-type mac-ip 10.10.10.21 detail` on `s1-leaf1` symmetrically shows next hop `10.1.1.2` (`s1-brdr1`/`s1-brdr2`).

> Earlier documentation stated that the next hop would be `10.1.1.2`/`10.1.1.4` (DC1 Border Leafs). Actual devices, verified after AVD 6.4.0 deployment, use the **local DC Border Leaf VTEP** as next hop. Also, `s1-brdr1`/`s1-brdr2` share VTEP `10.1.1.2` as an MLAG pair, so no VTEP `10.1.1.4` exists (`10.1.0.4` is `s1-brdr2`'s Loopback0).

6) Verify actual traffic. The host VLAN 10 SVI resides in local VRF `10`, so run this on `s1-host1`:

```
ping vrf 10 10.10.10.21
```

`s2-host1` (`10.10.10.21`) should be reachable with 0% loss, using the same ping that failed after Lab 2. Also check `s1-host2 ↔ s2-host2` (`10.10.10.12` ↔ `10.10.10.22`).

7) Automate validation with ANTA. `make deploy_dc1_eapi` runs `arista.avd.anta_runner` after deployment to check BGP, interfaces, MLAG, and VXLAN/VNI mappings against structured configurations, saving reports to `sites/dc1/anta/reports/` (see §10). For BGP/EVPN/VXLAN failures, recheck EVPN Gateway peering and re-origination. As mentioned in §10, `deploy_dc2_eapi.yml` does not yet include this ANTA step.

<br>
<br>


## Lab 4 - Add New-Tenant with a Dedicated VRF per VLAN

Lab 1 added VLANs to the existing tenant `ATD_DC` and shared VRF `A`. This lab adds **a new tenant with a dedicated VRF per VLAN**: VLAN 100 belongs to VRF `100`, and VLAN 200 to VRF `200`, while VLANs 10/20 continue sharing VRF `A`. Matching VRF names to VLAN IDs makes membership easy to identify in configurations.

The `New-Tenant` block is already present but commented out in `sites/dc{n}/group_vars/dc{n}_fabric_services.yml`. A tenant is the top-level AVD grouping of VRFs/VLANs. Defining it in `fabric_services.yml` alone is insufficient: add it to `filter.tenants` in `fabric.yml` to select which leafs render its services. This lab demonstrates why both steps are required. Host configurations and trunk VLANs in `fabric_ports.yml` already include VLANs 100/200 and have been deployed, so this lab changes only the fabric.

> Use tenant `New-Tenant`, VLAN 100 (subnet `10.100.100.0/24`, VRF `100`), and VLAN 200 (subnet `10.200.200.0/24`, VRF `200`). Set `mac_vrf_vni_base` to `20000`, avoiding the existing tenant's 10000. These values have been successfully verified with `make build_dc1`/`make build_dc2`.

1) Open `sites/dc1/group_vars/dc1_fabric_services.yml` and `sites/dc2/group_vars/dc2_fabric_services.yml`, and uncomment `New-Tenant` after `ATD_DC`.

```yaml
  - name: New-Tenant
    mac_vrf_vni_base: 20000
    vrfs:
      - name: "100"
        vrf_vni: 50003
        mlag_ibgp_peering_vlan: 4003
        mlag_ibgp_peering_ipv4_pool: 192.4.4.0/23
        svis:
          - id: 100
            name: onehundred
            description: onehundred
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.100.100.1/24
      - name: "200"
        vrf_vni: 50004
        mlag_ibgp_peering_vlan: 4004
        mlag_ibgp_peering_ipv4_pool: 192.5.5.0/23
        svis:
          - id: 200
            name: twohundred
            description: twohundred
            tags: ['DC']
            enabled: true
            mtu: 9014
            ip_address_virtual: 10.200.200.1/24
```

VRF names must be quoted as strings (`"100"`, `"200"`); unquoted numbers become integers and fail schema validation. `vrf_vni` (50003/50004), `mlag_ibgp_peering_vlan` (4003/4004), and `mlag_ibgp_peering_ipv4_pool` (192.4.4.0/23, 192.5.5.0/23) are already selected to avoid `ATD_DC` VRF `A` values (50001, 4001, 192.2.2.0/23).

2) Add `New-Tenant` to `filter.tenants` on the leaf pairs that should receive its services. Find `LeafPair1` and `LeafPair2` in `sites/dc{n}/group_vars/dc{n}_fabric.yml` and edit as follows (`LeafPair1` shown):

```yaml
    - group: LeafPair1
      filter:
        tenants: [ATD_DC, New-Tenant]
        tags: ['DC']
      bgp_as: 65001
```

If you skip this step, the tenant/VLAN definitions exist but `make build_dc{n}` renders VLANs 100/200 on no leafs (verified behavior). If Border Leafs are active after Lab 2, also add `New-Tenant` to `filter.tenants` in the originally commented `BrdrLeafs` block so EVPN Gateways re-originate its routes across DCs.

3) Expand the `vlans` values for `s{n}-host1`/`s{n}-host2` in `sites/dc{n}/group_vars/dc{n}_fabric_ports.yml` so hosts receive the new VLANs on their trunks.

```yaml
servers:
  - name: s1-host1
    adapters:
      - endpoint_ports: [Ethernet1, Ethernet2]
        switch_ports: [Ethernet4, Ethernet4]
        switches: [s1-leaf1, s1-leaf2]
        mode: trunk
        vlans: "10,20,100,200"
        port_channel:
          mode: active
```

`sites/dc{n}/host_configs/s{n}-host1.cfg` and `s{n}-host2.cfg` already include local VLAN 100/200 entries, trunk allowed VLANs, and test IPs, and have been deployed; no host file edits are needed. Each host's `vlan10`/`vlan20`/`vlan100`/`vlan200` SVI is in a local VRF named for the VLAN (`vrf 10`/`20`/`100`/`200`), with a default route (`ip route vrf ... 0.0.0.0/0 ...`) to the leaf anycast VIP. These host-local routing tables are separate from fabric VRFs on leafs.

After uncommenting and saving, continue:

1) Run `make build_dc1` and `make build_dc2` to generate structured and device configurations.

2) In `sites/dc{n}/intended/configs/s{n}-leaf1.cfg` and `s{n}-leaf2.cfg`, verify `vrf instance 100`/`vrf instance 200`, VLANs 100/200, `vxlan vlan 100 vni 20100`/`vxlan vlan 200 vni 20200`, and `vxlan vrf 100 vni 50003`/`vxlan vrf 200 vni 50004`. They should also appear in `s{n}-leaf3.cfg`/`s{n}-leaf4.cfg` if you updated `LeafPair2` in step 2.

3) Review the generated documentation changes.

4) Run `make deploy_dc1_cvp` and `make deploy_dc2_cvp`, then review and approve the CVP change controls.

5) Every host VLAN SVI (10/20/100/200) resides in a matching local VRF. Always use `ping vrf <vrf-name> <destination-IP>` on hosts; a default-VRF command such as `ping 10.100.100.21` fails because it has no route.
   - On `s1-host1`, `ping vrf 100 10.100.100.21` verifies EVPN/VXLAN stretch to `s2-host1` within VRF `100`.
   - On `s1-host1`, `ping vrf 200 10.200.200.21` verifies EVPN/VXLAN stretch to `s2-host1` within VRF `200`.
   - Check `s1-host2`/`s2-host2` (`.12`/`.22`) similarly with `ping vrf 100 ...`/`ping vrf 200 ...`.
   - `ping vrf 100 10.200.200.11` from `s1-host1` should fail: host VRFs `100`/`200` have separate routing tables, and the fabric's `New-Tenant` VRFs are isolated with separate VNIs (50003/50004).
   - Conversely, `ping vrf 10 10.20.20.11` (VLAN10 → VLAN20 on the same host) succeeds **through the leaf**, despite separate host routing tables. VLANs 10/20 share fabric VRF `A`, so traffic follows host → leaf gateway → routing in leaf VRF `A` → destination VLAN → host. VLANs 100/200 are isolated on both hosts and leafs; VLANs 10/20 are separated only on hosts and can communicate through the shared leaf VRF.
   - Cross-DC stretch (`s1-host* ↔ s2-host*`) requires completing Lab 2. Within one DC (`s1-host1 ↔ s1-host2`, different leaf pairs), per-VRF routing can be checked without Lab 2.

<br>
<br>


## Lab 5 - Set CloudVision Topology Tags on DCI Core Switches

Labs 1–4 covered spine/leaf/border-leaf devices managed by `eos_designs`. With `generate_cv_tags.topology_hints: true` in `dc{n}_fabric.yml`, `make build_dc{n}` automatically generates `topology_hint_type` (leaf/spine/edge), `topology_hint_fabric`, `topology_hint_datacenter`, and `topology_hint_rack` tags. `make deploy_dc{n}_cvp` uploads them to CVP.

DCI cores (`s{n}-core1`/`s{n}-core2`) instead use **static configurations** maintained in `sites/dc{n}/dci_configs/*.cfg`, outside `eos_designs`/`eos_cli_config_gen`. The `eos_designs`-only `generate_cv_tags` feature does not apply, so builds never generate core tags. This lab uses a separate path to add CVP Topology tags to cores.

> **Why a separate path is needed:** `playbooks/deploy_dc{n}_dci_cvp.yml` calls `cv_deploy` with `read_structured_config_from_file: false`, reading input directly from Ansible group_vars/host_vars rather than generated structured configuration files. In this mode, tags come from the ordinary Ansible variable `cv_device_tags`, rather than AVD's `metadata.cv_tags.device_tags`.

1) Open `sites/dc1/group_vars/dc1_dci.yml` and uncomment `cv_device_tags`.

```yaml
cv_device_tags:
  - name: topology_hint_type
    value: core
  - name: topology_hint_network_type
    value: wan
```

`topology_hint_type: core` uses the same tag name automatically generated for leafs/spines, placing the device in the CVP Topology core layer. `topology_hint_network_type: wan` identifies the core pair as WAN/transit connecting dc1 ↔ dc2, rather than internal dc1 devices.

2) Uncomment the same block in `sites/dc2/group_vars/dc2_dci.yml`. Both files already contain the required values.

3) Save and deploy directly. **No `make build_dc{n}` is needed:** cores are outside `eos_designs`, and Ansible reads `cv_device_tags` directly from group_vars during deployment.

```bash
make deploy_dc1_dci_cvp
make deploy_dc2_dci_cvp
```

Both playbooks use `cv_run_change_control: false`: configlets and tags are pushed to CVP, while the change control remains `pending approval`.

To execute the change control without manual approval in the CVP UI, override the value with extra-vars (which take precedence over task-level `vars:`).

```bash
ansible-playbook playbooks/deploy_dc1_dci_cvp.yml -i sites/dc1/inventory.yml -e cv_run_change_control=true
ansible-playbook playbooks/deploy_dc2_dci_cvp.yml -i sites/dc2/inventory.yml -e cv_run_change_control=true
```

4) Verify the tags in CVP. **Tags take effect immediately, without waiting for change control approval.** They are CVP inventory/metadata, committed when `cv_deploy` builds and submits the workspace (`cv_submit_workspace: true`, the default). Since nothing is pushed to devices for a tag change, tags are outside device change controls. In the CVP device inventory, open `s1-core1`/`s1-core2`/`s2-core1`/`s2-core2` and verify `topology_hint_type=core` and `topology_hint_network_type=wan` on the Tags tab.

5) (Optional) Before deployment, check that Ansible reads the values correctly:

```bash
ansible -i sites/dc1/inventory.yml dc1_dci -m debug -a "var=cv_device_tags"
```

Both `s1-core1` and `s1-core2` should display a `cv_device_tags` list (or `VARIABLE IS NOT DEFINED!` before uncommenting).

> **Core device configurations do not change in this lab:** only tags are added; `dci_configs/*.cfg` stays unchanged. Since `deploy_dc{n}_dci_cvp` also resends configlets, the CVP change control may show an empty diff or "no changes." This is expected. To change core configurations, edit `dci_configs/s{n}-core{1,2}.cfg` directly and rerun the same playbook.

<br>
<br>


## Lab 6 - Configure Connectivity Monitoring with AVD (s1-host1 ↔ s2-host2)

Earlier labs used manual `ping` tests to verify EVPN/VXLAN stretch. This lab configures EOS **Connectivity Monitor** (`monitor connectivity`) with AVD so leafs periodically probe remote hosts with ICMP and expose results through `show monitor connectivity`. It adds the AVD 6.5.0 `monitor_connectivity` schema (supported by both `eos_designs`/`eos_cli_config_gen`) through `structured_config`.

> **Monitoring targets:** Monitor `s1-host1` (dc1, `10.10.10.11`) and `s2-host2` (dc2, `10.10.10.22`) from the opposite DC. DC1 `LeafPair1` (`s1-leaf1`/`s1-leaf2`, where `s1-host1` connects) probes `s2-host2`; DC2 `LeafPair2` (`s2-leaf3`/`s2-leaf4`, where `s2-host2` connects) probes `s1-host1`. Each pair continuously checks reachability beyond its local host to the remote DC host.
>
> **VRF naming:** Hosts have a VLAN 10 local VRF named `10`, but **VLAN 10 still uses VRF `A` on the leaf/fabric side**; Lab 4 did not change `ATD_DC` fabric VRFs. The monitor configuration therefore uses `vrfs: - name: A`.
>
> **Prerequisites:** Complete Lab 2 (Border Leafs) and Lab 3 (EVPN Gateway), with dc1 ↔ dc2 stretch working. If `evpn_l3` was enabled in `evpn_gateway` during Lab 3, the fabric is ready to carry the dedicated leaf addresses created here across the DC boundary.

There are two configuration components:

- **Probes:** Enable ICMP probes every five seconds with `monitor_connectivity`.
- **Dedicated probe source addresses:** VLAN 10's gateway (`10.10.10.1`) is anycast across both DCs. Give each leaf a dedicated loopback and source-nat address so its probes use a unique source identity.

### 1) Configure a Dedicated Source per Leaf — Loopback + `virtual_source_nat_vrfs`

Add node-specific `structured_config` to each `nodes` entry in `LeafPair1` (`s1-leaf1`/`s1-leaf2`) in `sites/dc1/group_vars/dc1_fabric.yml`. Reuse the node's `id` to produce a unique IP address.

```yaml
      nodes:
        - name: s1-leaf1
          id: 14
          mgmt_ip: 192.168.0.12/24
          uplink_switch_interfaces: [Ethernet2, Ethernet2]
          structured_config:
            loopback_interfaces:
              - name: Loopback210
                description: Monitor-Connectivity-Diag
                vrf: A
                ip_address: 10.255.10.14/32
            virtual_source_nat_vrfs:
              - name: A
                ip_address: 10.255.10.14
        - name: s1-leaf2
          id: 16
          mgmt_ip: 192.168.0.13/24
          structured_config:
            loopback_interfaces:
              - name: Loopback210
                description: Monitor-Connectivity-Diag
                vrf: A
                ip_address: 10.255.10.16/32
            virtual_source_nat_vrfs:
              - name: A
                ip_address: 10.255.10.16
          uplink_switch_interfaces: [Ethernet3, Ethernet3]
```

`loopback_interfaces` creates a unique `/32` address on the device. `virtual_source_nat_vrfs` tells VRF `A` to use this address for locally originated traffic instead of the anycast VIP (rendered as `ip address virtual source-nat vrf A address 10.255.10.14`). These settings work as a pair: the loopback provides the address, and source-nat makes local traffic use it.

Apply the same pattern to `LeafPair2` (`s2-leaf3`/`s2-leaf4`) in `sites/dc2/group_vars/dc2_fabric.yml`, for example with `10.255.10.115` and `10.255.10.117`.

### 2) Configure `monitor_connectivity` — Bind Probes to the Dedicated Source

Uncomment the group-level `structured_config` in DC1 `LeafPair1`, and include `interface_sets` and `local_interfaces` as shown:

```yaml
    - group: LeafPair1
      filter:
        tenants: [ATD_DC, New-Tenant]
        tags: ['DC']
      bgp_as: 65001
      structured_config:
        monitor_connectivity:
          shutdown: false
          interval: 5
          vrfs:
            - name: A
              interface_sets:
                - name: MONITOR-DIAG
                  interfaces: Loopback210
              hosts:
                - name: s2-host2
                  ip: 10.10.10.22
                  local_interfaces: MONITOR-DIAG
      nodes:
        ...
```

`interval: 5` sends ICMP probes every five seconds. `interface_sets` groups `Loopback210` from step 1 under `MONITOR-DIAG`; `hosts[].local_interfaces: MONITOR-DIAG` selects that source for the probe. `name: s2-host2` is only a label in `show monitor connectivity` and need not match a real device name; here it matches the target hostname for clarity.

> Place `interface_sets` **inside** `vrf A`, rather than at the top of `monitor_connectivity`, to match the rendered EOS CLI structure:
>
> ```
> monitor connectivity
>    interval 5
>    no shutdown
>    !
>    vrf A
>       interface set MONITOR-DIAG Loopback210
>       !
>       host s2-host2
>          local-interfaces MONITOR-DIAG address-only
>          ip 10.10.10.22
> !
> ```

Use the same pattern for `LeafPair2` in `sites/dc2/group_vars/dc2_fabric.yml`, targeting `s1-host1`/`10.10.10.11` and retaining `Loopback210` in `interface_sets`.

### 3) Build, Deploy, and Verify

1) Run `make build_dc1` and `make build_dc2`. In `sites/dc{n}/intended/configs/s{n}-leaf{1,3}.cfg` and their paired leafs, verify all three components: `interface Loopback210`, `ip address virtual source-nat vrf A address ...`, and the `monitor connectivity` block.

2) Deploy both DCs with `make deploy_dc1_eapi` and `make deploy_dc2_eapi` (or `make deploy_dc1_cvp`/`make deploy_dc2_cvp` plus change control approval), since leaf pairs in both DCs change.

3) Check state on the leaf switches:

```
show monitor connectivity
show monitor connectivity host s2-host2   ! On s1-leaf1/s1-leaf2
show monitor connectivity host s1-host1   ! On s2-leaf3/s2-leaf4
```

```
VRF: A
Host: s2-host2
Network statistics:
IP Address  Local Interface   Latency   Jitter Packet Loss Probe Error
----------- --------------- --------- -------- ----------- -----------
10.10.10.22 Loopback210     13.979 ms 0.612 ms          0% n/a
```

Success means `Local Interface` is `Loopback210` and `Packet Loss` is `0%`. On `s2-leaf3`/`s2-leaf4`, `show monitor connectivity host s1-host1` should also show `0%`.

4) (Optional) Add VLAN 20/100/200 IPs to `hosts` to extend monitoring. VLANs 100/200 use fabric VRFs `100`/`200` (`New-Tenant` from Lab 4), so add `name: "100"` and `name: "200"` entries under `vrfs` and repeat the loopback/source-nat/interface_sets setup from steps 1–2 for each VRF.
