"""Opt-in "Erase and format as exFAT" for the setup wizard.

Never runs on its own: the page must send the drive's current name back as confirmation, and only
external/removable drives that are not the system disk qualify. macOS: `diskutil eraseDisk` (no admin
needed for external disks). Windows: `Format-Volume`, which needs admin, so Windows shows its UAC
prompt. Linux: needs root, so we only explain how.
"""
from __future__ import annotations

import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path

from . import drives

DEFAULT_LABEL = "SURVIVAL"


def clean_label(label: str | None) -> str:
    """exFAT volume labels: up to 11 characters; keep it to A–Z, 0–9, _ and - for every OS."""
    s = re.sub(r"[^A-Za-z0-9_-]", "", (label or DEFAULT_LABEL).upper())[:11]
    return s or DEFAULT_LABEL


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
        return False, "On Linux, format it with your disk tool (e.g. GNOME Disks → Format → exFAT) or `sudo mkfs.exfat`."
    return True, ""


def erase(mount: str, confirm: str, label: str | None = None) -> dict:
    """Erase the whole drive behind `mount` and create one exFAT volume. `confirm` must equal the drive's
    current name (case-insensitive) – the page asks the person to type it. Returns the new mount."""
    ok, why = eligible(mount)
    if not ok:
        raise PermissionError(why)
    rec = _record(mount) or {}
    current = (rec.get("label") or Path(mount).name or mount).strip()
    if (confirm or "").strip().lower() != current.lower():
        raise PermissionError(f'Type the drive name "{current}" to confirm.')
    label = clean_label(label)
    if sys.platform == "darwin":
        return _erase_mac(mount, label)
    if sys.platform == "win32":
        return _erase_windows(mount, label)
    raise PermissionError("Erasing is not supported on this system.")


def _erase_mac(mount: str, label: str) -> dict:
    info = plistlib.loads(subprocess.run(["diskutil", "info", "-plist", mount], check=True,
                                         capture_output=True, timeout=30).stdout)
    whole = info.get("ParentWholeDisk") or ""
    if not re.fullmatch(r"disk\d+", whole):
        raise PermissionError("Could not identify the physical drive.")
    disk = plistlib.loads(subprocess.run(["diskutil", "info", "-plist", whole], check=True,
                                         capture_output=True, timeout=30).stdout)
    # Belt and braces on top of eligible(): never an internal disk, never one holding the system.
    if disk.get("Internal") or not (disk.get("RemovableMedia") or disk.get("Ejectable") or disk.get("External")
                                    or disk.get("BusProtocol") == "USB"):
        raise PermissionError("Refusing to erase an internal drive.")
    # MBR + exFAT: readable by Mac, Windows, Linux and most TVs/phones.
    r = subprocess.run(["diskutil", "eraseDisk", "ExFAT", label, "MBR", f"/dev/{whole}"],
                       capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:] or "diskutil failed")
    return {"ok": True, "mount": f"/Volumes/{label}", "label": label}


def _erase_windows(mount: str, label: str) -> dict:
    letter = os.path.splitdrive(mount)[0].rstrip(":")
    if not re.fullmatch(r"[A-Za-z]", letter or ""):
        raise PermissionError("Could not identify the drive letter.")
    # Check the disk without admin rights: USB bus, not the boot/system disk.
    probe = (f"$d = Get-Partition -DriveLetter {letter} | Get-Disk; "
             "if ($d.IsBoot -or $d.IsSystem) { 'SYSTEM' } else { $d.BusType }")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", probe], capture_output=True, text=True, timeout=60)
    bus = (r.stdout or "").strip()
    if bus == "SYSTEM" or r.returncode:
        raise PermissionError("Refusing to erase a system disk.")
    if bus not in {"USB", "SD", "MMC"}:
        raise PermissionError(f"Only USB/SD drives can be erased here (this one is {bus or 'unknown'}).")
    # Format-Volume needs admin: run it elevated – Windows shows its permission prompt (UAC).
    fmt = (f"Format-Volume -DriveLetter {letter} -FileSystem exFAT -NewFileSystemLabel {label} "
           "-Force -Confirm:$false | Out-Null")
    elevate = (f"$p = Start-Process powershell -Verb RunAs -Wait -PassThru -WindowStyle Hidden "
               f"-ArgumentList '-NoProfile','-Command','{fmt}'; exit $p.ExitCode")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", elevate], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise RuntimeError("Formatting was cancelled or failed. " + (r.stderr or "").strip()[-300:])
    return {"ok": True, "mount": f"{letter.upper()}:\\", "label": label}
