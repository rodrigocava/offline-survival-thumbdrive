"""Read-only discovery and suitability checks for mounted destination drives."""

import ctypes
from collections import deque
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

_FIELDS = ("mount", "label", "fs", "total", "free", "removable", "fat32")


def _fat32(fs):
    return str(fs).lower().replace(" ", "") in {"vfat", "fat", "fat32", "msdos", "ms-dos", "ms-dosfat32", "ms-dos(fat32)"}


def _drive(mount, label="", fs="", total=0, free=None, removable=False):
    return {"mount": mount, "label": label or "", "fs": fs or "",
            "total": int(total or 0), "free": free,
            "removable": bool(removable), "fat32": _fat32(fs)}


def _truth(value):
    return value is True or str(value).lower() in {"1", "true", "yes"}


def _lsblk_records(json_text):
    def has_system(node):
        return (node.get("mountpoint") in {"/", "/boot", "/boot/efi"}
                or any(has_system(child) for child in node.get("children", [])))

    def walk(node, removable, system):
        removable = removable or _truth(node.get("rm")) or _truth(node.get("hotplug"))
        mount = node.get("mountpoint")
        if mount and mount.startswith("/"):
            record = _drive(mount, node.get("label"), node.get("fstype"),
                            node.get("size"), removable=removable)
            record["_system"] = system
            yield record
        for child in node.get("children", []):
            yield from walk(child, removable, system)

    records = []
    for node in json.loads(json_text).get("blockdevices", []):
        records.extend(walk(node, False, has_system(node)))
    return records


def _public(records):
    return [{key: record[key] for key in _FIELDS} for record in records]


def parse_lsblk(json_text):
    """Parse lsblk JSON without I/O; free space is None until disk_usage runs.

    RM/HOTPLUG are inherited by partitions; null mountpoints and swap are ignored.
    """
    return _public(_lsblk_records(json_text))


def _plist_nodes(value):
    if isinstance(value, dict):
        yield value
        for key in ("AllDisksAndPartitions", "Partitions", "APFSVolumes", "Volumes"):
            for child in value.get(key, []):
                yield from _plist_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _plist_nodes(child)


def _diskutil_records(data):
    records = []
    for node in _plist_nodes(data):
        mount = node.get("MountPoint")
        if not mount or not mount.startswith("/Volumes/"):
            continue
        fs = (node.get("FilesystemType") or node.get("TypeBundle")
              or node.get("FilesystemName") or node.get("Content") or "")
        record = _drive(mount, node.get("VolumeName"), fs,
                        node.get("VolumeTotalSpace") or node.get("TotalSize") or node.get("Size"),
                        free=node.get("VolumeFreeSpace"),
                        removable=not _truth(node.get("Internal", False)))
        record["_readonly"] = _truth(node.get("ReadOnlyVolume")) or _truth(node.get("ReadOnlyMedia"))
        records.append(record)
    return records


def parse_diskutil(plist_bytes):
    """Parse a diskutil list/info plist; only mounted /Volumes entries survive.

    A list plist can lack filesystem details: the OS wrapper enriches each entry
    with diskutil info. No filesystem is guessed from 'Microsoft Basic Data'.
    """
    return _public(_diskutil_records(plistlib.loads(plist_bytes)))


def _run(*args):
    return subprocess.run(args, check=True, capture_output=True, timeout=30).stdout


def _mac_records():
    data = plistlib.loads(_run("diskutil", "list", "-plist", "external", "physical"))
    records, seen, pending = {}, set(), deque()

    def collect(value, is_info=False):
        for item in _diskutil_records(value):
            # Info is more specific than list metadata; do not overwrite it
            # when subsequently walking an APFS container's list.
            old = records.get(item["mount"])
            if old is None or is_info:
                records[item["mount"]] = item
        for identifier in value.get("AllDisks", []):
            pending.append(("info", str(identifier)))
        for node in _plist_nodes(value):
            if node.get("DeviceIdentifier"):
                pending.append(("info", node["DeviceIdentifier"]))
            if node.get("APFSContainerReference"):
                pending.append(("list", node["APFSContainerReference"]))

    collect(data)
    while pending:
        operation, identifier = pending.popleft()
        if (operation, identifier) in seen:
            continue
        seen.add((operation, identifier))
        try:
            info = plistlib.loads(_run("diskutil", operation, "-plist", identifier))
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError,
                plistlib.InvalidFileException):
            continue  # A USB device may disappear between list and info.
        collect(info, is_info=operation == "info")
    return list(records.values())


def _windows_records():
    # Explicit signatures matter on 64-bit Windows: handles and pointers must
    # never be truncated by ctypes' default c_int calling conventions.
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetLogicalDrives.argtypes = []
    kernel.GetLogicalDrives.restype = wintypes.DWORD
    kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel.GetDriveTypeW.restype = wintypes.UINT
    kernel.GetVolumeInformationW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD,
    ]
    kernel.GetVolumeInformationW.restype = wintypes.BOOL
    kernel.GetDiskFreeSpaceExW.argtypes = [wintypes.LPCWSTR] + [ctypes.POINTER(ctypes.c_ulonglong)] * 3
    kernel.GetDiskFreeSpaceExW.restype = wintypes.BOOL
    mask = kernel.GetLogicalDrives()
    if not mask:
        raise ctypes.WinError(ctypes.get_last_error())
    records = []
    for bit in range(26):
        if not mask & (1 << bit):
            continue
        mount = chr(ord("A") + bit) + ":\\"
        kind = kernel.GetDriveTypeW(mount)
        if kind not in (2, 3):  # Removable and fixed disks, not network/CD/RAM.
            continue
        label, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
        serial, max_component, flags = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        if not kernel.GetVolumeInformationW(mount, label, len(label), ctypes.byref(serial),
                                            ctypes.byref(max_component), ctypes.byref(flags), fs, len(fs)):
            continue  # Empty card readers and disconnected volumes.
        available, total, free = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if not kernel.GetDiskFreeSpaceExW(mount, ctypes.byref(available), ctypes.byref(total), ctypes.byref(free)):
            continue
        record = _drive(mount, label.value, fs.value, total.value, available.value, kind == 2)
        record["_readonly"] = bool(flags.value & 0x00080000)  # FILE_READ_ONLY_VOLUME
        record["_system"] = mount[:2].lower() == os.environ.get("SystemDrive", "C:").lower()
        records.append(record)
    return records


def _scan_drives():
    if sys.platform == "darwin":
        records = _mac_records()
    elif sys.platform.startswith("linux"):
        records = _lsblk_records(_run("lsblk", "-J", "-b", "-o",
                                     "NAME,MOUNTPOINT,FSTYPE,RM,HOTPLUG,LABEL,SIZE").decode("utf-8"))
    elif sys.platform == "win32":
        return _windows_records()
    else:
        return []
    available = []
    for record in records:
        try:
            usage = shutil.disk_usage(record["mount"])
        except OSError:
            continue
        record.update(total=usage.total, free=usage.free)
        available.append(record)
    return available


def list_drives():
    """Return mounted volumes with byte capacities; never write to a volume.

    External USB hard disks may report removable=False on Windows (DRIVE_FIXED).
    They are retained, along with fixed disks, so check() can explain suitability.
    OS discovery failures propagate; unsupported platforms return an empty list.
    """
    return _public(_scan_drives())


def _is_system_disk(path, record):
    if record and record.get("_system"):
        return True
    if sys.platform == "win32":
        return path.drive.lower() == os.environ.get("SystemDrive", "C:").lower()
    roots = [Path(path.anchor)]
    if sys.platform == "darwin":
        roots.append(Path("/System/Volumes/Data"))
    try:
        device = path.stat().st_dev
        return any(root.exists() and root.stat().st_dev == device for root in roots)
    except OSError:
        return False


def check(mount, need_bytes):
    """Return suitability issues for a mount or a folder beneath it; no writes.

    FAT32 always produces a per-file warning: total requested bytes cannot tell
    us whether any individual selected download exceeds 4 GiB minus one byte.
    """
    if need_bytes < 0:
        raise ValueError("need_bytes must be nonnegative")
    path = Path(mount).resolve()
    if not path.is_dir():
        return ["Destination is not an accessible directory or mounted drive."]
    records = _scan_drives()
    matches = []
    for record in records:
        root = Path(record["mount"]).resolve()
        if path == root or root in path.parents:
            matches.append((len(root.parts), record))
    record = max(matches, key=lambda match: match[0])[1] if matches else None
    issues = []
    try:
        free = shutil.disk_usage(path).free
    except OSError:
        return ["Cannot read free space for this drive."]
    if record and record["free"] is not None:
        free = min(free, record["free"])  # Respect Windows caller quotas as well.
    if free < need_bytes:
        issues.append(f"Not enough space: need {need_bytes / 1e9:.1f} GB, only {free / 1e9:.1f} GB free.")
    if record and record["fat32"]:
        issues.append("FAT32 cannot store individual files of 4 GB or larger (limit: 4 GiB minus 1 byte).")
    readonly = bool(record and record.get("_readonly"))
    if hasattr(os, "statvfs"):
        try:
            readonly |= bool(os.statvfs(path).f_flag & getattr(os, "ST_RDONLY", 1))
        except OSError:
            pass
    if readonly or not os.access(path, os.W_OK):
        issues.append("Drive is read-only or you do not have write permission.")
    if _is_system_disk(path, record):
        issues.append("Destination is on the system disk; choose an external drive.")
    return issues
