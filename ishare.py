"""VM images from ishare2 (github.com/pnetlabrepo/ishare2, continued as ishare2-org/ishare2-cli).

ishare2 indexes the images hosted on labhub.eu.org in labhub.json, a release asset of
github.com/ishare2-org/mirrors. NetLab lists that index's QEMU images per catalog device and downloads
one in the background into data/images/qemu/<name>/: disks (.qcow2, .iso) are kept, archives
(.tgz, .tar, .zip) are unpacked to their disks, and everything else (templates, scripts, notes) is skipped.
"""
import hashlib
import json
import os
import re
import shutil
import tarfile
import threading
import time
import urllib.request
import uuid
import zipfile

import engine

RELEASE_URL = os.environ.get("NETLAB_ISHARE2_RELEASE", "https://api.github.com/repos/ishare2-org/mirrors/releases/latest")
INDEX_FILE = engine.DATA / "ishare2-index.json"
INDEX_TTL = 24 * 3600
MIRRORS = ("main", "drive")  # labhub.eu.org, then drive.labhub.eu.org if the first fails
HEADERS = {"User-Agent": "NetLab"}
CHUNK = 2 ** 20
ARCHIVES = (".tgz", ".tar.gz", ".tar", ".zip")

# ishare2 name prefix -> (catalog key, tag kept in the version so e.g. vsrxng and vsrx30 stay apart)
PREFIXES = {
    "mikrotik": ("mikrotik", ""), "vyos": ("vyos", ""), "vios": ("vios", ""), "iosv": ("vios", ""),
    "viosl2": ("viosl2", ""), "iosvl2": ("viosl2", ""), "c8000v": ("c8000v", ""), "cat8000v": ("c8000v", ""),
    "catalyst8000v": ("c8000v", ""), "openwrt": ("openwrt", ""), "cumulus": ("cumulus", ""),
    "opnsense": ("opnsense", ""), "pfsense": ("pfsense", ""), "fortinet-fgt": ("fortigate", ""),
    "asav": ("asav", ""), "vsrx": ("vsrx", ""), "vsrxng": ("vsrx", "ng"), "vsrx30": ("vsrx", "30"),
    "paloalto": ("paloalto", ""), "linux": ("linux", ""), "win": ("windows", ""), "win10": ("windows", "10"),
    "winserver": ("windows", "server"),
}
# group for images outside the catalog, by name
CATEGORY_HINTS = [
    ("switch", r"veos|nxos|cat9k|cat9000|arubacx|dellos|extreme|vqfx|vjunosswitch|ce12800|ce6800|picos|ruijieswitch|h3cvswitch"),
    ("router", r"csr1000v|xrv|isrv|vmx|junipervrr|vjunos|huaweiar|ne40|ne5000|ne9000|timos|h3cvsr|danos|tnsr|6wind|128t|velo|vtedge|hpvsr|ruijieroute"),
    ("firewall", r"^asa|firepower|ftd|cpsg|sophos|sonicwall|barracuda|hillstone|usg6|kerio|untangle|watchguard|h3cvfw|fortinet|stealth|clavister|cyberoam|ruijiefirewall"),
    ("host", r"kali|alpine|freebsd|ubuntu|centos|debian|macos|osx|android"),
]

_lock = threading.Lock()
_job = {"state": "idle"}  # idle | running | done | failed | cancelled
_cancel = threading.Event()


class Cancelled(Exception):
    pass


def _get(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
        return r.read()


def index(refresh=False):
    """labhub.json, cached for a day; the cached copy is used while GitHub cannot be reached."""
    cached = json.loads(INDEX_FILE.read_text()) if INDEX_FILE.exists() else None
    if cached and not refresh and time.time() - INDEX_FILE.stat().st_mtime < INDEX_TTL:
        return cached
    try:
        release = json.loads(_get(RELEASE_URL))
        url = next(a["browser_download_url"] for a in release.get("assets", []) if a["name"] == "labhub.json")
        data = json.loads(_get(url, timeout=120))
        if not isinstance(data.get("QEMU"), list) or "url_properties" not in data:
            raise ValueError("unexpected index format")
    except Exception as e:
        if cached:
            return cached
        raise engine.LabError(f"cannot load the ishare2 image list: {e}")
    tmp = INDEX_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(INDEX_FILE)
    return data


def _slug(s):
    return re.sub(r"[^a-z0-9._-]+", "-", s.lower()).strip("-._")


def _kept(filename):
    low = filename.lower()
    return low.endswith((".qcow2", ".iso") + ARCHIVES)


def target(entry):
    """(NetLab image name, catalog key or None, netlab.json) for an index entry."""
    name = entry["name"]
    low = name.lower()
    hits = [p for p in PREFIXES if low == p or (low.startswith(p) and low[len(p)] in "-_ ")]
    if hits:
        p = max(hits, key=len)
        key, tag = PREFIXES[p]
        version = _slug("-".join(filter(None, [tag, name[len(p):].lstrip("-_ ")])))
        return (f"{key}-{version}" if version else key)[:64].rstrip("-._"), key, {}
    category = next((c for c, rx in CATEGORY_HINTS if re.search(rx, low)), "other")
    slug = _slug(name)[:64].rstrip("-._") or f"ishare2-{entry['id']}"
    if not slug[0].isalnum():
        slug = "x" + slug[:63]
    return slug, None, {"label": name[:60], "category": category}


def search(key=None, q=""):
    data = index()
    installed = {d.name for d in engine.IMAGES.iterdir()}
    q = q.strip().lower()
    out = []
    for e in data["QEMU"]:
        name, k, _ = target(e)
        if key and k != key:
            continue
        if q and q not in e["name"].lower():
            continue
        files = [f for f in e["files"] if _kept(f["filename"])]
        out.append({"id": e["id"], "name": e["name"], "target": name, "key": k,
                    "size": sum(f["size"] for f in files), "files": [f["filename"] for f in files],
                    "installable": bool(files), "installed": name in installed})
    out.sort(key=lambda x: x["name"].lower())
    return {"images": out[:300], "total": len(out), "updated": data.get("last_update", ""), "job": status()}


def status():
    with _lock:
        return dict(_job)


def _set(**kw):
    with _lock:
        _job.update(kw)


def start(image_id):
    data = index()
    entry = next((e for e in data["QEMU"] if e["id"] == image_id), None)
    if not entry:
        raise engine.LabError("no such ishare2 image")
    files = [f for f in entry["files"] if _kept(f["filename"])]
    if not files:
        raise engine.LabError(f"{entry['name']} has no disk image NetLab can use")
    name, _, meta = target(entry)
    if (engine.IMAGES / name).exists():
        raise engine.LabError(f"image {name} already exists; delete it first")
    total = sum(f["size"] for f in files)
    if total > engine.disk_free() - engine.DISK_RESERVE:
        raise engine.LabError(f"not enough disk space: the download is {total // 2**20} MB, the server has "
                              f"{engine.disk_free() // 2**20} MB free and keeps {engine.DISK_RESERVE // 2**20} MB in reserve")
    with _lock:
        if _job.get("state") == "running":
            raise engine.LabError(f"{_job['source']} is already downloading. Wait for it to finish.")
        _cancel.clear()
        _job.clear()
        _job.update(state="running", source=entry["name"], name=name, step="downloading", done=0, total=total,
                    started=time.time())
    threading.Thread(target=_run, args=(entry, files, name, meta, data["url_properties"]), daemon=True).start()
    return status()


def cancel():
    if status().get("state") == "running":
        _cancel.set()
    return status()


def _run(entry, files, name, meta, props):
    stage = engine.UPLOADS / ("ishare2-" + uuid.uuid4().hex[:8])
    try:
        stage.mkdir(parents=True)
        for f in files:
            _download(f, stage / f"{os.urandom(6).hex()}.part", props, stage / _local_name(f["filename"]))
        _set(step="unpacking")
        _unpack(stage)
        _set(step="checking")
        engine_meta = _finish(stage, name, meta)
        _set(state="done", step="", label=engine_meta["label"])
    except Cancelled:
        _set(state="cancelled", step="")
    except Exception as e:
        _set(state="failed", step="", error=str(e))
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _local_name(filename):
    low = filename.lower()
    arc = next((a for a in ARCHIVES if low.endswith(a)), None)
    if arc:
        return os.urandom(6).hex() + arc
    return _disk_name(filename) or _slug(filename.rsplit(".", 1)[0]) + ".qcow2"


def _download(f, dest, props, final):
    """Fetch one file into dest, trying each mirror; check size and md5, then rename it to final."""
    errors = []
    for mirror in MIRRORS:
        host, prefix = props["hostnames"].get(mirror), props["prefixes"].get(mirror, "")
        if not host:
            continue
        url = f"{props.get('protocol', 'https')}://{host}{prefix}{f['path']}"
        base = status()["done"]
        try:
            md5, written = hashlib.md5(), 0
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r, \
                    open(dest, "wb") as out:
                while chunk := r.read(CHUNK):
                    if _cancel.is_set():
                        raise Cancelled
                    out.write(chunk)
                    md5.update(chunk)
                    written += len(chunk)
                    _set(done=base + written)
                    if engine.disk_free() < engine.DISK_RESERVE:
                        raise engine.LabError("the server disk filled up during the download")
            if written != f["size"]:
                raise ValueError(f"got {written} bytes, expected {f['size']}")
            want = (f.get("checksum") or {}).get("md5")
            if want and md5.hexdigest() != want.lower():
                raise ValueError("md5 checksum does not match")
            if final.exists():
                raise engine.LabError(f"the image has two files named {final.name}")
            dest.rename(final)
            return
        except (Cancelled, engine.LabError):
            raise
        except Exception as e:
            errors.append(f"{host}: {e}")
            _set(done=base)
    raise engine.LabError(f"downloading {f['filename']} failed ({'; '.join(errors)})")


def _disk_name(member):
    """Name to store an archive member under, or None to skip it."""
    base = member.replace("\\", "/").rsplit("/", 1)[-1]
    low = base.lower()
    if low.endswith(".qcow2") and re.fullmatch(r"[A-Za-z0-9][\w.-]*", base):
        return base
    if low.endswith(".iso"):
        return "cdrom.iso"
    return None


def _copy(src, dest, size):
    if size > engine.disk_free() - engine.DISK_RESERVE:
        raise engine.LabError(f"not enough disk space to unpack {dest.name} ({size // 2**20} MB)")
    with open(dest, "wb") as out:
        while chunk := src.read(CHUNK):
            if _cancel.is_set():
                raise Cancelled
            out.write(chunk)


def _unpack(stage):
    for arc in [p for p in stage.iterdir() if p.name.lower().endswith(ARCHIVES)]:
        if arc.name.lower().endswith(".zip"):
            with zipfile.ZipFile(arc) as z:
                for m in z.infolist():
                    n = None if m.is_dir() else _disk_name(m.filename)
                    if n and not (stage / n).exists():
                        with z.open(m) as src:
                            _copy(src, stage / n, m.file_size)
        else:
            with tarfile.open(arc, "r:*") as t:
                for m in t:  # regular files only: links and devices are never written
                    n = _disk_name(m.name) if m.isfile() else None
                    if n and not (stage / n).exists():
                        _copy(t.extractfile(m), stage / n, m.size)
        arc.unlink()


def _finish(stage, name, meta):
    disks = sorted(stage.glob("*.qcow2"))
    iso = stage / "cdrom.iso"
    if iso.exists() and not engine._is_iso(iso):
        raise engine.LabError("the .iso file is not an ISO 9660 image")
    for d in disks:
        fmt = engine._disk_info(d)  # also rejects backing and external data files
        if fmt != "qcow2":  # EVE-NG images are often raw disks named .qcow2
            _set(step="converting")
            tmp = d.with_suffix(".convert")
            r = engine.sh(["qemu-img", "convert", "-f", fmt, "-O", "qcow2", str(d), str(tmp)], check=False)
            if r.returncode:
                raise engine.LabError(f"converting {d.name} to qcow2 failed: " + (r.stderr or "").strip()[-300:])
            tmp.replace(d)
    if not disks:
        if not iso.exists():
            raise engine.LabError("the download has no .qcow2 or .iso disk")
        engine.sh(["qemu-img", "create", "-f", "qcow2", str(stage / "disk.qcow2"), "8G"])
    for p in stage.iterdir():
        if p.name != "cdrom.iso" and not p.name.endswith(".qcow2"):
            p.unlink()
    if meta:
        (stage / "netlab.json").write_text(json.dumps(meta, indent=1))
    with engine._file_lock:
        if (engine.IMAGES / name).exists():
            raise engine.LabError(f"image {name} already exists")
        stage.rename(engine.IMAGES / name)
    return engine.image_meta(name)
