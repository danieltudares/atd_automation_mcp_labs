# Codex CLI Installation and Usage Guide

This is the Codex CLI (OpenAI) counterpart to `lab guide/claude-code-guide.md`. Use it to work on this AVD 6.5.0 L3LS EVPN-VXLAN lab with OpenAI's Codex CLI, either alongside Claude Code or on its own. Complete STEP #1–#4 in `README.md` first (install Python packages, clone the repository, set `LABPASSPHRASE`, and change to the repository directory).

<br>

## 1. Installation

Install Codex CLI (`openai/codex`) using the official installation script below.

``` bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
```

After installation, check that the version is printed.

``` bash
codex --version
```


## 2. Authentication and Startup

On first launch, authenticate with your ChatGPT account or an OpenAI API key.

``` bash
codex login --device-auth
```

After authentication, run the following command from the repository root (`atd_avd_l3_dc`).

``` bash
codex
```

<br>

This starts an interactive session. Use natural language to ask it to read and edit files in this directory or run `make` commands and Ansible playbooks. To end the session, enter `exit` or press `Ctrl+C` twice. To run a single prompt non-interactively, use `codex exec "..."`.

> **Note — repository context file:** Codex CLI automatically reads this repository's `AGENTS.md` at session startup to learn the lab structure. The file is already present at the repository root, so no additional request is needed.

<br>

## 3. Using Codex CLI with AVD 6.5.0 — Practical Examples

### Example 1 — Add a VLAN (Delegate the Lab 1 Task to Codex)

```
Add VLAN 30 (name: thirty, subnet 10.30.30.0/24, EVPN) to fabric_services.yml in dc1 and dc2,
following the existing VLAN 10/20 pattern. Then run make build_dc1 and make build_dc2,
and summarize which leaf configurations changed under intended/configs.
```

### Example 2 — Analyze ANTA Report Failures

```
Read the latest report under sites/dc1/anta/reports/ and list the failed tests.
Classify each failure as an EVPN peering issue, an MLAG issue, or another cause.
If related group_vars settings exist, identify the files and values to inspect.
```

### Example 3 — Add Border Leafs for DCI (Validate Lab 2 Step by Step)

A fresh clone builds dc1/dc2 as independent single-datacenter EVPN/VXLAN fabrics. Border Leafs (`s{n}-brdr1`/`s{n}-brdr2`) are commented out in three places: `inventory.yml`, the `BrdrLeafs` block in `dc{n}_fabric.yml`, and `core_interfaces`. The `evpn_gateway` sub-block inside `BrdrLeafs` is commented out separately and stays untouched in Lab 2 (it is covered in Lab 3).

```
In sites/dc1/inventory.yml and sites/dc1/group_vars/dc1_fabric.yml, find all commented-out
sections for s1-brdr1/s1-brdr2 (BrdrLeafs) and core_interfaces. Show every location.
The evpn_gateway sub-block inside BrdrLeafs is commented out separately; leave it untouched
because it belongs to Lab 3. Explain why all three locations (inventory, BrdrLeafs node_group,
core_interfaces) must be uncommented, and show a diff before editing. Mention that dc2 needs the same changes.
```

### Example 4 — Change Static Configurations for DCI/Host Devices

```
Show where to add a VLAN 30 SVI and allow VLAN 30 on the trunk in
sites/dc1/host_configs/s1-host1.cfg. This device uses a static configuration rather than AVD;
explain what to check before running make deploy_dc1_host_cvp.
```

<br>

## 4. Pre-Deployment Review Principles

Codex CLI can edit files and run `make`/Ansible commands. For this lab, follow these review principles.

- Before deploying through CVP, review the `intended/configs/*.cfg` diff and changes under `documentation/` yourself.
- DC1 uses `cv_run_change_control: true` (automatic execution), while DC2 uses `false` (manual approval); after deploying DC2, review and approve the change control in the CVP UI.
- Before asking Codex to commit/push files containing credentials, such as `ansible_password` in `dc1.yml`/`dc2.yml`, inspect `git diff` yourself.
- The shell approval mode asks for confirmation before each command by default. For commands that deploy to real devices, such as `make deploy_*`, review and approve each execution instead of enabling automatic approval.
