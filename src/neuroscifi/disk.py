"""Read-only filesystem evidence shared by setup and the environment doctor."""
import json
import os
from pathlib import Path
import shutil
import subprocess

MEMORY_FILESYSTEMS = {"tmpfs", "ramfs"}


def _check(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def _mount(path):
    """The /proc/self/mountinfo entry with the longest mount point containing `path`, or None."""
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    target = str(path.resolve())
    best = None
    for line in lines:
        left, _, right = line.partition(" - ")
        fields, tail = left.split(), right.split()
        if len(fields) < 5 or len(tail) < 2:
            continue
        point = fields[4].replace("\\040", " ").replace("\\011", "\t").replace("\\134", "\\")
        inside = target == point or target.startswith(point.rstrip("/") + "/")
        if inside and (best is None or len(point) >= len(best["mount_point"])):
            best = {"mount_point": point, "device": fields[2], "fstype": tail[0], "source": tail[1]}
    return best


def _crypt_uuid(device, seen=None):
    """The dm uuid prefix 'CRYPT-...' of the device or of a device below it (LVM on LUKS), or None."""
    seen = seen or set()
    if device in seen:
        return None
    seen.add(device)
    base = Path("/sys/dev/block") / device
    try:
        uuid = (base / "dm" / "uuid").read_text().strip()
    except OSError:
        uuid = ""
    if uuid.startswith("CRYPT-"):
        return uuid
    try:
        slaves = list((base / "slaves").iterdir())
    except OSError:
        return None
    for slave in slaves:
        try:
            below = (slave / "dev").read_text().strip()
        except OSError:
            continue
        found = _crypt_uuid(below, seen)
        if found:
            return found
    return None


def _block_device(mount):
    """major:minor of the block device behind a mount; btrfs and others report an anonymous 0:N device in
    mountinfo, so the source node is stat'ed instead. None when there is no block device."""
    device = mount["device"]
    if device.startswith("0:") and mount["source"].startswith("/dev/"):
        try:
            rdev = os.stat(mount["source"]).st_rdev
            device = f"{os.major(rdev)}:{os.minor(rdev)}"
        except OSError:
            pass
    return None if device.startswith("0:") else device


def _lsblk_chain(device):
    """'root (crypt, btrfs) <- nvme0n1p2 (part, crypto_LUKS) <- nvme0n1 (disk)' from `lsblk -s`, or None. Display
    only: the verdict comes from the kernel's dm uuid, never from parsing a tool's output."""
    lsblk = shutil.which("lsblk")
    if not lsblk:
        return None
    try:
        done = subprocess.run([lsblk, "-s", "-J", "-o", "NAME,TYPE,FSTYPE", f"/dev/block/{device}"],
                              capture_output=True, text=True, timeout=5, check=False)
        nodes = json.loads(done.stdout)["blockdevices"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    chain = []
    while nodes:
        node = nodes[0]
        kind = ", ".join(x for x in (node.get("type"), node.get("fstype")) if x)
        chain.append(f"{node.get('name')} ({kind})")
        nodes = node.get("children") or []
    return " <- ".join(chain) or None


def encryption(path, name="encryption", *, mount_info=_mount):
    """Whether `path` is stored on dm-crypt, from /proc/self/mountinfo and /sys/dev/block (kernel evidence)."""
    mount = mount_info(path)
    if mount is None:
        return None, _check(name, "warn", "unknown: no mount information (/proc/self/mountinfo is unavailable)")
    if mount["fstype"] in MEMORY_FILESYSTEMS:
        return mount, _check(name, "warn", f"memory-backed ({mount['fstype']} at {mount['mount_point']}): nothing "
                                           "is written to a disk, and everything here is lost at reboot")
    device = _block_device(mount)
    uuid = _crypt_uuid(device) if device else None
    if uuid:
        kind = uuid.split("-")[1] if uuid.count("-") >= 1 else "CRYPT"
        chain = _lsblk_chain(device)
        return mount, _check(name, "ok", f"backing device {device} is dm-crypt ({kind}) per "
                                         f"/sys/dev/block/{device}/dm/uuid or a device below it"
                                         + (f"; lsblk: {chain}" if chain else ""))
    return mount, _check(name, "warn", f"unknown: no dm-crypt evidence for device {device or mount['device']} "
                                       f"({mount['fstype']} from {mount['source']}); encryption at rest is not "
                                       "confirmed")
