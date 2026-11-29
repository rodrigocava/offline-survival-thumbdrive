import plistlib
import subprocess
from types import SimpleNamespace

import pytest

from survival import erase


@pytest.fixture()
def usb(tmp_path, monkeypatch):
    mount = tmp_path / "SURVIVAL"
    mount.mkdir()
    (mount / "notes.txt").write_text("x")
    (mount / "Fotos").mkdir()
    (mount / ".Spotlight-V100").mkdir()
    rec = {"mount": str(mount), "label": "SURVIVAL", "fs": "exfat", "total": 100, "free": 40,
           "removable": True, "fat32": False}
    monkeypatch.setattr(erase.drives, "list_drives", lambda: [rec])
    monkeypatch.setattr(erase.drives, "_is_system_disk", lambda path, record: False)
    return mount, rec


def test_contents_lists_what_would_be_lost(usb):
    mount, _ = usb
    c = erase.contents(str(mount))
    assert [x["name"] for x in c["entries"]] == ["Fotos", "notes.txt"] and c["used"] == 60


def test_never_the_system_disk_or_fixed_drives(usb, monkeypatch):
    mount, rec = usb
    monkeypatch.setattr(erase.drives, "_is_system_disk", lambda path, record: True)
    assert erase.eligible(str(mount))[0] is False
    monkeypatch.setattr(erase.drives, "_is_system_disk", lambda path, record: False)
    rec["removable"] = False
    assert erase.eligible(str(mount))[0] is False


def test_wrong_name_never_runs_anything(usb, monkeypatch):
    mount, _ = usb
    monkeypatch.setattr(erase.sys, "platform", "darwin")
    monkeypatch.setattr(erase.subprocess, "run", lambda *a, **k: pytest.fail("must not run a command"))
    with pytest.raises(PermissionError):
        erase.erase(str(mount), "nope")


def _fake_diskutil(mount, calls, boot_dir=None):
    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[:2] == ["diskutil", "info"]:
            target = cmd[-1]
            data = ({"ParentWholeDisk": "disk4"} if target == str(mount) else
                    {"MountPoint": "/Volumes/SURVIVALKIT"} if target == "disk4s1" else
                    {"MountPoint": str(boot_dir)} if target == "disk4s2" else
                    {"Internal": False, "RemovableMedia": True, "BusProtocol": "USB"})
            return SimpleNamespace(stdout=plistlib.dumps(data), returncode=0)
        return SimpleNamespace(stdout="Finished", stderr="", returncode=0)
    return run


def test_mac_erases_the_whole_usb_disk_as_exfat_mbr(usb, monkeypatch):
    mount, _ = usb
    monkeypatch.setattr(erase.sys, "platform", "darwin")
    calls = []
    monkeypatch.setattr(erase.subprocess, "run", _fake_diskutil(mount, calls))
    out = erase.erase(str(mount), "survival", "Survival Kit!")
    assert ["diskutil", "eraseDisk", "ExFAT", "SURVIVALKIT", "MBR", "/dev/disk4"] in calls
    assert out == {"ok": True, "mount": "/Volumes/SURVIVALKIT", "label": "SURVIVALKIT"}


def test_mac_bootable_makes_exfat_first_and_marked_linuxboot(usb, monkeypatch, tmp_path):
    mount, rec = usb
    rec["total"] = 64 * 10**9
    boot = tmp_path / "LINUXBOOT"
    boot.mkdir()
    monkeypatch.setattr(erase.sys, "platform", "darwin")
    calls = []
    monkeypatch.setattr(erase.subprocess, "run", _fake_diskutil(mount, calls, boot))
    out = erase.erase(str(mount), "SURVIVAL", bootable=True)
    assert ["diskutil", "partitionDisk", "/dev/disk4", "2", "MBR", "ExFAT", "SURVIVAL", "R",
            "FAT32", "LINUXBOOT", "5G"] in calls
    assert out["boot"] == str(boot) and (boot / erase.MARKER).is_file()


def test_bootable_needs_a_big_enough_drive(usb, monkeypatch):
    mount, rec = usb
    rec["total"] = 8 * 10**9
    monkeypatch.setattr(erase.sys, "platform", "darwin")
    with pytest.raises(PermissionError):
        erase.erase(str(mount), "SURVIVAL", bootable=True)


def _fake_iso(tmp_path):
    """A tar stands in for the ISO (bsdtar reads both): EFI/BOOT/BOOTX64.EFI, casper/, and a symlink."""
    import os
    import tarfile
    src = tmp_path / "isosrc"
    (src / "EFI" / "BOOT").mkdir(parents=True)
    (src / "EFI" / "BOOT" / "BOOTX64.EFI").write_bytes(b"shim")
    (src / "casper").mkdir()
    (src / "casper" / "vmlinuz").write_bytes(b"kernel")
    os.symlink(".", src / "ubuntu")          # Mint/Ubuntu ISOs have this; FAT32 can't hold it
    iso = tmp_path / "mint.iso"
    with tarfile.open(iso, "w") as tar:
        for p in sorted(src.rglob("*")):
            tar.add(p, arcname=str(p.relative_to(src)), recursive=False)
    return iso


def test_make_bootable_unpacks_without_symlinks_and_skips_same_version(tmp_path, monkeypatch):
    if erase.sys.platform not in ("darwin", "win32") and not erase.shutil.which("bsdtar"):
        pytest.skip("needs bsdtar")
    iso = _fake_iso(tmp_path)
    boot = tmp_path / "boot"
    boot.mkdir()
    (boot / "old-file").write_text("old")
    erase._write_marker(boot, {})
    erase.make_bootable(iso, boot, "mint-22.3", log=lambda m: None)
    assert (boot / "EFI" / "BOOT" / "BOOTX64.EFI").read_bytes() == b"shim"
    assert (boot / "casper" / "vmlinuz").is_file()
    assert not (boot / "ubuntu").exists() and not (boot / "old-file").exists()
    assert erase._read_marker(boot)["iso"] == "mint-22.3"
    (boot / "casper" / "vmlinuz").write_bytes(b"untouched")
    erase.make_bootable(iso, boot, "mint-22.3", log=lambda m: None)   # same version → no-op
    assert (boot / "casper" / "vmlinuz").read_bytes() == b"untouched"


def test_make_bootable_refuses_a_partition_we_did_not_create(tmp_path):
    with pytest.raises(PermissionError):
        erase.make_bootable(tmp_path / "x.iso", tmp_path, "v", log=lambda m: None)


def test_mac_refuses_internal_disk_even_if_listed(usb, monkeypatch):
    mount, _ = usb
    monkeypatch.setattr(erase.sys, "platform", "darwin")

    def run(cmd, **kw):
        if cmd[:2] == ["diskutil", "info"]:
            data = {"ParentWholeDisk": "disk0"} if cmd[-1] == str(mount) else {"Internal": True}
            return SimpleNamespace(stdout=plistlib.dumps(data), returncode=0)
        pytest.fail("must not erase")
    monkeypatch.setattr(erase.subprocess, "run", run)
    with pytest.raises(PermissionError):
        erase.erase(str(mount), "SURVIVAL")


def test_label_cleaning():
    assert erase.clean_label("Survival Kit!") == "SURVIVALKIT"
    assert erase.clean_label("") == "SURVIVAL"
    assert erase.clean_label("linuxboot") == "SURVIVAL"   # reserved for the boot partition
    assert len(erase.clean_label("a" * 40)) == 11
