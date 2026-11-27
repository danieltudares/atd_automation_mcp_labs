# Checking Arista Security Advisories with ANTA PSIRT

Use the `anta psirt` command in ANTA 1.11.0 to check whether **currently running** devices are affected by
Arista Security Advisories (SAs). It compares EOS versions and sends `show` commands to assess the conditions
needed for a vulnerability to apply, such as whether SSH is enabled or PIM sparse-mode is configured.

> **[PREVIEW]** `anta psirt` is an ANTA preview feature. Command options and result formats may change without notice.

| Category | Details |
|---|---|
| Targets | All **active** EOS devices in `sites/dc{n}/inventory.yml` (spine/leaf/border-leaf/core/host, excluding CVP) |
| Device impact | None — runs only `show` commands and does not change configurations |
| Duration | About 10 seconds per DC (12 devices × 57 advisories with ANTA 1.11.0) |
| Output files | `sites/dc{n}/anta/reports/psirt_report.md`, `psirt_report.csv` |

<br>

## 1. Preparation

The `anta` CLI requires the `[cli]` extra (`setup_env.sh` already installs it this way).

```bash
python3 -m pip install "anta[cli]==1.11.0"
anta psirt --help
```

If you see `The ANTA command line client could not run because the required dependencies were not installed.`,
`anta` was installed without `[cli]`. Reinstall with the command above.

Credentials are resolved in this order, so the ATD lab needs no additional configuration.

| Item | Lookup Order |
|---|---|
| Username | `ANTA_USERNAME` → default `arista` |
| Password | `ANTA_PASSWORD` → `LABPASSPHRASE` → `password:` in `~/.config/code-server/config.yaml` |

<br>

## 2. Running the Checks

```bash
make psirt        # dc1 + dc2
make psirt_dc1    # DC1 only
make psirt_dc2    # DC2 only
```

`make psirt` runs `psirt/run_psirt.py`, which performs the following steps for each DC.

1. Read `sites/dc{n}/inventory.yml` and create an ANTA inventory (`sites/dc{n}/anta/psirt_inventory.yml`).
   - Commenting or uncommenting Border Leafs for each lab stage changes the check targets accordingly.
   - Devices without `ansible_host` (`s{n}-core1/2`) are reached by hostname.
2. Run `anta psirt ... md-report` and `anta psirt ... csv` in sequence.
3. Print a terminal summary containing only Affected, Inconclusive, and Error results.

The commands use `--ignore-status`, so `make` does not fail when an applicable advisory is found. Review the summary
and report files for results.

To run commands directly, use the examples below (`run_psirt.py` must have run once to create the inventory).

```bash
export ANTA_USERNAME=arista ANTA_PASSWORD=$LABPASSPHRASE
INV=sites/dc1/anta/psirt_inventory.yml

anta psirt -i $INV --insecure md-report --md-output /tmp/psirt.md
anta psirt -i $INV --insecure -d s1-leaf1 -t SA147 csv --csv-output /tmp/sa147.csv   # One device and one advisory only
anta psirt -i $INV --insecure --hide success --hide skipped md-report --md-output /tmp/psirt.md
anta psirt -i $INV --dry-run md-report --md-output /tmp/x.md                          # Preview the execution plan without connecting to devices
```

<br>

## 3. Reading the Results

| Result | Meaning | Action |
|---|---|---|
| 🛑 Affected | Both version and operating conditions apply | Upgrade to a fixed EOS release or apply the advisory's workaround |
| ❓ Inconclusive | Version is affected, but device state alone cannot establish applicability | Compare the result message's `Unresolved:` items against the advisory and assess manually |
| 🛡️ Mitigated | Affected, but a workaround is already applied | Plan an upgrade |
| ✅ Not affected | Version is unaffected, or the feature is disabled | None |

The CSV records **one row per vulnerability (CVE)**. Key columns are:

- `Advisory Result`: assessment at the SA level
- `Vulnerability Result`, `Vulnerability Result Messages`: per-CVE assessment and supporting evidence (which package versions or features make it applicable)
- `Vulnerability Remediation`: fixed release information

<br>

## 4. Measured Lab Results (2026-11-15, ANTA 1.11.0, cEOS-lab `4.36.0.1F` Engineering Build, 24 Devices)

The advisories available for checking depend on the ANTA version. These results compare ANTA 1.10.0 and 1.11.0
on the same devices on the same day.

| ANTA | Advisories Checked | 🛑 Affected | ❓ Inconclusive |
|---|---|---|---|
| 1.10.0 (2026-09-10) | 35 (SA0117–SA0178) | 3 | 1 |
| 1.11.0 (2026-11-10) | 57 (+SA0201, SA0205–SA0225) | **8** | 1 |

ANTA 1.11.0 results:

| SA | Severity | Result | Cause | Fixed Version |
|---|---|---|---|---|
| SA0147 | Critical | 🛑 24/24 | OpenSSH 9.9p1 (3 client issues, 1 sshd issue — SSH enabled) | CVE-2026-60002: 4.35.6M or later. Others: no fixed release yet |
| SA0201 🆕 | Critical | 🛑 24/24 | EOS trust store + TerminAttr `v1.44.0` may trust compromised CA certificates | 4.36.3.2M / 4.37.0F or later **+ TerminAttr upgrade** |
| SA0208 🆕 | Critical | 🛑 20/24 | BGP + `service routing protocols model multi-agent` — crafted packets crash the BGP agent | 4.36.3M / 4.37.0F or later |
| SA0162 | Critical | ❓ 24/24 | gNSI Certz/Bootz. Version is affected, but the initial Bootz CertzProfile certificate stage has passed, so applicability cannot be confirmed | 4.36.1F or later |
| SA0207 🆕 | High | 🛑 20/24 | BGP + multi-agent — crafted messages repeatedly reset BGP sessions | 4.36.3M / 4.37.0F or later |
| SA0218 🆕 | High | 🛑 24/24 | eAPI + management HTTP default services enabled — files in the switch filesystem may be exposed | 4.36.3.2M / 4.37.0F or later |
| SA0152 | Medium | 🛑 24/24 | AAA login authentication + password-based SSH/Telnet services enabled | 4.36.1F or later |
| SA0153 🆕 | Medium | 🛑 24/24 | Enabling certain agent traces may log private keys/passwords in plaintext (assessment logic corrected in 1.11.0) | 4.36.2F or later + clean logs if tracing was ever enabled |
| SA0159 | Medium | 🛑 24/24 | IGMP snooping agent (affected based on version alone) | 4.36.2F or later |
| Remaining 48 | — | ✅ 24/24 | — | — |

🆕 marks items that ANTA 1.10.0 did not check or reported as Not affected.

**Why SA0207/SA0208 affect 20/24 devices:** `s{n}-host1/2` do not run BGP and are Not affected. Spines, leafs,
border leafs, and cores all run BGP with the multi-agent model and are affected. This shows how **feature configuration
can change results** even with the same EOS image.

**Upgrade target:** With 1.10.0, 4.36.2F or later was sufficient. With 1.11.0, resolving SA0201 and SA0218 also requires
**EOS 4.36.3.2M or later (or 4.37.0F or later) and a TerminAttr upgrade**. This leaves only SA0147;
until fixes are available, avoid SSH/SCP/SFTP connections from devices to untrusted servers.

> **Rerun checks after upgrading ANTA.** Even with unchanged devices and configurations, newly published advisories
> or corrected assessment logic can change the results, as the increase from 3 to 8 Affected advisories shows.
> See ANTA releases at <https://github.com/aristanetworks/anta/releases>.

<br>

## 5. Relationship to Other Validation Stages

| Stage | Tool | What It Checks |
|---|---|---|
| Before deployment | `make preflight` (Batfish) | Logical errors in intended configurations |
| After deployment | `make verify_dc{n}` (ANTA NRFU) | Fabric state (BGP, EVPN, MLAG, interfaces) |
| Ad hoc / scheduled | `make psirt` (ANTA PSIRT) | Security vulnerability applicability in the running EOS version |

PSIRT checks do not change configurations, so they can run at any time regardless of lab order. EOS upgrades
and enabling/disabling relevant features change the results; rerun before and after those changes to compare.
