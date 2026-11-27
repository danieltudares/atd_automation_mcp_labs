# CI Pipeline Guide (GitHub Actions)

> **Key point** — Opening a PR against `main` makes GitHub automatically run **build → drift check → Batfish validation**.
> It does not connect to lab devices or use passwords. A failed PR can indicate a change that would cause an outage if deployed.

```
Open PR ──▶ build (AVD 6.5.0 build + drift check) ──▶ batfish (preflight + selftest)
              └─ avd-next (build with latest AVD; advisory, does not block merging)
```

## 1. What Is Checked

| Job | Check | If It Fails |
|---|---|---|
| `AVD build + drift check` | Does rebuilding from `group_vars` match the committed `intended/` and `documentation/` files? | Build outputs were not committed → run `make build_dc1 build_dc2` and commit the generated files too |
| `Batfish preflight` | 11 common checks + Lab 1–6 checks (`preflight.py --dc all --labs all`), 7 self-tests | Configuration could cause an outage → review the ✘ entries in the report |
| `Next AVD version` | Configuration changes when built with the latest AVD | Does not block merging (advance upgrade check) |

## 2. Viewing PR Results

At the bottom of the PR, select **Checks** → `pr-validate` → **Summary**.

| Item | Contents |
|---|---|
| Device configuration changes | Per-device table of added/deleted lines; expand for the full configuration diff |
| Batfish report | PASS/FAIL table for each check, plus failure details |
| Artifacts | `intended-configs` (generated configurations and diff patch), `batfish-report` |

## 3. Verified Test Scenarios

These results were verified using actual PRs.

| PR | Change | build | Batfish | Detected Issue |
|---|---|---|---|---|
| #1 | Add CI (no device configuration changes) | ✔ | ✔ | — |
| #2 | §7-A Null0 static route | ✔ | ✘ | `VTEP reachability` |
| #3 | Add ACL checks (ACL remains commented out) | ✔ | ✔ | — |
| #4 | Omit VXLAN rule from §7-B DCI ACL | ✔ | ✘ | `VXLAN (UDP 4789) reachability`, `DCI ACL policy` |

In #2 and #4, **build passes but Batfish fails**, which is the expected protection.
These changes have valid syntax and build successfully, but break the data plane.

## 4. PR Guidelines

1. Edit `group_vars` → run `make build_dc1 build_dc2` → **commit the generated files too**.
2. You can run the same checks locally before opening a PR:

```bash
./ci/offline_build.sh               # Build + drift check (same as the CI build job)
./ci/config_diff_summary.sh main    # Summarize device configuration changes relative to main
make preflight                      # Batfish validation (requires the Batfish service)
```

## 5. Repository Settings (One-Time Administrator Setup)

| Setting | Location | Effect |
|---|---|---|
| Required checks | Settings → Branches → `main` → *Require status checks*: `AVD build + drift check`, `Batfish preflight` | Disables merging when required checks fail |
| Enable Actions | Enable the Actions tab after copying the repository to your account | Enables CI in the copy |

## 6. Design Notes

| Item | Details |
|---|---|
| Security | Public repository → uses only `pull_request` + `contents: read`, with no secrets. Never attach a self-hosted runner to PRs |
| Offline build | Build playbooks use `gather_facts: false`; if vault files are missing, `offline_build.sh` creates dummy files and removes them afterward |
| Batfish version | Update `batfish/install_batfish.sh` and the workflow's `BATFISH_TAG` together to the same value (`2026.08.27.3685`) |
| pybatfish | The image's wheel is deleted after installation and is unavailable on PyPI → mount the repository into the container and **run with pybatfish inside the container** |
| Toolchain | `ci/requirements.txt` (same versions as setup_env.sh) |

## 7. Next Steps (Planned)

Merge to `main` → ATD self-hosted runner → `atd-lab` environment approval → CVP deployment → automatic ANTA + ping matrix validation
