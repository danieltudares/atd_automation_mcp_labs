# Claude Code Installation and Usage Guide

This document expands the Claude Code installation instructions formerly included as STEP #5 in `README.md`. It provides practical prompts for using Claude Code with this AVD 6.5.0 L3LS EVPN-VXLAN lab. Complete STEP #1–#4 in `README.md` first (install Python packages, clone the repository, set `LABPASSPHRASE`, and change to the repository directory).

<br>

## 1. Installation

In a terminal at the `atd_avd_l3_dc` repository root, install Claude Code with the following command.

``` bash
curl -fsSL https://claude.ai/install.sh | bash
```

<br>

## 2. Starting and Using Claude Code

After installation, run the following command from the repository root (`atd_avd_l3_dc`).

``` bash
claude
```

This starts an interactive session. Use natural language to ask it to read and edit files in this directory or run `make` commands and Ansible playbooks. To end the session, enter `exit` or press `Ctrl+C` twice.

The repository root contains a `CLAUDE.md` file that Claude Code reads automatically at session startup. It describes the lab structure, including AVD-managed versus static-configuration devices, the relationship between `group_vars` inputs and `intended/` outputs, and the available `make` targets. This provides context for questions such as "What is `dc1_fabric_services.yml` used for?"

<br>

## 3. Using Claude Code with AVD 6.5.0 — Practical Examples

These prompts follow this repository's workflow: edit `group_vars` → run `make build_dc{n}` → review the diff → deploy → validate with ANTA. Use them as written or adapt them to your needs.

### Example 1 — Add a VLAN (Delegate the Lab 1 Task to Claude)

Lab 1 in `lab guide/evpn-vxlan-labs.md` adds VLANs 30/40/50 to `dc1_fabric_services.yml` and `dc2_fabric_services.yml`. You can request the same task in natural language.

```
Add VLAN 30 (name: thirty, subnet 10.30.30.0/24, EVPN) to fabric_services.yml in dc1 and dc2,
following the existing VLAN 10/20 pattern. Then run make build_dc1 and make build_dc2,
and summarize which leaf configurations changed under intended/configs.
```

Claude Code reads the existing VLAN definitions, adds an entry with the same structure, runs `make build_dc{n}`, and summarizes the resulting diff. Always review the results yourself before deploying to CVP.

### Example 2 — Analyze ANTA Report Failures

`make deploy_dc1_eapi` and `make deploy_dc2_eapi` run ANTA validation through `arista.avd.anta_runner` after deployment and save reports in `sites/dc{n}/anta/reports/`. Ask Claude to investigate any failed tests.

```
Read the latest report under sites/dc1/anta/reports/ and list the failed tests.
Classify each failure as an EVPN peering issue, an MLAG issue, or another cause.
If related group_vars settings exist, identify the files and values to inspect.
```

### Example 3 — Add Border Leafs for DCI (Validate Lab 2 Step by Step)

A fresh clone builds dc1/dc2 as independent single-datacenter EVPN/VXLAN fabrics. Border Leafs (`s{n}-brdr1`/`s{n}-brdr2`) are commented out in three places: `inventory.yml`, the `BrdrLeafs` block in `dc{n}_fabric.yml`, and `core_interfaces`. The `evpn_gateway` sub-block inside `BrdrLeafs` is commented out separately and stays untouched in Lab 2 (it is covered in Lab 3). Because all three locations must agree while `evpn_gateway` stays disabled, have Claude show the locations first so you can review them.

```
In sites/dc1/inventory.yml and sites/dc1/group_vars/dc1_fabric.yml, find all commented-out
sections for s1-brdr1/s1-brdr2 (BrdrLeafs) and core_interfaces. Show every location.
The evpn_gateway sub-block inside BrdrLeafs is commented out separately; leave it untouched
because it belongs to Lab 3. Explain why all three locations (inventory, BrdrLeafs node_group,
core_interfaces) must be uncommented, and show a diff before editing. Mention that dc2 needs the same changes.
```

This prompts Claude to show all three edit locations as a diff before modifying the files, helping catch omissions or accidental changes to `evpn_gateway` before deployment.

### Example 4 — Change Static Configurations for DCI/Host Devices

`s{n}-core*` and `s{n}-host*` are managed with handwritten `.cfg` files in `dci_configs/` and `host_configs/`, rather than AVD. Ask Claude to assess the impact before changing these files.

```
Show where to add a VLAN 30 SVI and allow VLAN 30 on the trunk in
sites/dc1/host_configs/s1-host1.cfg. This device uses a static configuration rather than AVD;
explain what to check before running make deploy_dc1_host_cvp.
```

<br>

## 4. Pre-Deployment Review Principles

Claude Code can edit files and run `make`/Ansible commands. For this lab, follow these review principles.

- Before deploying through CVP, review the `intended/configs/*.cfg` diff and changes under `documentation/` yourself.
- DC1 uses `cv_run_change_control: true` (automatic execution), while DC2 uses `false` (manual approval); after deploying DC2, review and approve the change control in the CVP UI.
- Before asking Claude to commit/push files containing credentials, such as `ansible_password` in `dc1.yml`/`dc2.yml`, inspect `git diff` yourself.
