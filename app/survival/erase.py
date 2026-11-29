"""Opt-in "Erase and format" for the setup wizard, optionally making the drive boot Linux.

Never runs on its own: the page must send the drive's current name back as confirmation, and only
external/removable drives that are not the system disk qualify.

Plain erase: one exFAT partition. "Erase and make bootable": MBR with
    1. exFAT  <LABEL>     the kit (first, so old Windows/TVs that only show partition 1 still see it)
    2. FAT32  LINUXBOOT   5 GB, holds the unpacked Linux Mint ISO. UEFI firmware boots any FAT32
                          partition with EFI/BOOT/BOOTX64.EFI (Secure Boot OK: Mint's shim is signed).
A marker file (.survival-boot) on LINUXBOOT says we made it – the only place outside the kit folder we
ever write to. macOS: diskutil (no admin needed for external disks). Windows: Storage cmdlets, elevated
via UAC. Linux: needs root, so we only explain how.
"""
from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import drives

DEFAULT_LABEL = "SURVIVAL"
BOOT_LABEL = "LINUXBOOT"
BOOT_SIZE_GB = 5          # Mint 22.3 unpacked ≈ 3.1 GB; room for a few releases of growth
MARKER = ".survival-boot"


def clean_label(label: str | None) -> str:
    """exFAT volume labels: up to 11 characters; keep it to A–Z, 0–9, _ and - for every OS."""
    s = re.sub(r"[^A-Za-z0-9_-]", "", (label or DEFAULT_LABEL).upper())[:11]
    return s if s and s != BOOT_LABEL else DEFAULT_LABEL


def _record(mount: str) -> dict | None:
    want = os.path.normcase(os.path.normpath(mount))
    return next((d for d in drives.list_drives() if os.path.normcase(os.path.normpath(d["mount"])) == want), None)


def contents(mount: str, limit: int = 40) -> dict:
    """What erasing would destroy: top-level names (hidden system folders left out) and a total."""
    root = Path(mount)
    entries = []
    for p in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if p.name.startswith(".") or p.name in {"System Volume Information", "$RECYCLE.BIN"}:
            continue
        entries.append({"name": p.name, "dir": p.is_dir()})
    rec = _record(mount) or {}
    used = (rec.get("total") or 0) - (rec.get("free") or 0)
    return {"mount": mount, "label": rec.get("label", ""), "entries": entries[:limit],
            "more": max(0, len(entries) - limit), "used": max(0, used)}


def eligible(mount: str) -> tuple[bool, str]:
    rec = _record(mount)
    if drives._is_system_disk(Path(mount).resolve(), rec):
        return False, "This is the computer's system disk – it can never be erased here."
    if not rec:
        return False, "Drive not found – plug it in and refresh."
    if not rec.get("removable"):
        return False, "Only removable/external drives can be erased here."
    if sys.platform.startswith("linux"):
        return False, ("On Linux, format it with your disk tool (e.g. GNOME Disks → Format → exFAT) or "
                       "`sudo mkfs.exfat`. For a bootable drive: an MBR table with an exFAT partition first and a "
                       f"5 GB FAT32 partition labelled {BOOT_LABEL} second.")
    return True, ""


def erase(mount: str, confirm: str, label: str | None = None, bootable: bool = False) -> dict:
    """Erase the whole drive behind `mount`. `confirm` must equal the drive's current name
    (case-insensitive) – the page asks the person to type it. Returns the new kit mount (and boot mount)."""
    ok, why = eligible(mount)
    if not ok:
        raise PermissionError(why)
    rec = _record(mount) or {}
    current = (rec.get("label") or Path(mount).name or mount).strip()
    if (confirm or "").strip().lower() != current.lower():
        raise PermissionError(f'Type the drive name "{current}" to confirm.')
    if bootable and (rec.get("total") or 0) < (BOOT_SIZE_GB + 8) * 1e9:
        raise PermissionError("This drive is too small to also hold Linux – use at least a 16 GB drive.")
    label = clean_label(label)
    if sys.platform == "darwin":
        return _erase_mac(mount, label, bootable)
    if sys.platform == "win32":
        return _erase_windows(mount, label, bootable)
    raise PermissionError("Erasing is not supported on this system.")


# ---------------------------------------------------------------------------------------- macOS
def _plist(*args) -> dict:
    return plistlib.loads(subprocess.run(["diskutil", *args], check=True, capture_output=True, timeout=30).stdout)


def _mac_whole_disk(mount: str) -> str:
    whole = _plist("info", "-plist", mount).get("ParentWholeDisk") or ""
    if not re.fullmatch(r"disk\d+", whole):
        raise PermissionError("Could not identify the physical drive.")
    return whole


def _erase_mac(mount: str, label: str, bootable: bool) -> dict:
    whole = _mac_whole_disk(mount)
    disk = _plist("info", "-plist", whole)
    # Belt and braces on top of eligible(): never an internal disk, never one holding the system.
    if disk.get("Internal") or not (disk.get("RemovableMedia") or disk.get("Ejectable") or disk.get("External")
                                    or disk.get("BusProtocol") == "USB"):
        raise PermissionError("Refusing to erase an internal drive.")
    if bootable:   # exFAT kit takes the Rest, FAT32 boot partition 5 GB at the end
        cmd = ["diskutil", "partitionDisk", f"/dev/{whole}", "2", "MBR",
               "ExFAT", label, "R", "FAT32", BOOT_LABEL, f"{BOOT_SIZE_GB}G"]
    else:          # MBR + exFAT: readable by Mac, Windows, Linux and most TVs/phones
        cmd = ["diskutil", "eraseDisk", "ExFAT", label, "MBR", f"/dev/{whole}"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:] or "diskutil failed")
    out = {"ok": True, "mount": _plist("info", "-plist", f"{whole}s1").get("MountPoint") or f"/Volumes/{label}",
           "label": label}
    if bootable:
        boot = _plist("info", "-plist", f"{whole}s2").get("MountPoint")
        if not boot:
            raise RuntimeError("The boot partition was created but did not mount – unplug and replug the drive.")
        _write_marker(Path(boot), {})
        out["boot"] = boot
    return out


def _mac_partitions(mount: str) -> list[dict]:
    whole = _mac_whole_disk(mount)
    data = _plist("list", "-plist", whole)
    parts = []
    for d in data.get("AllDisksAndPartitions", []):
        for p in d.get("Partitions", []):
            parts.append({"label": p.get("VolumeName", ""), "mount": p.get("MountPoint", "")})
    return parts


# ---------------------------------------------------------------------------------------- Windows
def _ps(script: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, timeout=timeout)


def _win_letter(mount: str) -> str:
    letter = os.path.splitdrive(mount)[0].rstrip(":")
    if not re.fullmatch(r"[A-Za-z]", letter or ""):
        raise PermissionError("Could not identify the drive letter.")
    return letter.upper()


def _erase_windows(mount: str, label: str, bootable: bool) -> dict:
    letter = _win_letter(mount)
    # Check the disk without admin rights: USB bus, not the boot/system disk.
    r = _ps(f"$d = Get-Partition -DriveLetter {letter} | Get-Disk; "
            "if ($d.IsBoot -or $d.IsSystem) { 'SYSTEM' } else { \"$($d.BusType)|$($d.Number)\" }")
    out = (r.stdout or "").strip()
    if out == "SYSTEM" or r.returncode or "|" not in out:
        raise PermissionError("Refusing to erase a system disk.")
    bus, number = out.split("|", 1)
    if bus not in {"USB", "SD", "MMC"}:
        raise PermissionError(f"Only USB/SD drives can be erased here (this one is {bus or 'unknown'}).")
    if bootable:
        script = f"""$ErrorActionPreference = 'Stop'
$n = {int(number)}
Clear-Disk -Number $n -RemoveData -RemoveOEM -Confirm:$false
Initialize-Disk -Number $n -PartitionStyle MBR
$size = (Get-Disk -Number $n).Size
$kit = New-Partition -DiskNumber $n -Size ($size - {BOOT_SIZE_GB}GB - 16MB) -AssignDriveLetter
Format-Volume -Partition $kit -FileSystem exFAT -NewFileSystemLabel '{label}' -Confirm:$false | Out-Null
$boot = New-Partition -DiskNumber $n -UseMaximumSize -MbrType FAT32 -AssignDriveLetter
Format-Volume -Partition $boot -FileSystem FAT32 -NewFileSystemLabel '{BOOT_LABEL}' -Confirm:$false | Out-Null
"""
    else:
        script = (f"$ErrorActionPreference = 'Stop'\nFormat-Volume -DriveLetter {letter} -FileSystem exFAT "
                  f"-NewFileSystemLabel '{label}' -Force -Confirm:$false | Out-Null\n")
    # Formatting needs admin: run the script elevated – Windows shows its permission prompt (UAC).
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8") as f:
        f.write(script)
        path = f.name
    try:
        r = _ps(f"$p = Start-Process powershell -Verb RunAs -Wait -PassThru -WindowStyle Hidden "
                f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','\"{path}\"'; exit $p.ExitCode",
                timeout=900)
    finally:
        os.unlink(path)
    if r.returncode:
        raise RuntimeError("Formatting was cancelled or failed. " + (r.stderr or "").strip()[-300:])
    time.sleep(2)   # let Windows mount the new volumes
    found = {p["label"].upper(): p["mount"] for p in _win_partitions_of_disk(int(number))}
    res = {"ok": True, "mount": found.get(label, f"{letter}:\\"), "label": label}
    if bootable:
        boot = found.get(BOOT_LABEL)
        if not boot:
            raise RuntimeError("The boot partition was created but has no drive letter – unplug and replug the drive.")
        _write_marker(Path(boot), {})
        res["boot"] = boot
    return res


def _win_partitions_of_disk(number: int) -> list[dict]:
    r = _ps(f"Get-Partition -DiskNumber {number} | Get-Volume | "
            "Select-Object FileSystemLabel, DriveLetter | ConvertTo-Json -Compress")
    try:
        data = json.loads(r.stdout or "[]")
    except ValueError:
        return []
    data = data if isinstance(data, list) else [data]
    return [{"label": d.get("FileSystemLabel") or "", "mount": f"{d['DriveLetter']}:\\" if d.get("DriveLetter") else ""}
            for d in data]


def _win_partitions(mount: str) -> list[dict]:
    r = _ps(f"(Get-Partition -DriveLetter {_win_letter(mount)} | Get-Disk).Number")
    return _win_partitions_of_disk(int((r.stdout or "").strip())) if r.returncode == 0 and (r.stdout or "").strip() else []


# ---------------------------------------------------------------------------------------- Linux
def _linux_partitions(mount: str) -> list[dict]:
    r = subprocess.run(["lsblk", "-J", "-o", "NAME,LABEL,MOUNTPOINT,PKNAME"], capture_output=True, text=True, timeout=30)
    nodes = []

    def walk(n):
        nodes.append(n)
        for c in n.get("children", []) or []:
            walk(c)
    for n in json.loads(r.stdout or "{}").get("blockdevices", []):
        walk(n)
    me = next((n for n in nodes if n.get("mountpoint") == mount), None)
    if not me or not me.get("pkname"):
        return []
    return [{"label": n.get("label") or "", "mount": n.get("mountpoint") or ""} for n in nodes
            if n.get("pkname") == me["pkname"]]


# ---------------------------------------------------------------------------------------- boot partition
def boot_partition(mount: str) -> dict:
    """Is the drive behind `mount` bootable? {"kind": "linuxboot"|"ventoy"|None, "mount": path|None}.
    Only a LINUXBOOT partition carrying our marker counts as ours (we never write to anything else)."""
    try:
        parts = (_mac_partitions(mount) if sys.platform == "darwin" else
                 _win_partitions(mount) if sys.platform == "win32" else _linux_partitions(mount))
    except Exception:   # noqa: BLE001 – detection is best effort
        return {"kind": None, "mount": None}
    for p in parts:
        if p["label"].upper() == "VTOYEFI":
            return {"kind": "ventoy", "mount": None}
    for p in parts:
        if p["label"].upper() == BOOT_LABEL and p["mount"] and (Path(p["mount"]) / MARKER).is_file():
            return {"kind": "linuxboot", "mount": p["mount"]}
    return {"kind": None, "mount": None}


def _write_marker(boot: Path, data: dict) -> None:
    (boot / MARKER).write_text(json.dumps({"created_by": "Survival Drive", **data}), encoding="utf-8")


def _read_marker(boot: Path) -> dict:
    try:
        return json.loads((boot / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _extract_cmd(iso: Path, dest: Path) -> list[str]:
    """libarchive's bsdtar reads ISO 9660 (macOS `tar`, Windows 10+ `tar.exe`); on Linux bsdtar or 7z."""
    if sys.platform in ("darwin", "win32"):
        return ["tar", "-xf", str(iso), "-C", str(dest)]
    if shutil.which("bsdtar"):
        return ["bsdtar", "-xf", str(iso), "-C", str(dest)]
    if shutil.which("7z"):
        return ["7z", "x", "-y", f"-o{dest}", str(iso)]
    raise RuntimeError("Unpacking the Linux ISO needs bsdtar (libarchive-tools) or 7z (p7zip).")


def make_bootable(iso: Path, boot: Path, version: str, log=print) -> None:
    """Unpack the Linux ISO onto our LINUXBOOT partition (replacing an older one). Skips if already done."""
    if not (boot / MARKER).is_file():
        raise PermissionError(f"{boot} was not created by Survival Drive – not touching it.")
    if _read_marker(boot).get("iso") == version and (boot / "EFI" / "BOOT").is_dir():
        log(f"Linux boot partition already has {version}")
        return
    log(f"Clearing {boot}")
    for p in boot.iterdir():
        if p.name in (MARKER, "System Volume Information"):
            continue
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    _write_marker(boot, {"iso": None})   # mark as incomplete until the copy finishes
    # Unpack to a local temp folder first: the ISO has symlinks (e.g. ubuntu -> .) that FAT32 can't hold,
    # so copy only real files and folders from there.
    with tempfile.TemporaryDirectory(prefix="survival-iso-", ignore_cleanup_errors=True) as tmp:
        log("Unpacking the Linux ISO (about a minute)…")
        r = subprocess.run(_extract_cmd(iso, Path(tmp)), capture_output=True, text=True, timeout=3600)
        if r.returncode and not (Path(tmp) / "EFI").is_dir():
            raise RuntimeError(f"Could not unpack {iso.name}: {(r.stderr or r.stdout).strip()[-300:]}")
        total = sum(f.stat().st_size for f in Path(tmp).rglob("*") if f.is_file() and not f.is_symlink())
        done, shown = 0, -1
        log(f"Copying Linux to the drive… 0 of {total / 1e9:.1f} GB")
        for root, dirs, files in os.walk(tmp, followlinks=False):
            rel = Path(root).relative_to(tmp)
            dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
            (boot / rel).mkdir(parents=True, exist_ok=True)
            for name in files:
                src = Path(root) / name
                if src.is_symlink():
                    continue
                shutil.copyfile(src, boot / rel / name)
                done += src.stat().st_size
                if int(done / 100e6) != shown:          # every ~100 MB – USB sticks write slowly
                    shown = int(done / 100e6)
                    log(f"Copying Linux to the drive… {done / 1e9:.1f} of {total / 1e9:.1f} GB")
        # ISO files/folders unpack read-only; make them deletable so the temp folder can be cleaned up.
        for root, dirs, files in os.walk(tmp, followlinks=False):
            for name in dirs + files:
                p = Path(root) / name
                if not p.is_symlink():
                    os.chmod(p, 0o755 if p.is_dir() else 0o644)
    if not (boot / "EFI" / "BOOT").is_dir():
        raise RuntimeError("The Linux ISO has no EFI/BOOT folder – it would not boot.")
    _write_marker(boot, {"iso": version})
    log("The drive can now boot Linux (choose it in the PC's boot menu)")
