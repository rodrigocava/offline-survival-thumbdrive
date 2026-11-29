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


def test_mac_erases_the_whole_usb_disk_as_exfat_mbr(usb, monkeypatch):
    mount, _ = usb
    monkeypatch.setattr(erase.sys, "platform", "darwin")
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[:2] == ["diskutil", "info"]:
            data = {"ParentWholeDisk": "disk4"} if cmd[-1] == str(mount) else \
                {"Internal": False, "RemovableMedia": True, "BusProtocol": "USB"}
            return SimpleNamespace(stdout=plistlib.dumps(data), returncode=0)
        return SimpleNamespace(stdout="Finished erase", stderr="", returncode=0)
    monkeypatch.setattr(erase.subprocess, "run", run)
    out = erase.erase(str(mount), "survival", "Survival Kit!")
    assert calls[-1] == ["diskutil", "eraseDisk", "ExFAT", "SURVIVALKIT", "MBR", "/dev/disk4"]
    assert out == {"ok": True, "mount": "/Volumes/SURVIVALKIT", "label": "SURVIVALKIT"}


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
    assert len(erase.clean_label("a" * 40)) == 11
