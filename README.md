# Deploying an EVPN VXLAN L3LS Fabric with AVD and CVP
This repository contains **educational lab materials**, rather than a production deployment example. It walks you through deploying a dual-datacenter Layer 3 leaf-spine EVPN VXLAN fabric with Arista's AVD automation framework. It also covers integrating CVP into a CI/CD pipeline for configuration change management and auditing. The lab includes devices with static configurations deployed through Ansible playbooks using **eos_config**, alongside devices whose configurations you define and generate with AVD.

***Note:*** These lab materials target AVD 6.5.0. (Upgrade verification records: 6.3.0 → 6.4.0 in `lab guide/avd-6.4-upgrade-verification.md`; 6.4.0 → 6.5.0 in `lab guide/avd-6.5-upgrade-verification.md`.)

## Datacenter Fabric Topology
The diagram below shows the datacenter topology used in this lab. All `s1` devices belong to `sites/dc1`, and all `s2` devices belong to `sites/dc2`.

![Topology](images/atd-l3ls-topo.png)

## Directory Structure and Organization
Because this topology spans two datacenters, each datacenter has its own inventory file and group_vars directory. Settings shared by both datacenters reside in the global_vars directory. Build and deployment playbooks are also separated by datacenter. The tree below summarizes this structure:

### Directories and Files
```bash
|---global_vars
    |---global_dc_vars.yml
|---.github/workflows
    |---pr-validate.yml          # Automated PR validation (build + drift + Batfish)
|---batfish                      # Batfish preflight validation (preflight.py, selftest.py)
|---ci                           # CI scripts (offline_build.sh, config_diff_summary.sh)
|---lab guide                    # Lab guides (see table below)
|---mcp                          # EOS MCP Server and topology HTML generation
|---psirt                        # ANTA PSIRT Security Advisory checks (run_psirt.py)
|---playbooks
    |---build_dc1.yml
    |---build_dc2.yml
    |---deploy_dc1_cvp.yml
    |---deploy_dc1_dci_eapi.yml
    |---deploy_dc1_eapi.yml
    |---deploy_dc1_host_cvp.yml
    |---deploy_dc1_srv6_cvp.yml
    |---deploy_dc2_cvp.yml
    |---deploy_dc2_dci_eapi.yml
    |---deploy_dc2_eapi.yml
    |---deploy_dc2_host_cvp.yml
|---sites
    |---dc1 [DC1 inventory and variables]
    |   |---dci_configs [Non-AVD configurations for the topology]
    |   |   |---s1-core1.cfg
    |   |   |---s1-core2.cfg
    |   |---host_configs [Non-AVD configurations for the topology]
    |   |   |---s1-host1.cfg
    |   |   |---s1-host2.cfg
    |   |---groups_vars
    |   |   |---dc1_fabric_ports.yml
    |   |   |---dc1_fabric_services.yml
    |   |   |---dc1_fabric.yml
    |   |   |---dc1_hosts.yml
    |   |   |---dc1_leafs.yml
    |   |   |---dc1_spines.yml
    |   |   |---dc1.yml
    |   |---inventory.yml
    |---dc2 [DC2 inventory and variables]
    |   |---dci_configs [Non-AVD configurations for the topology]
    |   |   |---s2-core1.cfg
    |   |   |---s2-core2.cfg
    |   |---host_configs [Non-AVD configurations for the topology]
    |   |   |---s2-host1.cfg
    |   |   |---s2-host2.cfg
    |   |---groups_vars
    |   |   |---dc2_fabric_ports.yml
    |   |   |---dc2_fabric_services.yml
    |   |   |---dc2_fabric.yml
    |   |   |---dc2_hosts.yml
    |   |   |---dc2_leafs.yml
    |   |   |---dc2_spines.yml
    |   |   |---dc2.yml
    |   |---inventory.yml
    |---srv6-dc1 [Independent site for the SRv6 uSID demo — see appendix]
    |   |---srv6_configs [Non-AVD static configurations for the SRv6 uSID demo]
    |   |   |---s1-spine1.cfg
    |   |   |---s1-spine2.cfg
    |   |   |---s1-leaf1.cfg
    |   |   |---s1-leaf2.cfg
    |   |   |---s1-leaf3.cfg
    |   |   |---s1-host1.cfg
    |   |   |---s1-host2.cfg
    |   |---group_vars
    |   |   |---dc1_srv6.yml
    |   |---inventory.yml
    |   |---README.md
|---ansible.cfg
|---Makefile
|---README.md
```

# Running AVD in the ATD Programmability IDE
Open the Programmability IDE in ATD, enter the password, and open a new terminal:

![IDE](images/programmability_ide.png)

## Quick Setup Script (`setup_env.sh`)

When the ATD environment restarts, previously installed Ansible collections, Python packages, and the Claude Code CLI are reset.
Instead of repeating the installation commands in STEP #1 below and `lab guide/claude-code-guide.md`, use
the `setup_env.sh` script at the repository root to reinstall everything in one step.

The script performs these steps in order:

1. Install the `arista.avd:==6.5.0` and `arista.cvp:==3.12.0` Ansible collections.
2. Install `pyavd`, `anta`, and their dependencies (`pyavd-utils`, `python-socks`, `distlib`).
3. Install the Claude Code CLI (skip if already installed).

Run it from the repository root (`atd_avd_l3_dc`):

``` bash
./setup_env.sh
```

The script only installs collections and packages. Set the `LABPASSPHRASE` environment variable and encrypt the vault values
separately (STEP #3 below), since each lab has a different password. The script prints the required commands when it finishes.

<br>

## STEP #1 - Install the AVD/CVP Ansible Collections and Python Packages
- Run the following command in a terminal to install the `AVD 6.5.0` and `CVP 3.12.0` Ansible collections.

https://galaxy.ansible.com/ui/repo/published/arista/avd/docs/

``` bash
ansible-galaxy collection install arista.avd:==6.5.0 arista.cvp:==3.12.0
```

Starting with AVD 6.x, configurations are rendered using `pyavd`. Install `anta` and the related dependencies (`pyavd-utils`, `python-socks`, `distlib`) needed to run ANTA tests as well. These packages must be installed separately from the Ansible collection.
``` bash
export ARISTA_AVD_VERSION=$(ansible-galaxy collection list arista.avd --format yaml | tail -1 | cut -d: -f2 | tr '-' '.')
pip3 install "pyavd[ansible-collection]==$ARISTA_AVD_VERSION"
```

## STEP #2 - Clone the Required Repository

- Change to the working directory. Subsequent commands run from this location.

``` bash
cd labfiles
```

- Clone the lab repository.

``` bash
git clone https://github.com/youwins-lab/atd_avd_l3_dc.git
```

- You should see an `atd_avd_l3_dc` directory under labfiles. Change to that repository directory.
``` bash
ls
cd atd_avd_l3_dc
```


### STEP #3 - Set the Lab Password Environment Variable and Encrypt It with Ansible Vault

Before starting the lab, encrypt the actual lab password with ansible-vault for use during deployment.
Each lab has a unique password. Set the `LABPASSPHRASE` environment variable with the command below. This variable is later used to create local user passwords, connect to switches, and push configurations.

``` bash
export LABPASSPHRASE=`cat /home/coder/.config/code-server/config.yaml| grep "password:" | awk '{print $2}'`
```

You can check that the password is set. It should match the password shown when you clicked the link to access the lab.

``` bash
echo $LABPASSPHRASE
```

In `sites/dc1/group_vars/dc1/main.yml`, `sites/dc2/group_vars/dc2/main.yml`, and `sites/srv6-dc1/group_vars/dc1_srv6/main.yml`,
`ansible_password` references `"{{ vault_ansible_password }}"` instead of a plaintext password. The actual value is stored
in each site's `group_vars/<group>/vault.yml`, encrypted with ansible-vault (ignored by `.gitignore` and never committed).
These vault files do not exist immediately after cloning the repository or restarting ATD. First create a local key
file for vault encryption (`vault_password_file` in `ansible.cfg` points to this file), then encrypt `LABPASSPHRASE`
for all three sites:

``` bash
openssl rand -base64 24 > .vault_pass.txt
chmod 600 .vault_pass.txt

for f in sites/dc1/group_vars/dc1/vault.yml \
         sites/dc2/group_vars/dc2/vault.yml \
         sites/srv6-dc1/group_vars/dc1_srv6/vault.yml; do
  ansible-vault encrypt_string \
    "$LABPASSPHRASE" --name 'vault_ansible_password' > "$f"
done
```

Ansible then decrypts the values automatically using `vault_password_file` in `ansible.cfg`, so you do not need
to enter a vault password when running `make`. `.vault_pass.txt` and each site's `vault.yml` contain the actual password
or its encryption key; never commit them. They are already listed in `.gitignore`. (`srv6-dc1` is a separate site for the
SRv6 uSID demo and is not needed for the regular EVPN-VXLAN labs; see `make deploy_dc1_srv6_cvp` in the appendix.)

### STEP #4 - Build/Deploy Configurations and Start the Labs

This AVD topology includes labs demonstrating Day 2 operations on an EVPN VXLAN fabric with AVD. They are in `evpn-vxlan-labs.md` in the **lab guide** directory. In the IDE, right-click the file and select **Open Preview** to view the formatted Markdown. You can also read it directly on GitHub.

The initial fabric deployment and all subsequent changes are deployed by running the appropriate Ansible playbook against the corresponding site inventory. The included Makefile provides short `make command` aliases that select the correct playbook and inventory file.

The following entries describe the available make commands, their purposes, and the Ansible playbooks and inventory files they use.

<br>

- **Command:**  `make deploy_dc1_dci_cvp`

**Description:** Deploy static configurations to s1-core1 and s1-core2.
The deployment reads configurations from `sites/dc1/dci_configs` and tags from Ansible variables, then uploads configlets to CVP through `arista.avd.cv_deploy`. CVP creates the change control automatically without additional user input.

```bash
deploy_dc1_dci_cvp: ## Deploy DC1 DCI configs to non-avd devices through CVP
	ansible-playbook playbooks/deploy_dc1_dci_cvp.yml -i sites/dc1/inventory.yml
```
**Playbook:**  `deploy_dc1_dci_cvp.yml`

**Inventory file:**  `dc1/inventory.yml`

<br>

- **Command:**  `make deploy_dc2_dci_cvp`

**Description:** Deploy static configurations to s2-core1 and s2-core2.
The deployment reads configurations from `sites/dc2/dci_configs` and tags from Ansible variables, then uploads configlets to CVP through `arista.avd.cv_deploy`. CVP creates the change control automatically without additional user input.

```bash
deploy_dc2_dci_cvp: ## Deploy DC2 DCI configs to non-avd devices through CVP
	ansible-playbook playbooks/deploy_dc2_dci_cvp.yml -i sites/dc2/inventory.yml
```
**Playbook:**  `deploy_dc2_dci_cvp.yml`

**Inventory file:**  `dc2/inventory.yml`

<br>

- **Command:**  `make build_dc1`

**Description:** Call AVD to build configurations for all devices in datacenter 1. The playbook reads shared variables from global_vars and the definitions in the site's group_vars YAML files. It then creates the `intended/configs`, `intended/structured_configs`, and `documentation` directories under the site directory, generating device configurations, structured configurations, and Markdown documentation.

```bash
build_dc1: ## Build AVD Configs for DC1
	ansible-playbook playbooks/build_dc1.yml -i sites/dc1/inventory.yml
```
**Playbook:**  `build_dc1.yml`

**Inventory file:**  `dc1/inventory.yml`

<br>

- **Command:**  `make build_dc2`

**Description:** Call AVD to build configurations for all devices in datacenter 2. The playbook reads shared variables from global_vars and the definitions in the site's group_vars YAML files. It then creates the `intended/configs`, `intended/structured_configs`, and `documentation` directories under the site directory, generating device configurations, structured configurations, and Markdown documentation.

```bash
build_dc2: ## Build AVD Configs for DC2
	ansible-playbook playbooks/build_dc2.yml -i sites/dc2/inventory.yml
```
**Playbook:**  `build_dc2.yml`

**Inventory file:**  `dc2/inventory.yml`


<br>

- **Command:**  `make deploy_dc1_cvp`

**Description:** Call AVD to deploy generated configurations and update CVP's container structure if needed. The deploy_cvp role updates containers, uploads the generated configurations as configlets, and deploys them to the relevant datacenter 1 devices. With `execute_tasks: false`, CVP creates a change control for the tasks so the user can review the configurations and deploy them.
Changing this to `execute_tasks: true` deploys configurations automatically without user intervention.

```bash
deploy_dc1_cvp: ## Deploy DC1 AVD Configs Through CVP
	ansible-playbook playbooks/deploy_dc1_cvp.yml -i sites/dc1/inventory.yml
```
**Playbook:**  `deploy_dc1_cvp.yml`

**Inventory file:**  `dc1/inventory.yml`

<br>

- **Command:**  `make deploy_dc2_cvp`

**Description:** Call AVD to deploy generated configurations and update CVP's container structure if needed. The deploy_cvp role updates containers, uploads the generated configurations as configlets, and deploys them to the relevant datacenter 2 devices. With `execute_tasks: false`, CVP creates a change control for the tasks so the user can review the configurations and deploy them.
Changing this to `execute_tasks: true` deploys configurations automatically without user intervention.

```bash
deploy_dc1_cvp: ## Deploy DC2 AVD Configs Through CVP
	ansible-playbook playbooks/deploy_dc2_cvp.yml -i sites/dc2/inventory.yml
```
**Playbook:**  `deploy_dc2_cvp.yml`

**Inventory file:**  `dc2/inventory.yml`

<br>

- **Command:**  `make deploy_dc1_host_cvp`

**Description:** Deploy the static configurations for s1-host1 and s1-host2. Like the DCI devices, these are not built with eos_designs/eos_cli_config_gen. Their static configurations reside in `sites/dc1/host_configs` and are uploaded to CVP as configlets through `arista.avd.cv_deploy`.

```bash
deploy_dc1_host_cvp: ## Deploy DC1 s1-host1/host2 configs to non-avd devices through CVP
	ansible-playbook playbooks/deploy_dc1_host_cvp.yml -i sites/dc1/inventory.yml
```
**Playbook:**  `deploy_dc1_host_cvp.yml`

**Inventory file:**  `dc1/inventory.yml`

<br>

- **Command:**  `make deploy_dc2_host_cvp`

**Description:** The DC2 equivalent of `make deploy_dc1_host_cvp`. Deploy the static configurations for s2-host1 and s2-host2 in `sites/dc2/host_configs` using the same `arista.avd.cv_deploy` workflow.

```bash
deploy_dc2_host_cvp: ## Deploy DC2 s2-host1/host2 configs to non-avd devices through CVP
	ansible-playbook playbooks/deploy_dc2_host_cvp.yml -i sites/dc2/inventory.yml
```
**Playbook:**  `deploy_dc2_host_cvp.yml`

**Inventory file:**  `dc2/inventory.yml`

<br>

- **Command:**  `make deploy_dc1_srv6_cvp` ⚠️ **[DESTRUCTIVE]**

**Description:** Repurpose `s1-spine1`, `s1-spine2`, `s1-leaf1`, `s1-leaf2`, `s1-leaf3`,
`s1-host1`, and `s1-host2`, which are used by the DC1 EVPN-VXLAN fabric, for the SRv6 uSID demo. This uses
the independent inventory/group_vars in `sites/srv6-dc1`. Static configurations from `srv6_configs` are uploaded
as configlets through `arista.avd.cv_deploy`. With `cv_run_change_control: true`, the change control is automatically
created and executed (verified with a host1 ↔ host2 SRv6 uSID ping). **Running this takes down the entire DC1
EVPN-VXLAN fabric.** Read `sites/srv6-dc1/README.md` first for background, mappings to the physical wiring,
and instructions for restoring the original fabric.

```bash
deploy_dc1_srv6_cvp: ## [DESTRUCTIVE] Repurpose s1-spine1/2,leaf1-3,host1/2 for SRv6 uSID demo, tearing down DC1 EVPN-VXLAN
	ansible-playbook playbooks/deploy_dc1_srv6_cvp.yml -i sites/srv6-dc1/inventory.yml
```
**Playbook:**  `deploy_dc1_srv6_cvp.yml`

**Inventory file:**  `srv6-dc1/inventory.yml` (`dc1_srv6` group)

<br>

### Initial Configuration Build and Deployment

Run the make commands in this order to build and deploy the initial AVD fabric.

1) Deploy dc1 DCI configurations:  `make deploy_dc1_dci`
2) Deploy dc2 DCI configurations:  `make deploy_dc2_dci`
3) Build dc1 configurations:  `make build_dc1`
4) Deploy dc1 configurations through CVP:  `make deploy_dc1_cvp`
    1) Log in to CVP, find the automatically created tasks and change control, review the configurations, and deploy them.
5) Build and deploy dc2 configurations through CVP in one command:  `make build_dc2 deploy_dc2_cvp`
    1) When multiple targets are supplied to `make`, they run in the listed order (build → deploy). You can run them separately, as for dc1, or combine them on one line.
    2) Log in to CVP, find the automatically created tasks and change control, review the configurations, and deploy them.
6) Deploy dc1 host configurations through CVP:  `make deploy_dc1_host_cvp`
7) Deploy dc2 host configurations through CVP:  `make deploy_dc2_host_cvp`
8) Log in to the switch CLI to verify the configurations and operation.
9) Continue with the labs in the `lab guide` directory.

<br>
<br>

### Deploying Switch Configurations over eAPI without CVP
- **Command:**  `make deploy_dc1_eapi`

**Description:** Use the eos_config module to deploy generated configurations directly to the relevant datacenter 1 devices through eAPI, bypassing CVP. This playbook demonstrates another way to manage configurations with automation and AVD when CVP is unavailable.

```bash
deploy_dc1_eapi: ## Deploy DC1 Spine/Leaf AVD generated configs via eAPI
	ansible-playbook playbooks/deploy_dc1_eapi.yml -i sites/dc1/inventory.yml
```
**Playbook:**  `deploy_dc1_eapi.yml`

**Inventory file:**  `dc1/inventory.yml`

<br>
<br>

- **Command:**  `make deploy_dc2_eapi`

**Description:** Use the eos_config module to deploy generated configurations directly to the relevant datacenter 2 devices through eAPI, bypassing CVP. This playbook demonstrates another way to manage configurations with automation and AVD when CVP is unavailable.

```bash
deploy_dc1_eapi: ## Deploy DC2 Spine/Leaf AVD generated configs via eAPI
	ansible-playbook playbooks/deploy_dc2_eapi.yml -i sites/dc2/inventory.yml
```
**Playbook:**  `deploy_dc2_eapi.yml`

**Inventory file:**  `dc2/inventory.yml`

<br>
<br>

## Lab Guide Overview (`lab guide/`)

| Document | Purpose |
|---|---|
| `evpn-vxlan-labs.md` | **Main labs** 1–6 (Day 2 operations) |
| `multi-domain-evpn-vxlan-guide.md` | Multi-domain EVPN/VXLAN design explanation |
| `batfish-preflight-guide.md` | **Pre-deployment** configuration validation with Batfish; fault injection labs §7-A (Null0) and §7-B (ACL) |
| `anta-psirt-guide.md` | Arista Security Advisory checks on running devices (`make psirt`) |
| `ci-pipeline-guide.md` | Automated PR validation (GitHub Actions) |
| `eos-mcp-server-guide.md` | Querying devices with AI agents and generating topology HTML |
| `claude-code-guide.md` / `codex-cli-guide.md` | Using AI coding agents |
| `git-github-guide.md` | Introduction to git/GitHub |
| `avd-6.5-upgrade-verification.md`, `avd-6.4-upgrade-verification.md`, `batfish-avd-anta-verification-report.md` | Verification records (reference) |

<br>
<br>

## Appendix - Installing and Using AI Coding Agents (Optional)

You can use AI coding agents such as Claude Code or Codex CLI for lab configuration tasks, including editing group variables, organizing inventory, and reviewing playbook results. See the following documents in **lab guide** for installation instructions and practical prompts for this AVD 6.5.0 repository.

- Claude Code: `claude-code-guide.md`
- Codex CLI: `codex-cli-guide.md`
- EOS MCP Server (read-only device `show` commands and topology HTML generation from Claude Code): `eos-mcp-server-guide.md`

<br>
<br>

## Appendix - Git / GitHub Basics (CLI Introduction for Network Engineers, Optional)

If you are new to git/GitHub, see `git-github-guide.md` in **lab guide** for account registration, common git commands, and instructions for copying this repository to your own GitHub account and committing/pushing changes.
