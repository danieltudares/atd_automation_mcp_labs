# AVD 6.4.0 → 6.5.0 Upgrade Verification Record

This record compares build outputs, preflight validation (Batfish), and live device state validation (ANTA) after
upgrading this repository from AVD 6.4.0 to **AVD 6.5.0**. Verification used a lab **already deployed through Labs 1–6
with 6.4.0**. The generated configurations were identical to 6.4.0, so no device redeployment was performed.

| Item | Value |
|---|---|
| Date | 2026-11-15 |
| AVD | `arista.avd` collection 6.5.0, `pyavd` 6.5.0 |
| Installed dependencies | `pyavd-utils` **0.0.13** (pyavd 6.5.0 pins `==0.0.13`), `anta` 1.11.0, `arista.eos` **12.3.0**, `ansible.netcommon` 8.8.0, `arista.cvp` 3.12.0 |
| Ansible | ansible-core 2.16.14 (6.5.0 collection requires `>=2.16.0,<2.22.0`) |
| Devices | cEOS-lab 4.36.0.1F, 24 devices + CVP (Labs 1–6 deployed) |
| Batfish | `batfish/allinone` 2026.08.27 build, `pybatfish` 2026.8.27.3685 |

<br>

## Results Overview

| Stage | Command | Result |
|---|---|---|
| Environment installation | `ansible-galaxy collection install arista.avd:==6.5.0`, `pip install pyavd==6.5.0 pyavd-utils==0.0.13` | Successful. `arista.eos` 12.3.0 and `ansible.netcommon` 8.8.0 installed as dependencies |
| Build | `make build_dc1`, `make build_dc2` | All 16 devices succeeded without warnings. **`intended/configs`, `structured_configs`, and `documentation` were byte-for-byte identical to 6.4.0 outputs** (all rendering tasks `changed=0`) |
| CI drift check | Same conditions as `ci/offline_build.sh` | No differences from committed `intended`/`documentation` |
| Batfish | `make preflight` | **PASS 29 / FAIL 0 / WARN 0 / SKIP 2** (same as baseline) |
| Batfish self-tests | `make preflight_selftest` | All 7 injected faults detected |
| ANTA | `make verify_dc1`, `make verify_dc2` (6.5.0 `anta_runner`) | Of 252 checks per DC: **180 passed / 16 failed / 56 skipped / 0 errors**, identical to 6.4.0. ANTA catalogs (`avd_catalogs/`) also unchanged |
| `arista.eos` 12.3.0 | `eos_command` (`show version`), `deploy_dc1_dci_eapi.yml --check --diff` | Worked correctly; both cores `changed=0` |

The 16 ANTA failures have the same cEOS environment causes as with 6.4.0.

- `VerifyMemoryUtilization` (8 devices): memory utilization around 92%, exceeding the 75% threshold. Memory is constrained in the container lab.
- `VerifyLoggingErrors` (8 devices): boot-time `HARDWARE-0-SYSTEM_IDENTIFICATION_FAILED` (expected on cEOS) and
  messages logged while BGP sessions were coming up.

<br>

## 1. Updated Version Pins

| Item | 6.4.0 | 6.5.0 | Notes |
|---|---|---|---|
| `pyavd-utils` | `==0.0.7` | `==0.0.13` | **pyavd pins an exact version**, so failing to update it together causes pip installation to fail |
| `anta` | `>=1.8.0` | `>=1.10.0` | This repository already uses 1.11.0 |
| `arista.eos` | (No explicit requirement; previously 11.0.1) | `>=12.2.0` | Collection installation automatically pulled 12.3.0 |

`arista.eos` supplies the `arista.eos.eos_config` module called directly by `deploy_dc{n}_eapi.yml` and
`deploy_dc{n}_dci_eapi.yml`. Because the major version changed, `eos_command` and `eos_config --check` were tested on real devices.

Version references were updated in `setup_env.sh`, `ci/requirements.txt`, `.github/workflows/pr-validate.yml`,
`README.md`, `CLAUDE.md`, `AGENTS.md`, and the current-version references in `lab guide/` (`ci-pipeline-guide.md`,
`claude-code-guide.md`, `codex-cli-guide.md`, `evpn-vxlan-labs.md`). Historical execution records were preserved.

<br>

## 2. Relevant Items from the 6.5.0 Release Notes

The 6.5.0 release notes list no breaking changes. New behavior-changing options are opt-in and default to `false`;
this lab enables none of them.

- `avd_design_future` (eos_designs): `allow_recursive_profile_inheritance`, `fix_mlag_ibgp_peering_ipv6_pool`,
  `fix_mlag_ibgp_peering_vrfs_address_families`, `fix_virtual_source_nat_address_families`,
  `only_configure_oob_mgmt_vrf_and_ipv4_static_routes_when_used`
- `eos_config_future` (eos_cli_config_gen): `new_bgp_peer_group_cli_order`

Two changes are visible in this lab:

- **`anta_runner` logging**: now follows Ansible verbosity; default runs show only warnings and errors.
  Use `-v` or higher to see detailed progress.
- **`cv_deploy`**: CloudVision passwords are masked in detailed results, and proxy environment variables are ignored.

> `fix_virtual_source_nat_address_families` relates to `ip address virtual source-nat`, used in Lab 6 (Connectivity Monitor).
> This build confirmed that the default (`false`) produces the same output as 6.4.0. Enabling it may change configurations;
> run `make build_dc{n}` and inspect `git diff` before using the changed configuration.

<br>

## 3. What Was Not Tested

- **Device redeployment (`make deploy_dc{n}_cvp`, `deploy_dc{n}_eapi`)**: generated configurations matched 6.4.0,
  so redeploying would not change device settings. The 6.5.0 `cv_deploy` behavior (creating/executing CVP change controls)
  was therefore not exercised. It will be checked during the next lab that changes configurations.
- **Repeating initial setup from the README**: unlike the 6.4.0 verification (`avd-6.4-upgrade-verification.md`),
  this did not rebuild a fresh lab from scratch.

<br>

## 4. Reference — `pybatfish` Missing after an ATD Restart

An ATD restart resets packages installed with pip. `setup_env.sh` reinstalls pyavd/anta but not `pybatfish`,
so `make preflight` may fail with `ModuleNotFoundError: No module named 'pybatfish'`.
If `../batfish-service/` remains, reinstall from the image's wheel (or rerun `make bf_install`).

```bash
python3 -m pip install ../batfish-service/rootfs/pybatfish-*.whl
make bf_start
```
