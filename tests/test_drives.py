import ctypes
from pathlib import Path
import plistlib
import shutil
from types import SimpleNamespace

import pytest

from survival import drives

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_lsblk_hierarchy_and_flags():
    result = drives.parse_lsblk((FIXTURES / "lsblk.json").read_text())
    assert [item["mount"] for item in result] == [
        "/boot/efi", "/", "/media/alice/Survival Kit", "/media/alice/OLD", "/media/alice/Backup",
    ]
    usb = result[2]
    assert usb == {"mount": "/media/alice/Survival Kit", "label": "Survival Kit",
                   "fs": "exfat", "total": 63999000000, "free": None,
                   "removable": True, "fat32": False}
    assert result[0]["removable"] is False
    assert result[3]["fat32"] is True
    assert result[3]["total"] == 8000000000
    assert result[4]["removable"] is True  # USB fixed disk, HOTPLUG=true.


def test_parse_diskutil_list_and_info():
    listed = drives.parse_diskutil((FIXTURES / "diskutil-list.plist").read_bytes())
    info = drives.parse_diskutil((FIXTURES / "diskutil-info.plist").read_bytes())
    assert len(listed) == len(info) == 1
    assert listed[0]["mount"] == info[0]["mount"] == "/Volumes/Survival Kit"
    assert listed[0]["total"] == info[0]["total"] == 63790284800
    assert info[0]["fs"] == "exfat"
    assert info[0]["free"] == 60000000000
    assert info[0]["fat32"] is False
    assert info[0]["removable"] is True


def test_diskutil_binary_plist_apfs_and_fat32():
    data = {"AllDisksAndPartitions": [{"APFSVolumes": [
        {"MountPoint": "/Volumes/APFS USB", "VolumeName": "APFS USB", "FilesystemType": "apfs", "Size": 100},
        {"MountPoint": "/", "FilesystemType": "apfs"},
    ]}, {"MountPoint": "/Volumes/OLD", "FilesystemName": "MS-DOS (FAT32)", "TotalSize": 20}]}
    result = drives.parse_diskutil(plistlib.dumps(data, fmt=plistlib.FMT_BINARY))
    assert [item["mount"] for item in result] == ["/Volumes/APFS USB", "/Volumes/OLD"]
    assert result[1]["fat32"] is True


def test_linux_wrapper_uses_usage_and_marks_system_disk(monkeypatch):
    monkeypatch.setattr(drives.sys, "platform", "linux")
    calls = []

    def run(*args):
        calls.append(args)
        return (FIXTURES / "lsblk.json").read_bytes()

    def disk_usage(mount):
        if mount.endswith("OLD"):
            raise FileNotFoundError("removed USB")
        return shutil._ntuple_diskusage(100, 30, 70)

    monkeypatch.setattr(drives, "_run", run)
    monkeypatch.setattr(drives.shutil, "disk_usage", disk_usage)
    records = drives._scan_drives()
    assert calls == [("lsblk", "-J", "-b", "-o", "NAME,MOUNTPOINT,FSTYPE,RM,HOTPLUG,LABEL,SIZE")]
    assert len(records) == 4
    assert records[0]["_system"] is True  # EFI sibling of the encrypted root.
    assert records[1]["_system"] is True
    assert records[2]["_system"] is False
    assert all(item["total"] == 100 and item["free"] == 70 for item in records)
    public = drives.list_drives()
    assert all(set(item) == set(drives._FIELDS) for item in public)


def test_mac_wrapper_enriches_info(monkeypatch):
    monkeypatch.setattr(drives.sys, "platform", "darwin")
    calls = []

    def run(*args):
        calls.append(args)
        if args[1] == "list":
            return (FIXTURES / "diskutil-list.plist").read_bytes()
        if args[-1] == "disk4s2":
            return (FIXTURES / "diskutil-info.plist").read_bytes()
        return plistlib.dumps({"DeviceIdentifier": args[-1]})

    monkeypatch.setattr(drives, "_run", run)
    monkeypatch.setattr(drives.shutil, "disk_usage", lambda _: shutil._ntuple_diskusage(64, 4, 60))
    result = drives.list_drives()
    assert calls[0] == ("diskutil", "list", "-plist", "external", "physical")
    assert ("diskutil", "info", "-plist", "disk4s2") in calls
    assert len(result) == 1
    assert result[0]["fs"] == "exfat"
    assert result[0]["total"] == 64 and result[0]["free"] == 60


def test_mac_external_apfs_container_is_followed(monkeypatch):
    physical = {"AllDisksAndPartitions": [{
        "DeviceIdentifier": "disk4", "Partitions": [{
            "DeviceIdentifier": "disk4s2", "Content": "Apple_APFS",
            "APFSContainerReference": "disk5",
        }],
    }]}
    container = {"AllDisksAndPartitions": [{
        "DeviceIdentifier": "disk5", "APFSVolumes": [{
            "DeviceIdentifier": "disk5s1", "MountPoint": "/Volumes/APFS USB",
            "VolumeName": "APFS USB", "Content": "Apple_APFS", "Size": 1000,
        }],
    }]}
    calls = []

    def run(*args):
        calls.append(args)
        if args == ("diskutil", "list", "-plist", "external", "physical"):
            data = physical
        elif args == ("diskutil", "list", "-plist", "disk5"):
            data = container
        elif args[-1] == "disk5s1":
            data = {"DeviceIdentifier": "disk5s1", "MountPoint": "/Volumes/APFS USB",
                    "VolumeName": "APFS USB", "FilesystemType": "apfs",
                    "ReadOnlyVolume": True, "Internal": False, "TotalSize": 1000}
        else:
            data = {"DeviceIdentifier": args[-1]}
        return plistlib.dumps(data)

    monkeypatch.setattr(drives, "_run", run)
    result = drives._mac_records()
    assert len(result) == 1
    assert result[0]["fs"] == "apfs"
    assert result[0]["_readonly"] is True
    assert ("diskutil", "list", "-plist", "disk5") in calls
    assert len(calls) == len(set(calls))


def test_windows_ctypes_wrapper_without_windows(monkeypatch):
    def logical():
        return (1 << 2) | (1 << 4) | (1 << 5)

    def kind(mount):
        return {"C:\\": 3, "E:\\": 2, "F:\\": 5}[mount]

    def info(mount, label, label_len, serial, component, flags, fs, fs_len):
        label.value = "System" if mount == "C:\\" else "USB"
        fs.value = "NTFS" if mount == "C:\\" else "FAT32"
        flags._obj.value = 0 if mount == "C:\\" else 0x00080000
        return True

    def space(mount, available, total, free):
        available._obj.value = 6_000_000_000
        total._obj.value = 8_000_000_000
        free._obj.value = 7_000_000_000
        return True

    kernel = SimpleNamespace(GetLogicalDrives=logical, GetDriveTypeW=kind,
                             GetVolumeInformationW=info, GetDiskFreeSpaceExW=space)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: kernel, raising=False)
    monkeypatch.setenv("SystemDrive", "C:")
    result = drives._windows_records()
    assert len(result) == 2  # CD-ROM excluded.
    assert result[0]["_system"] is True
    assert result[0]["removable"] is False
    assert result[1]["removable"] is True
    assert result[1]["fat32"] is True
    assert result[1]["_readonly"] is True
    assert result[1]["free"] == 6_000_000_000  # Caller-available, not raw free.
    assert len(kernel.GetDiskFreeSpaceExW.argtypes) == 4


@pytest.fixture
def destination(tmp_path, monkeypatch):
    record = drives._drive(str(tmp_path), "USB", "exfat", 1000, 800, True)
    monkeypatch.setattr(drives, "_scan_drives", lambda: [record])
    monkeypatch.setattr(drives.shutil, "disk_usage", lambda _: shutil._ntuple_diskusage(1000, 200, 800))
    monkeypatch.setattr(drives.os, "access", lambda *args: True)
    monkeypatch.setattr(drives, "_is_system_disk", lambda *args: False)
    if hasattr(drives.os, "statvfs"):
        monkeypatch.setattr(drives.os, "statvfs", lambda _: SimpleNamespace(f_flag=0))
    return tmp_path, record


def test_check_space_fat32_readonly_and_system(destination, monkeypatch):
    path, record = destination
    record.update(fat32=True, _readonly=True)
    monkeypatch.setattr(drives, "_is_system_disk", lambda *args: True)
    issues = drives.check(path, 801)
    assert len(issues) == 4
    assert "Not enough space" in issues[0]
    assert "FAT32" in issues[1] and "4 GB" in issues[1]
    assert "read-only" in issues[2]
    assert "system disk" in issues[3]


def test_check_folder_and_exact_free_space(destination):
    path, _ = destination
    folder = path / "kit"
    folder.mkdir()
    assert drives.check(folder, 800) == []
    assert drives.check(path, 0) == []
    with pytest.raises(ValueError):
        drives.check(path, -1)


def test_check_respects_caller_available_space(destination):
    path, record = destination
    record["free"] = 100  # e.g. a Windows quota below raw filesystem free space.
    assert "Not enough space" in drives.check(path, 101)[0]


def test_check_read_only_statvfs(destination, monkeypatch):
    path, _ = destination
    if not hasattr(drives.os, "statvfs"):
        pytest.skip("statvfs is POSIX-only")
    monkeypatch.setattr(drives.os, "statvfs", lambda _: SimpleNamespace(f_flag=getattr(drives.os, "ST_RDONLY", 1)))
    assert any("read-only" in issue for issue in drives.check(path, 10))


def test_check_no_write_permission(destination, monkeypatch):
    path, _ = destination
    monkeypatch.setattr(drives.os, "access", lambda *args: False)
    assert any("write permission" in issue for issue in drives.check(path, 10))


def test_check_inaccessible_path(tmp_path):
    assert "not an accessible" in drives.check(tmp_path / "missing", 100)[0]


def test_system_disk_detection():
    assert drives._is_system_disk(Path("/").resolve(), None)
    assert drives._is_system_disk(Path("/somewhere"), {"_system": True})


def test_no_os_operations_in_parsers(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("pure parsers must not inspect or modify drives")

    monkeypatch.setattr(drives.shutil, "disk_usage", fail)
    monkeypatch.setattr(drives.subprocess, "run", fail)
    assert drives.parse_lsblk('{"blockdevices": []}') == []
    assert drives.parse_diskutil(plistlib.dumps({})) == []
