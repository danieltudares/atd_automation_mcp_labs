# EOS MCP Server (Read-Only)

This configuration connects [aristanetworks/eos-mcp-server](https://github.com/aristanetworks/eos-mcp-server) to the 24 ATD lab devices
(s1/s2-spine, leaf, brdr, core, host), allowing Claude Code to query `show` commands, facts, logs, and running configurations.
The server itself has no configuration modification capability (eAPI, read-only).

| File | Purpose |
|---|---|
| `install.sh` | Install Node.js 24 (`~/.local/node`) + `@aristanetworks/eos-mcp-server@0.6.1-beta` |
| `inventory.yml` | Device/group list (`dc1`, `dc2`, `dc1_fabric`, `dc1_leafs`, `dc2_dci`, …). Excludes CVP |
| `eos-mcp-server.yml` | Runtime settings such as timeouts and concurrency |
| `run-eos-mcp.sh` | Startup wrapper. Reads the lab password from the code-server configuration and injects it as `EOS_MCP_PASSWORD` (never saved to a file) |
| `topology.py` | Collect facts/LLDP/IP/interface state/port-channels/BGP/MLAG/VTEPs from 24 devices through MCP tools and generate `topology.html` (interfaces at both link ends, DCI core section, VXLAN tunnels, clickable device details). See `lab guide/eos-mcp-server-guide.md` §7-4 |

Claude Code registration is in `.mcp.json` at the repository root (project scope).

## Usage

```bash
./mcp/install.sh                          # Once per lab session
./mcp/run-eos-mcp.sh probe --target dc1   # Check eAPI connectivity
python3 mcp/topology.py                   # Generate topology HTML → mcp/topology.html
claude                                    # Run from the repository root → approve the 'eos' MCP server
```

Then ask Claude Code, for example: "Show BGP EVPN session status for the dc1 leafs" or "Show the router bgp section of s1-brdr1's running-config."

## Notes

- The inventory is read once at server startup. After editing it, reconnect through `/mcp`.
- Only individual `show` commands are allowed (no pipes or redirection), with up to 5 commands per request.
- The lab account (`arista`) has administrator privileges, so AAA does not enforce read-only access.
