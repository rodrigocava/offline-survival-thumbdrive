import os
import subprocess
import sys
from pathlib import Path

import pytest

from survival import setup as setupmod
from survival.setup import Setup, write_launchers

GB = 10**9


def item(id_, size, requires=(), **kw):
    return {"id": id_, "group": kw.pop("group", "x"), "title": id_, "size": size, "requires": list(requires),
            "downloads": [], "recommended": False, **kw}


def book(id_, size, group, flavour, work):
    return item("zim:" + id_, size, ["readers"], group="library", book_group=group, flavour=flavour, work=work)


def test_selection_pulls_in_requirements():
    s = Setup()
    s.items = {i["id"]: i for i in [item("map-extract", 1), item("routing", 1, ["map-extract"]),
                                     item("readers", 1), book("w_maxi", 1, "wikipedia", "maxi", "w")]}
    assert {i["id"] for i in s._selection(["routing"])} == {"routing", "map-extract"}
    assert {i["id"] for i in s._selection(["zim:w_maxi"])} == {"zim:w_maxi", "readers"}
    assert s._selection(["unknown"]) == []


def test_presets_pick_best_flavour_that_fits_and_one_per_work():
    items = [item("map-extract", 1 * GB), item("routing", 1 * GB), item("readers", GB // 10),
             item("ai-engine", GB // 10), item("model-small", 3 * GB), item("model-medium", 6 * GB),
             book("med_maxi", GB // 3, "medicine", "maxi", "med"), book("med_nopic", GB // 10, "medicine", "nopic", "med"),
             book("wp_maxi", 21 * GB, "wikipedia", "maxi", "wp"), book("wp_nopic", 7 * GB, "wikipedia", "nopic", "wp"),
             book("wp_mini", 2 * GB, "wikipedia", "mini", "wp")]
    p = Setup()._presets(items, 0)
    assert "zim:wp_maxi" in p["32"] and "zim:wp_nopic" not in p["32"]
    assert "zim:med_maxi" in p["32"] and "zim:med_nopic" not in p["32"]
    assert "model-medium" not in p["32"] and "model-medium" in p["64"]
    size32 = sum(i["size"] for i in items if i["id"] in p["32"])
    assert size32 <= 32 * GB * 0.92


def test_presets_fall_back_to_smaller_flavour():
    items = [item("model-small", 3 * GB), book("wp_maxi", 40 * GB, "wikipedia", "maxi", "wp"),
             book("wp_nopic", 12 * GB, "wikipedia", "nopic", "wp")]
    p = Setup()._presets(items, 0)
    assert "zim:wp_nopic" in p["32"] and "zim:wp_maxi" in p["64"]


def test_launchers(tmp_path):
    write_launchers(tmp_path)
    mac = (tmp_path / "Start (Mac).command").read_text()
    assert "app/app.py" in mac and (tmp_path / "Start (Mac).command").stat().st_mode & 0o111
    assert b"\r\n" in (tmp_path / "Start (Windows).bat").read_bytes()
    assert "linux-arm64" in (tmp_path / "Start (Linux).sh").read_text()


def test_replace_dir_swaps_atomically(tmp_path):
    src, dest = tmp_path / "src", tmp_path / "dest"
    src.mkdir()
    (src / "a.txt").write_text("new")
    dest.mkdir()
    (dest / "old.txt").write_text("old")
    setupmod._replace_dir(src, dest)
    assert (dest / "a.txt").read_text() == "new" and not (dest / "old.txt").exists()
    assert not (tmp_path / "dest.new").exists() and not (tmp_path / "dest.old").exists()


def test_app_task_is_a_no_op_copy_when_running_from_the_kit(tmp_path, monkeypatch):
    kit = tmp_path / "SurvivalDrive"
    (kit / "app").mkdir(parents=True)
    (kit / "app" / "app.py").write_text("")
    (kit / "QUICK_START.md").write_text("x")
    monkeypatch.setattr(setupmod, "REPO_DIR", kit)
    monkeypatch.setattr(setupmod, "APP_DIR", kit / "app")
    Setup()._app_task(kit).run(lambda msg: None)
    assert (kit / "QUICK_START.md").read_text() == "x" and (kit / "Start (Linux).sh").is_file()


def test_runtime_paths():
    from survival import sources
    assert sources.site_packages("windows-x64") == "Lib/site-packages"
    assert sources.site_packages("linux-arm64") == f"lib/python{sources.PYTHON_MINOR}/site-packages"
    assert sources.python_executable("windows-x64") == "python.exe"
    assert set(sources.RUNTIMES) == set(sources.PLATFORMS)


def _fake_source(kit, marker, sha):
    src = kit / ".app-source"
    (src / "app").mkdir(parents=True)
    (src / "app" / "app.py").write_text(marker)
    (src / "pipeline").mkdir()
    (src / "README.md").write_text("readme")
    (kit / ".setup").mkdir(parents=True, exist_ok=True)
    (kit / ".setup" / "manifest.json").write_text('{"app-source": {"version": "%s"}}' % sha)


def test_update_from_kit_installs_downloaded_app_and_flags_restart(tmp_path, monkeypatch):
    kit = tmp_path / "SurvivalDrive" / "kit"
    (kit / "app").mkdir(parents=True)
    (kit / "app" / "app.py").write_text("old")
    (kit / "app" / "VERSION").write_text("aaa\n")
    _fake_source(kit, "new", "bbb")
    monkeypatch.setattr(setupmod, "REPO_DIR", kit)
    s = Setup()
    task = s._app_task(kit, from_kit=True)
    assert task.after == ["app-source"]
    task.run(lambda msg: None)
    assert (kit / "app" / "app.py").read_text() == "new"
    assert (kit / "app" / "VERSION").read_text().strip() == "bbb"
    assert (kit.parent / "README.md").read_text() == "readme" and s.app_updated


def test_update_from_kit_skips_same_version(tmp_path, monkeypatch):
    kit = tmp_path / "SurvivalDrive" / "kit"
    (kit / "app").mkdir(parents=True)
    (kit / "app" / "app.py").write_text("current")
    (kit / "app" / "VERSION").write_text("bbb\n")
    _fake_source(kit, "should-not-copy", "bbb")
    monkeypatch.setattr(setupmod, "REPO_DIR", kit)
    s = Setup()
    s._app_task(kit, from_kit=True).run(lambda msg: None)
    assert (kit / "app" / "app.py").read_text() == "current" and not s.app_updated


def test_running_runtime_detects_bundled_python(tmp_path, monkeypatch):
    kit = tmp_path / "SurvivalDrive" / "kit"
    exe = kit / "runtime" / "windows-x64" / "python.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    monkeypatch.setattr(setupmod.sys, "executable", str(exe))
    assert setupmod._running_runtime(kit) == "windows-x64"
    monkeypatch.setattr(setupmod.sys, "executable", "/usr/bin/python3")
    assert setupmod._running_runtime(kit) is None


def test_check_asks_the_page_to_replan_after_an_app_restart(tmp_path):
    # A fresh process has no plan; the page still has its old one in sessionStorage.
    res = Setup().check(str(tmp_path), ["map-extract"])
    assert res["replan"] is True and res["ok"] is False


def test_check_requires_a_bootable_drive_when_linux_is_chosen(tmp_path, monkeypatch):
    s = Setup()
    s.items = {"linux:mint": item("linux:mint", 10, group="linux")}
    monkeypatch.setattr(setupmod.drives, "check", lambda mount, need: [])
    monkeypatch.setattr(setupmod.drives, "list_drives", lambda: [])
    monkeypatch.setattr(setupmod.erase, "boot_partition", lambda m: {"kind": None, "mount": None})
    res = s.check(str(tmp_path), ["linux:mint"])
    assert res["needs_boot"] is True and res["ok"] is False
    monkeypatch.setattr(setupmod.erase, "boot_partition", lambda m: {"kind": "linuxboot", "mount": "/x"})
    res = s.check(str(tmp_path), ["linux:mint"])
    assert res["needs_boot"] is False and res["ok"] is True and res["boot"] == "linuxboot"


def test_check_counts_files_already_on_the_drive_by_manifest_not_exact_size(tmp_path, monkeypatch):
    import json as _json
    kit = tmp_path / "SurvivalDrive" / "kit"
    (kit / ".setup").mkdir(parents=True)
    (kit / "library" / "zims").mkdir(parents=True)
    (kit / "library" / "zims" / "wp.zim").write_bytes(b"x" * 100)
    (kit / ".setup" / "manifest.json").write_text(_json.dumps({"zim:wp": {"version": "wp.zim"}}))
    s = Setup()
    # The catalog says 1 KB more than the real file (Kiwix rounds sizes).
    s.items = {"zim:wp": item("zim:wp", 10**10, downloads=[{"id": "zim:wp", "dest": "library/zims/wp.zim",
                                                             "size": 10**10, "version": "wp.zim"}])}
    monkeypatch.setattr(setupmod.drives, "check", lambda mount, need: [])
    monkeypatch.setattr(setupmod.drives, "list_drives", lambda: [])
    monkeypatch.setattr(setupmod.erase, "boot_partition", lambda m: {"kind": None, "mount": None})
    assert s.check(str(tmp_path), ["zim:wp"])["need"] == 0


def test_old_linux_launcher_removed_only_if_ours(tmp_path):
    from survival.setup import write_launchers
    (tmp_path / "start.sh").write_text("#!/bin/sh\n# Start the Survival Drive:  sh start.sh\n")
    write_launchers(tmp_path)
    assert not (tmp_path / "start.sh").exists() and (tmp_path / "Start (Linux).sh").is_file()
    (tmp_path / "start.sh").write_text("#!/bin/sh\necho my own script\n")
    write_launchers(tmp_path)
    assert (tmp_path / "start.sh").read_text() == "#!/bin/sh\necho my own script\n"


def _old_layout(top):
    for d in ("app", "maps", "vault", ".setup"):
        (top / d).mkdir(parents=True)
    (top / "app" / "app.py").write_text("import os, pathlib; pathlib.Path('ran.txt').write_text(os.getcwd())\n")
    (top / "maps" / "map.pmtiles").write_text("tiles")
    (top / "._maps").write_text("mac metadata")
    (top / "config.json").write_text("{}")
    (top / "README.md").write_text("guide")
    (top / "my notes.txt").write_text("not ours")


def test_migrate_layout_moves_only_our_folders(tmp_path):
    top = tmp_path / "SurvivalDrive"
    _old_layout(top)
    assert setupmod.kit_for(tmp_path) == top                     # read-only: still the old layout
    assert setupmod.kit_for(tmp_path, migrate=True) == top / "kit"
    assert sorted(p.name for p in top.iterdir()) == ["README.md", "kit", "my notes.txt"]
    assert (top / "kit" / "maps" / "map.pmtiles").read_text() == "tiles" and (top / "kit" / "._maps").exists()
    assert (top / "kit" / "config.json").is_file()
    assert setupmod.migrate_layout(top) is False                  # already done
    assert setupmod.top_dir(top / "kit") == top and setupmod.top_dir(top) == top


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_start_script_moves_an_old_layout_into_kit(tmp_path):
    top = tmp_path / "SurvivalDrive"
    _old_layout(top)
    write_launchers(top)
    env = {**os.environ, "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
    assert subprocess.run(["sh", str(top / "Start (Linux).sh")], env=env, timeout=30).returncode == 0
    assert sorted(p.name for p in top.iterdir() if not p.name.startswith("Start")) == ["README.md", "kit", "my notes.txt"]
    assert Path((top / "kit" / "ran.txt").read_text()).resolve() == (top / "kit").resolve()   # ran from kit/
    bat = (top / "Start (Windows).bat").read_bytes().decode()
    assert "if exist kit\\app\\app.py cd kit" in bat and 'move "%%n" "kit\\%%n"' in bat
