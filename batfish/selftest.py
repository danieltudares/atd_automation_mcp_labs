#!/usr/bin/env python3
"""Self-tests that verify preflight.py detects actual faults.

Clone a valid configuration snapshot, deliberately inject faults, and verify the relevant checks fail.
Original repository configurations are never modified; only snapshot copies are changed.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from preflight import FAIL, PASS, Preflight  # noqa: E402


def break_evpn_gateway(cfgdir: Path):
    """Reproduce incomplete Lab 3: remove remote EVPN peering/re-origination from Border Leafs."""
    for cfg in cfgdir.glob("*brdr*.cfg"):
        lines = [l for l in cfg.read_text().splitlines()
                 if "EVPN-OVERLAY-REMOTE-PEERS" not in l and "domain remote" not in l]
        cfg.write_text("\n".join(lines) + "\n")


def break_mtu(cfgdir: Path):
    """Lower the MTU on only one end of a DCI P2P link (a typical manual error)."""
    cfg = cfgdir / "s1-brdr1.cfg"
    text = cfg.read_text()
    text = re.sub(r"(interface Ethernet4\n(?:.*\n)*?   mtu )9214", r"\g<1>1500", text, count=1)
    cfg.write_text(text)


def break_duplicate_ip(cfgdir: Path):
    """Assign the same Loopback0 (router ID) address to different leafs."""
    cfg = cfgdir / "s1-leaf3.cfg"
    text = cfg.read_text()
    text = re.sub(r"(interface Loopback0\n(?:.*\n)*?   ip address )10\.1\.0\.\d+/32",
                  r"\g<1>10.1.0.14/32", text, count=1)
    cfg.write_text(text)


def break_dci_link(cfgdir: Path):
    """Shut down inter-core DCI links; breaking the underlay should bring down inter-DC BGP."""
    cfg = cfgdir / "s1-core1.cfg"
    text = cfg.read_text().replace(
        "description DCI_P2P_LINK_TO_s2-core1_Ethernet4\nno switchport\nno shutdown",
        "description DCI_P2P_LINK_TO_s2-core1_Ethernet4\nno switchport\nshutdown")
    cfg.write_text(text)


def break_edge_vtep_route(cfgdir: Path):
    """Add a static route on the edge (Border Leaf) that sends the remote DC VTEP to Null0.

    EVPN peering uses Loopback0 (10.1.0.102), while VXLAN encapsulation uses Loopback1 (10.1.1.102).
    All BGP sessions therefore remain Established while only the data plane fails, a fault invisible
    to `show bgp evpn summary` and ANTA's BGP checks.
    """
    for name in ("s1-brdr1", "s1-brdr2"):
        cfg = cfgdir / f"{name}.cfg"
        cfg.write_text(cfg.read_text().replace(
            "ip route 0.0.0.0/0 192.168.0.1",
            "ip route 0.0.0.0/0 192.168.0.1\nip route 10.1.1.102/32 Null0", 1))


GOOD_DCI_ACL = [
    "10 permit icmp any any",
    "20 permit tcp any any eq bgp",
    "30 permit tcp any eq bgp any",
    "40 permit udp any any eq 4784",
    "50 permit udp any any eq 4789",
    "1000 deny ip any any",
]


def _apply_dci_acl(cfgdir: Path, entries: list[str]):
    """Apply DCI-EDGE-IN inbound on s1-brdr1/2 interfaces facing the DCI (Ethernet4/5)."""
    acl = "ip access-list DCI-EDGE-IN\n" + "".join(f"   {e}\n" for e in entries) + "!\n"
    for name in ("s1-brdr1", "s1-brdr2"):
        cfg = cfgdir / f"{name}.cfg"
        text = cfg.read_text()
        text = re.sub(r"(interface Ethernet[45]\n(?:   .*\n)*?   ip address \S+\n)",
                      r"\g<1>   ip access-group DCI-EDGE-IN in\n", text)
        text = text.replace("\nend", "\n" + acl + "end", 1)
        cfg.write_text(text)


def break_dci_acl_no_vxlan(cfgdir: Path):
    """Omit the VXLAN (UDP 4789) permit rule while tightening the DCI ACL.

    ICMP and BGP remain permitted, so ping, BGP, and ICMP-based VTEP checks all appear healthy,
    while only VXLAN packets to the remote DC are dropped at the Border Leaf.
    """
    _apply_dci_acl(cfgdir, [e for e in GOOD_DCI_ACL if "4789" not in e])


def break_dci_acl_shadowed(cfgdir: Path):
    """Insert 'deny tcp any any' at seq 15 to shadow later BGP permit rules (ordering error)."""
    _apply_dci_acl(cfgdir, GOOD_DCI_ACL[:1] + ["15 deny tcp any any"] + GOOD_DCI_ACL[1:])


CASES = [
    ("Lab 3 evpn_gateway not applied", break_evpn_gateway,
     ["EVPN Gateway remote peering", "EVPN route re-origination markers"], [3]),
    ("DCI P2P link MTU mismatch", break_mtu, ["L3 link MTU"], []),
    ("Duplicate leaf router ID", break_duplicate_ip, ["Duplicate IPs"], []),
    ("Inter-core DCI links shut down", break_dci_link, ["BGP session establishment (model)"], [3]),
    ("Remote VTEP blackhole at edge (Border Leaf)", break_edge_vtep_route, ["VTEP reachability"], [3]),
    ("VXLAN (UDP 4789) omitted from DCI ACL", break_dci_acl_no_vxlan,
     ["VXLAN (UDP 4789) reachability", "DCI ACL policy"], []),
    ("DCI ACL rule ordering error (BGP permit rule shadowed)", break_dci_acl_shadowed,
     ["ACL line reachability", "DCI ACL policy", "BGP session establishment (model)"], []),
]


def main():
    rc = 0
    for i, (title, mutator, expect_fail, labs) in enumerate(CASES):
        print(f"\n{'='*72}\n[Self-test {i+1}/{len(CASES)}] {title}\n{'='*72}")
        pf = Preflight(["dc1", "dc2"], snap_name=f"selftest-{i+1}", mutator=mutator)
        pf.run(labs)
        got = {r.name: r.status for r in pf.results}
        for name in expect_fail:
            status = got.get(name, "(not checked)")
            ok = status == FAIL
            rc |= 0 if ok else 1
            print(f"\n  Expected: '{name}' → FAIL / actual: {status}  {'OK' if ok else '<<< ERROR'}")
        others = [n for n, s in got.items() if s == FAIL and n not in expect_fail]
        if others:
            print(f"  Note: additional checks failed as a consequence — {', '.join(others)}")
    print(f"\n{'='*72}\nSelf-tests complete: {'all faults detected correctly' if rc == 0 else 'some faults were not detected'}\n{'='*72}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
