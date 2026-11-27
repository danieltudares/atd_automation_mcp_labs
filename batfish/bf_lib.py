"""Batfish snapshot builder and session helpers.

This repository has three configuration sources:
  1. AVD-generated fabric configurations   sites/dc{n}/intended/configs/*.cfg   (complete running-config)
  2. Static DCI core configurations        sites/dc{n}/dci_configs/*.cfg        (partial configuration snippets)
  3. Static server endpoint configurations sites/dc{n}/host_configs/*.cfg       (partial configuration snippets)

Sources 2/3 are snippets pushed through eos_config and have no hostname line. Batfish requires
a hostname in each configuration, so snapshot creation normalizes them by adding it from the filename.
The original files are never modified.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SNAPSHOT_ROOT = REPO / "batfish" / "snapshots"

# Extract remote device/interface names from descriptions.
# Covers AVD's P2P_s1-spine1_Ethernet2 / MLAG_s1-leaf2_Ethernet1 / SERVER_s1-host1_Ethernet1,
# as well as static configurations using P2P_LINK_TO_s1-brdr1_Ethernet4 / DCI_P2P_LINK_TO_s2-core1_Ethernet4 /
# PortChan1_s1-leaf1_Ethernet4.
PEER_RE = re.compile(r"(s[12]-[a-z0-9]+)_(Ethernet[\d/]+)\s*$", re.IGNORECASE)

# Physical links that cannot be inferred automatically because descriptions are absent (core1 <-> core2 port-channel members).
# The configurations contain only channel-group 16, with no remote endpoint information anywhere in the files.
L1_OVERRIDES = [
    ("s1-core1", "Ethernet1", "s1-core2", "Ethernet1"),
    ("s1-core1", "Ethernet6", "s1-core2", "Ethernet6"),
    ("s2-core1", "Ethernet1", "s2-core2", "Ethernet1"),
    ("s2-core1", "Ethernet6", "s2-core2", "Ethernet6"),
]

DC_SOURCES = {
    "dc1": ["sites/dc1/intended/configs", "sites/dc1/dci_configs", "sites/dc1/host_configs"],
    "dc2": ["sites/dc2/intended/configs", "sites/dc2/dci_configs", "sites/dc2/host_configs"],
}


# First line of EOS `show running-config`. Without this header, Batfish misidentifies the configuration
# as Cisco IOS and cannot parse EOS-specific syntax such as `vrf instance` or `neighbor X peer group Y`.
EOS_HEADER = "! device: {hostname} (cEOS-lab, EOS-4.36.0F)\n!\n"


def _normalize(text: str, hostname: str) -> str:
    """Normalize configurations for Batfish parsing without modifying the original files."""
    if not re.search(r"^hostname\s+\S+", text, re.MULTILINE):
        text = f"hostname {hostname}\n!\n" + text
    text = EOS_HEADER.format(hostname=hostname) + text
    # Normalize lowercase/spaced forms such as 'interface ethernet1' / 'interface port-channel 16' to standard EOS syntax.
    text = re.sub(r"^interface ethernet\s*", "interface Ethernet", text, flags=re.MULTILINE)
    text = re.sub(r"^interface port-channel\s*", "interface Port-Channel", text, flags=re.MULTILINE)
    text = re.sub(r"^interface vlan\s*", "interface Vlan", text, flags=re.MULTILINE)
    return text


def _iter_interfaces(text: str):
    """Iterate over (interface name, lines inside the block).

    AVD-generated configurations indent interface subcommands, but handwritten snippets in
    dci_configs/host_configs do not. Indentation therefore cannot mark the end of a block;
    close it only when the next stanza (interface/router/vlan/vrf/hostname) starts.
    """
    block_start = re.compile(r"^(interface|router|vlan|vrf|hostname)\b", re.IGNORECASE)
    current = None
    body: list[str] = []
    for line in text.splitlines():
        if block_start.match(line):
            if current:
                yield current, body
            m = re.match(r"^interface (\S+)\s*$", line)
            current, body = (m.group(1) if m else None), []
            continue
        if current is not None:
            body.append(line.strip())
    if current:
        yield current, body


def build_layer1(config_dir: Path) -> dict:
    """Infer the physical topology from interface descriptions in configuration files."""
    edges = []
    seen = set()

    def add(n1, i1, n2, i2):
        key = (n1, i1, n2, i2)
        if key in seen:
            return
        seen.add(key)
        edges.append(
            {
                "node1": {"hostname": n1, "interfaceName": i1},
                "node2": {"hostname": n2, "interfaceName": i2},
            }
        )

    hostnames = set()
    for cfg in sorted(config_dir.glob("*.cfg")):
        hostnames.add(cfg.stem)

    for cfg in sorted(config_dir.glob("*.cfg")):
        node = cfg.stem
        text = cfg.read_text()
        for ifname, body in _iter_interfaces(text):
            if not ifname.lower().startswith("ethernet"):
                continue
            desc = next((l for l in body if l.lower().startswith("description ")), None)
            if not desc:
                continue
            m = PEER_RE.search(desc[len("description "):].strip())
            if not m:
                continue
            peer, peer_if = m.group(1), m.group(2)
            if peer not in hostnames:
                continue
            add(node, ifname, peer, peer_if)
            add(peer, peer_if, node, ifname)

    for n1, i1, n2, i2 in L1_OVERRIDES:
        if n1 in hostnames and n2 in hostnames:
            add(n1, i1, n2, i2)
            add(n2, i2, n1, i1)

    return {"edges": edges}


def build_snapshot(name: str, dcs: list[str]) -> Path:
    """Create a snapshot directory (configs/ + batfish/layer1_topology.json) and return its path."""
    snap = SNAPSHOT_ROOT / name
    if snap.exists():
        shutil.rmtree(snap)
    cfgdir = snap / "configs"
    cfgdir.mkdir(parents=True)

    copied = []
    for dc in dcs:
        for rel in DC_SOURCES[dc]:
            src = REPO / rel
            if not src.is_dir():
                continue
            for cfg in sorted(src.glob("*.cfg")):
                text = _normalize(cfg.read_text(), cfg.stem)
                (cfgdir / cfg.name).write_text(text)
                copied.append(cfg.stem)

    l1 = build_layer1(cfgdir)
    bfdir = snap / "batfish"
    bfdir.mkdir()
    (bfdir / "layer1_topology.json").write_text(json.dumps(l1, indent=2))
    return snap


def anycast_ips() -> set[str]:
    """Return anycast addresses declared with `ip address virtual` / `ip virtual-router address`."""
    ips = set()
    for dc, rels in DC_SOURCES.items():
        for rel in rels:
            src = REPO / rel
            if not src.is_dir():
                continue
            for cfg in src.glob("*.cfg"):
                for line in cfg.read_text().splitlines():
                    line = line.strip()
                    m = re.match(r"ip (?:address virtual|virtual-router address) (\d+\.\d+\.\d+\.\d+)", line)
                    if m:
                        ips.add(m.group(1))
    return ips


def mlag_pairs() -> dict[str, str]:
    """Infer MLAG peers from `description MLAG_<peer>_...` in configurations."""
    pairs: dict[str, str] = {}
    for rels in DC_SOURCES.values():
        for rel in rels:
            src = REPO / rel
            if not src.is_dir():
                continue
            for cfg in src.glob("*.cfg"):
                m = re.search(r"description MLAG_(s[12]-[a-z0-9]+)_", cfg.read_text())
                if m:
                    pairs[cfg.stem] = m.group(1)
    return pairs


def vtep_source_interfaces() -> dict[str, str]:
    """Return each device's VXLAN source-interface (usually Loopback1)."""
    out: dict[str, str] = {}
    for rels in DC_SOURCES.values():
        for rel in rels:
            src = REPO / rel
            if not src.is_dir():
                continue
            for cfg in src.glob("*.cfg"):
                m = re.search(r"^\s*vxlan source-interface (\S+)", cfg.read_text(), re.MULTILINE)
                if m:
                    out[cfg.stem] = m.group(1)
    return out
