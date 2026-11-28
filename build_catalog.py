#!/usr/bin/env python3
"""Rebuild qemu_catalog.json: the QEMU devices in the Device list, following ishare2.

ishare2 image folders are named after EVE-NG/PNETLab templates (vios-..., vmxvcp-..., huaweiar1k-...).
This reads those templates (PNETLab, EVE-NG, the ishare2 repo, and the .yml files shipped next to
images in the ishare2 index), keeps the ones ishare2 has images for, and converts them to NetLab settings.
Developer tool (needs PyYAML and internet): python3 build_catalog.py
"""
import json
import re
import shlex
import sys
import urllib.request
from pathlib import Path

import yaml

OUT = Path(__file__).resolve().parent / "qemu_catalog.json"
GH = "https://api.github.com/repos"
RAW = "https://raw.githubusercontent.com"
# later sources win: EVE-NG, then PNETLab, then the ishare2 repo, then the ishare2 index
TEMPLATE_DIRS = [("xzjt/EVE-NG-RVO", "master", "html/templates/intel"),
                 ("pnetlab/pnetlab_main", "main", "templates"),
                 ("pnetlabrepo/ishare2", "main", "templates")]
INDEX_RELEASE = f"{GH}/ishare2-org/mirrors/releases/latest"

# ishare2 names that use another template's folder name, and the names NetLab 1.x used
ALIASES = {"iosv": "vios", "iosvl2": "viosl2", "cat8000v": "catalyst8000v", "c8000v": "catalyst8000v",
           "fortigate": "fortinet", "windows": "win", "huaweine40": "ne40e"}

# hand-checked settings, applied over the template's
OVERRIDES = {
    "mikrotik": {"label": "MikroTik CHR", "category": "router", "nic": "e1000", "disk_if": "ide", "ram": 256,
                 "ifaces": 4, "iface_prefix": "ether", "iface_start": 1, "iface_names": []},
    "vyos": {"label": "VyOS", "category": "router", "ram": 512, "ifaces": 4, "iface_prefix": "eth", "iface_start": 0},
    "vios": {"label": "Cisco vIOS", "category": "router", "nic": "e1000", "ram": 512, "ifaces": 4,
             "iface_prefix": "Gi0/", "iface_start": 0},
    "viosl2": {"label": "Cisco vIOS-L2", "category": "switch", "nic": "e1000", "ram": 768, "ifaces": 8},
    "catalyst8000v": {"label": "Cisco Catalyst 8000v", "category": "router", "ram": 4096, "ifaces": 4,
                      "iface_prefix": "Gi", "iface_start": 1},
    "openwrt": {"label": "OpenWrt", "category": "router", "ram": 128, "ifaces": 3},
    "cumulus": {"label": "Cumulus VX", "category": "switch", "ram": 768, "ifaces": 8,
                "iface_names": ["eth0"], "iface_prefix": "swp", "iface_start": 1},
    "opnsense": {"label": "OPNsense", "category": "firewall", "ram": 1024, "ifaces": 4,
                 "iface_prefix": "vtnet", "iface_start": 0},
    "pfsense": {"label": "pfSense", "category": "firewall", "ram": 1024, "ifaces": 4,
                "iface_prefix": "vtnet", "iface_start": 0},
    "fortinet": {"label": "Fortinet", "category": "firewall", "ram": 2048, "ifaces": 4,
                 "iface_prefix": "port", "iface_start": 1},
    "asav": {"label": "Cisco ASAv", "category": "firewall", "ram": 2048, "ifaces": 4,
             "iface_names": ["Management0/0"], "iface_prefix": "Gi0/", "iface_start": 0},
    "vsrx": {"label": "Juniper vSRX", "category": "firewall", "cpu": 2, "ram": 4096, "ifaces": 4,
             "iface_names": ["fxp0"], "iface_prefix": "ge-0/0/", "iface_start": 0},
    "paloalto": {"label": "Palo Alto VM-Series", "category": "firewall", "cpu": 2, "ram": 6656, "ifaces": 4,
                 "iface_names": ["mgmt"], "iface_prefix": "ethernet1/", "iface_start": 1},
    "linux": {"label": "Linux", "category": "host", "ram": 1024, "ifaces": 1, "iface_prefix": "eth", "iface_start": 0},
    "win": {"label": "Windows", "category": "host", "nic": "e1000", "disk_if": "ide", "cpu": 2, "ram": 4096,
            "ifaces": 1, "console": "vnc"},
    "win10": {"label": "Windows 10", "category": "host"},
    "winserver": {"category": "host"},
    "kali": {"category": "host"},
    "alpine": {"label": "Alpine Linux", "category": "host"},
    "ostinato": {"category": "host"},
    **{k: {"category": "other"} for k in ("clearpass", "riverbed", "vnam", "brocadevadx", "a10")},
    "esxi": {"category": "other"},
    "juniper": {"category": "router"},  # Juniper vEVO (vJunos-Evolved)
    "rg": {"category": "router"},
    "vjunosevoefi": {"label": "Juniper vJunos-Evolved (EFI)", "category": "router", "cpu": 4, "ram": 8192, "ifaces": 12,
                     "iface_names": ["re0:mgmt-0"], "iface_prefix": "et-0/0/", "iface_start": 0},
    # newer Juniper images without an EVE-NG template in the sources above (settings from Juniper's KVM guide)
    # two-VM devices: the control plane VM and the forwarding VM talk over an internal link ("pair")
    "vmxvcp": {"label": "Juniper vMX VCP", "category": "router", "ifaces": 2, "iface_names": ["em0", "em1 int"],
               "pair": {"with": "vmxvfp", "iface": 1, "peer_iface": 1, "label": "VFP"}},
    "vmxvfp": {"label": "Juniper vMX VFP", "category": "router", "ifaces": 12, "iface_names": ["ext", "int"],
               "iface_prefix": "ge-0/0/", "iface_start": 0,
               "pair": {"with": "vmxvcp", "iface": 1, "peer_iface": 1, "label": "VCP"}},
    "vqfxre": {"label": "Juniper vQFX RE", "category": "switch", "ifaces": 15,
               "iface_names": ["em0", "em1 int", "em2 unused"], "iface_prefix": "xe-0/0/", "iface_start": 0,
               "pair": {"with": "vqfxpfe", "iface": 1, "peer_iface": 1, "label": "PFE"}},
    "vqfxpfe": {"label": "Juniper vQFX PFE", "category": "switch", "ifaces": 2, "iface_names": ["em0", "em1 int"],
                "pair": {"with": "vqfxre", "iface": 1, "peer_iface": 1, "label": "RE"}},
    "vjunosrouter": {"label": "Juniper vJunos-router", "category": "router", "cpu": 4, "ram": 5120, "ifaces": 10,
                     "iface_names": ["fxp0"], "iface_prefix": "ge-0/0/", "iface_start": 0,
                     "extra": ["-smbios", "type=1,product=VM-VMX,family=lab"]},
    "vjunosswitch": {"label": "Juniper vJunos-switch", "category": "switch", "cpu": 4, "ram": 5120, "ifaces": 10,
                     "iface_names": ["fxp0"], "iface_prefix": "ge-0/0/", "iface_start": 0,
                     "extra": ["-smbios", "type=1,product=VM-VEX,family=lab"]},
}

ICON_CATEGORY = [
    ("firewall", r"firewall|router_fw|checkpoint|asa|srx|sophos|sonicwall|stormshield|paloalto|panorama|fvnf|"
                 r"h3cvfw|hillstone|qax|sangfor|ips|wsa|esa|pulse|stealth"),
    ("switch", r"switch|nexus|qfx|^ce\.png|aristasw|^cx\.png"),
    ("router", r"^router\.png|csr|^xr\.png|sros|junipermx|vedge|veloedge|^ne|h3cvsr|h3cvbras|turbo|openwrt|ikuai|"
               r"panabit|sp_edge|ruijieroute"),
    ("host", r"desktop|mac_pc|linux|android|tablet"),
]
NAME_CATEGORY = [
    ("firewall", r"^(asa|cpsg|cpsms|firepower|ftd|fmc|kerio|untangle|watchguard|barracuda|cyberoam|sterra|"
                 r"huaweiusg|huaweiwaf|ruijiefirewall|clavister|sophos|sonic)"),
    ("switch", r"^(veos|nxos|cat9k|cat9000|arubacx|dellos|extreme|vqfx|ce\d|cumulus|ruijieswitch|h3cvswitch|picos|cx$)"),
    ("router", r"^(vios|xrv|iosxr|csr|isrv|vmx|junipervrr|huaweiar|ne\d|timos|h3cvsr|danos|tnsr|6wind|vtedge|"
               r"ruijieroute|hpvsr|mikrotik|vyos)"),
    ("host", r"^(win|linux|kali|alpine|ubuntu|centos|debian|macos|osx|freebsd|tcl|server)"),
]
# device icon by template icon or name (default: by category)
ICONS = [
    ("lb", r"load balancer|^(bigip|bigiq|a10|alteon|nsvpx|brocadevadx|kemp|radware|h3cvlb|zeus)"),
    ("wlc", r"vwlc|aruba_ctrl|^(c9800cl|vwlc|aruba$|arubamm|vsz)"),
    ("hypervisor", r"esxi|proxmox|openstack|^(esxi|proxmox|openstack|nutanix)"),
    ("controller", r"vmanage|vsmart|vbond|ise\.png|prime|panorama|junosspace|dcnm|apic|stealthmc|veloorch|vdirector|"
                   r"vanalytic|sp_orch|^(vtmgmt|vtsmart|vtbond|ise|prime|dcnm|jspace|panorama|fmc|cpsms|veloorch|"
                   r"versadir|versaana|silverorch|ctxsdwc|apstra|cvp|nsx|vcenter|stealth|zabbix|nagios|scrutinizer)"),
]
# vendor stripe on the icon, by catalog key
VENDORS = [
    ("cisco", r"^(vios|viosl2|csr|catalyst8000v|c9800|xrv|nxos|titanium|asa|firepower|ise|prime|cucm|cips|coeus|phoebe|"
              r"stealth|vwlc|vwaas|dcnm|ucspe|vnam|cda|acs|isrv|trex|vt)"),
    ("juniper", r"^(vmx|vqfx|vsrx|vjunos|junipervrr|jspace|juniper|apstra)"),
    ("huawei", r"^(huawei|ne40e|ne5000e|ne9000|ce12800|ce6800|cx$)"),
    ("h3c", r"^h3c"), ("hp", r"^hpvsr"), ("aruba", r"^(aruba|clearpass)"), ("fortinet", r"^fortinet"),
    ("paloalto", r"^(paloalto|panorama)"), ("checkpoint", r"^(cpsg|cpsms)"), ("arista", r"^veos"),
    ("nokia", r"^timos"), ("f5", r"^(bigip|bigiq)"), ("vmware", r"^(esxi|vcenter|nsx|velo)"),
    ("microsoft", r"^win"), ("mikrotik", r"^mikrotik"), ("sophos", r"^sophos"), ("sonicwall", r"^sonicwall"),
    ("citrix", r"^(ctxsdw|nsvpx)"), ("versa", r"^versa"), ("a10", r"^a10"),
]
NICS = {"virtio-net-pci", "e1000", "e1000e", "vmxnet3", "rtl8139", "e1000-82545em", "i82559er", "i82557b", "pcnet"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "NetLab catalog builder"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def load_yaml(text):
    try:
        t = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    return t if isinstance(t, dict) and t.get("type") == "qemu" else None


# short names for new nodes (CE12800-1, vMX-VCP-1) where the label minus its vendor reads badly;
# the rest get engine.short_name(label)
SHORT = {
    "6wind": "6WIND", "a10": "vThunder", "alpine": "Alpine", "android": "Android", "apstra": "Apstra", "aruba": "ArubaMC",
    "arubacx": "ArubaCX", "barracuda": "Barracuda", "bigip": "BIG-IP", "c9800cl": "C9800", "catalyst8000v": "C8000v",
    "cda": "CDA", "ce12800": "CE12800", "ce6800": "CE6800", "coeus": "WSA", "cpsg": "CheckPoint",
    "cpsg2": "CheckPoint", "cpsms": "CP-SMS", "ctxsdw": "SDWAN", "ctxsdwc": "SDWAN-Mgr", "cumulus": "Cumulus",
    "cx": "CX", "cyberoam": "Cyberoam", "danos": "DANOS", "dcnm": "DCNM", "dellos10": "OS10",
    "dockerserver": "Docker", "extremexos": "EXOS", "fortinet": "FortiGate", "infoblox": "Infoblox",
    "jspace": "JunosSpace", "juniper": "vEVO", "junipervrr": "vRR", "kerio": "Kerio", "macos_simple_kvm": "macOS",
    "mikrotik": "MikroTik", "ne40e": "NE40E", "ne5000e": "NE5000E", "ne9000": "NE9000", "nxosv9k": "NXOSv9K",
    "paloalto": "PaloAlto", "phoebe": "ESA", "prime": "Prime", "pulse": "Pulse", "rg": "Ruijie",
    "silveredge": "SP-Edge", "silverorch": "SP-Orch", "sonicwall": "SonicWall", "sophosutm": "SophosUTM",
    "sophosxg": "SophosXG", "timos": "VSR", "timos-ng": "VSR", "timoscpm-ng": "VSR-CPM", "timosiom-ng": "VSR-IOM",
    "titanium": "NXOSv", "veloedge": "VeloEdge", "velogw": "VeloGW", "veloorch": "VeloOrch",
    "versaana": "VersaAna", "versadir": "VersaDir", "vjunosevoefi": "vJunosEvo", "vjunosrouter": "vJunosR",
    "vjunosswitch": "vJunosSW", "vmxvcp": "vMX-VCP", "vmxvfp": "vMX-VFP", "vqfxpfe": "vQFX-PFE",
    "vqfxre": "vQFX-RE", "vsrx30": "vSRX", "vsrxng": "vSRX", "vtbond": "vBond", "vtedge": "vEdge",
    "vtmgmt": "vManage", "vtsmart": "vSmart", "win": "Windows", "win10": "Win10", "winserver": "WinServer",
}


def ports(names, prefix, start=0, **slots):
    return {"iface_names": names, "iface_prefix": prefix, "iface_start": start,
            **{f"iface_{k}": v for k, v in slots.items()}}


# EVE-NG names these templates' ports in code (html/includes/__node.php), ignoring the template's
# eth_name/eth_format; NetLab follows it so cable labels match the console. Names are written the way the
# device prints them (EVE-NG shortens some, e.g. E1/1 for NX-OS Ethernet1/1).
EVE_PORTS = {
    "a10": ports(["Mgmt"], "E", 1), "acs": ports([], "G"), "asa": ports([], "eth"),
    "asav": ports(["Mgmt0/0"], "Gi0/"), "aruba": ports(["unused"], "G0/0/"), "bigip": ports(["mgmt"], "1.", 1),
    "cips": ports(["Mgmt0/0"], "Gi0/"), "coeus": ports(["M1"], "P", 1), "cpsg": ports([], "eth"),
    "clearpass": ports([], "eth", 1), "csr1000v": ports([], "GigabitEthernet", 1),
    "csr1000vng": ports([], "GigabitEthernet", 1), "cumulus": ports(["eth0"], "swp", 1),
    "extremexos": ports(["Mgmt"], "port", 1), "firepower": ports(["Mgmt0/0"], "Gi0/"),
    "firepower6": ports(["Mgmt0/0"], "Gi0/"), "fortinet": ports([], "port", 1),
    "hpvsr": ports([], "GigabitEthernet", 0, slot=1, per_slot=1, sep="/"),
    "huaweiusg6kv": ports(["GE0/0/0"], "GE1/0/"), "ise": ports([], "GigabitEthernet"),
    "prime": ports([], "GigabitEthernet"), "nsvpx": ports(["0/1"], "1/", 1), "olive": ports([], "em"),
    "paloalto": ports(["mgmt"], "ethernet1/", 1), "phoebe": ports(["Mgmt"], "Data", 1),
    "nxosv9k": ports(["mgmt0"], "Ethernet1/", 1), "titanium": ports(["mgmt0"], "Ethernet2/", 1),
    "veos": ports(["Management1"], "Ethernet", 1), "vios": ports([], "GigabitEthernet0/"),
    "viosl2": ports([], "GigabitEthernet", 0, slot=0, per_slot=4, sep="/"),
    "vmx": ports(["fxp0", "int"], "ge-0/0/"), "infoblox": ports(["MGMT"], "LAN", 1),
    "vsrx": ports([], "ge-0/0/"), "vsrxng": ports(["fxp0"], "ge-0/0/"), "vwaas": ports([], "v1/"),
    "vwlc": ports(["srvc-p", "mgmt-p"], "g0/0/", 2), "pulse": ports(["internal", "external", "mgmt"], "g0/0/", 3),
    "vyos": ports([], "eth"), "xrv": ports(["MgmtEth0/0/CPU0/0"], "GigabitEthernet0/0/0/"),
    "xrv9k": ports(["MgmtEth0/RP0/CPU0/0", "unused", "unused"], "GigabitEthernet0/0/0/"),
}


VRP_PLACEHOLDERS = {"LoopBack2147483647": "GE0/0/0", "NULL0": "unused"}


def iface_names(t):
    """EVE eth_name + eth_format -> NetLab iface_names, iface_prefix, iface_start (None if not expressible)."""
    out = {}
    names = [str(n) for n in (t.get("eth_name") or []) if n is not None]
    # Huawei VRP templates fill the first NICs with placeholder names: on NE40E the first is GE0/0/0
    # (management) and the second carries no port, so data ports start at the third NIC
    names = [VRP_PLACEHOLDERS.get(n, n) for n in names]
    if names:
        out["iface_names"] = names
    fmt = str(t.get("eth_format") or "")
    slotted = re.fullmatch(r"(.*?)\{(\d+)\}(.*?)\{(\d+)-(\d+)\}", fmt)
    m = re.fullmatch(r"(.*)\{(\d+)(?:-\d+)?\}", fmt)
    if slotted and "{port" not in fmt:
        # EVE-NG: "Gi{1}/{0-1}" counts the slot from 1 and wraps the port after 0..(1-1): Gi1/0, Gi2/0, ...
        prefix, slot, sep, first, per = slotted.groups()
        if re.fullmatch(r"[\w .:-]{0,24}", prefix) and int(per) > 0:
            out.update(iface_prefix=prefix.replace(" ", ""), iface_start=int(first), iface_slot=int(slot),
                       iface_per_slot=int(per), iface_sep=sep)
    elif m and "{port" not in fmt:
        prefix = m.group(1)
        if re.fullmatch(r"[\w/ .:-]{0,24}", prefix):
            out["iface_prefix"], out["iface_start"] = prefix.replace(" ", ""), int(m.group(2))
    return out


def qemu_extra(opts):
    """The template's qemu options NetLab keeps: machine type, cpu model, clock and SMBIOS."""
    try:
        args = shlex.split(str(opts or ""))
    except ValueError:
        args = str(opts or "").split()
    out = []
    for i, a in enumerate(args[:-1]):
        v = args[i + 1]
        if a in ("-machine", "--machine"):
            # EVE-NG ships an old QEMU; current ones only keep the pc and q35 families
            parts = [p for p in v.split(",") if not p.startswith(("accel=", "kernel_irqchip"))]
            if parts:
                kind = parts[0].removeprefix("type=")
                parts[0] = "q35" if "q35" in kind else "pc"
                out += ["-machine", ",".join(parts)]
        elif a in ("-cpu", "-rtc", "-smbios") and [a, v] != out[-2:] and not (a == "-cpu" and "-cpu" in out):
            out += [a, v]
    return out


def category(key, t):
    for cat, rx in NAME_CATEGORY:
        if re.search(rx, key):
            return cat
    icon = str(t.get("icon", "")).lower()
    for cat, rx in ICON_CATEGORY:
        if re.search(rx, icon):
            return cat
    return "other"


def convert(key, t):
    nic = str(t.get("qemu_nic") or "e1000")  # EVE-NG and PNETLab use e1000 when the template names none
    entry = {"label": str(t.get("description") or t.get("name") or key).strip()[:60],
             "category": category(key, t), "cpu": int(t.get("cpu") or 1), "ram": int(t.get("ram") or 1024),
             "ifaces": max(1, min(int(t.get("ethernet") or 1), 24)),
             "nic": nic if nic in NICS else "e1000"}
    entry.update(iface_names(t))
    extra = qemu_extra(t.get("qemu_options"))
    if extra:
        entry["extra"] = extra
    icon = str(t.get("icon", "")).lower()
    entry["icon"] = next((i for i, rx in ICONS if re.search(rx, icon) or re.search(rx, key)), None)
    if str(t.get("console", "telnet")).lower() != "telnet":
        entry["console"] = str(t["console"]).lower()
    return entry


def name_key(name, keys):
    """Catalog key an ishare2 image folder belongs to: the longest key it starts with."""
    low = name.lower().replace(" ", "-")
    hits = [k for k in keys if low == k or low.startswith(k + "-") or low.startswith(k + "_")]
    return max(hits, key=len) if hits else None


def main():
    templates = {}
    for repo, ref, path in TEMPLATE_DIRS:
        listing = json.loads(get(f"{GH}/{repo}/contents/{path}?ref={ref}"))
        files = [f["path"] for f in listing if f["type"] == "file" and f["name"].endswith(".yml")]
        files += [f"{f['path']}/{f['name']}.yml" for f in listing if f["type"] == "dir"]
        for p in files:
            try:
                t = load_yaml(get(f"{RAW}/{repo}/{ref}/{p}"))
            except Exception:
                t = None
            if t:
                templates[Path(p).stem.lower()] = t
        print(f"{repo}: {len(templates)} templates so far", file=sys.stderr)

    release = json.loads(get(INDEX_RELEASE))
    index = json.loads(get(next(a["browser_download_url"] for a in release["assets"] if a["name"] == "labhub.json")))
    props = index["url_properties"]
    base = f"{props['protocol']}://{props['hostnames']['main']}{props['prefixes']['main']}"
    images = [e["name"] for e in index["QEMU"]]
    for e in index["QEMU"]:  # templates shipped with images (Huawei CE/NE, ...), keyed by the image's folder
        for f in e["files"]:
            if f["extension"] in (".yml", ".yaml") and f["size"] < 200_000:
                t = load_yaml(get(base + f["path"]))
                key = re.split(r"[-_ ]", e["name"].lower())[0]
                if t and key not in templates:
                    templates[key] = t

    keys = set(templates) | set(OVERRIDES)
    used = {}
    for n in images:
        k = name_key(n, keys | set(ALIASES))
        k = ALIASES.get(k, k)
        if k:
            used[k] = used.get(k, 0) + 1
    catalog = {}
    for k in sorted(used.keys() | set(OVERRIDES)):
        entry = convert(k, templates[k]) if k in templates else {"label": k, "category": "other", "ram": 1024, "ifaces": 4}
        entry.update(EVE_PORTS.get(k, {}))
        entry.update(OVERRIDES.get(k, {}))
        if k in SHORT:
            entry["short"] = SHORT[k]
        if not entry.get("icon"):
            entry.pop("icon", None)
        vendor = next((v for v, rx in VENDORS if re.search(rx, k)), None)
        if vendor:
            entry["vendor"] = vendor
        catalog[k] = entry
    OUT.write_text(json.dumps({"source": "EVE-NG/PNETLab templates for the images listed by ishare2 "
                                         f"(index {index.get('last_update', '')[:10]})",
                               "aliases": ALIASES, "devices": catalog}, indent=1) + "\n")
    missing = sorted({n for n in images if not ALIASES.get(name_key(n, keys | set(ALIASES)), name_key(n, keys | set(ALIASES)))})
    print(f"{len(catalog)} devices; {len(images) - len(missing)} of {len(images)} ishare2 images match one", file=sys.stderr)
    print("no template: " + ", ".join(missing), file=sys.stderr)


if __name__ == "__main__":
    main()
