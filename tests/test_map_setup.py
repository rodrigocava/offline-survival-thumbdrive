"""Street map planning and installation, with no network or native executables."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile

import pytest

from survival import downloads, setup as setupmod, sources
from survival.downloads import Engine, Task
from survival.setup import Setup


PLACE = {"display_name": "São Paulo, Brasil", "country_code": "BR", "lat": -23.55, "lon": -46.63,
         "bbox": [-46.83, -24.01, -46.37, -23.36]}
BUILD = {"key": "20261129.pmtiles", "size": 139901272595}


def tar_bytes(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, body in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(body)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(body))
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("Unexpected network request")
    monkeypatch.setattr(downloads.urllib.request, "urlopen", unexpected)
    monkeypatch.setattr(sources.net, "get_json", unexpected)
    monkeypatch.setattr(sources.net, "get_text", unexpected)
    monkeypatch.setattr(sources.net, "head_size", unexpected)
    monkeypatch.setattr(setupmod.drives, "check", lambda mount, need: [])
    monkeypatch.setattr(setupmod.drives, "list_drives", lambda: [])
    monkeypatch.setattr(setupmod.erase, "boot_partition", lambda mount: {"kind": None, "mount": None})


@pytest.fixture
def planned(monkeypatch, tmp_path):
    monkeypatch.setattr(setupmod, "cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(setupmod.geo, "load_index", lambda path: {})
    monkeypatch.setattr(setupmod.geo, "pick_extract", lambda bbox, index: {
        "id": "sudeste", "name": "Sudeste", "parent": "brazil"})
    monkeypatch.setattr(sources, "map_extract", lambda extract: {
        "id": "map-extract", "title": "OSM", "url": "https://fixture.invalid/region.osm.pbf",
        "dest": "maps/region.osm.pbf", "size": 100_000_000, "version": "pbf-v1"})
    monkeypatch.setattr(sources.net, "get_json", lambda url: [BUILD])
    monkeypatch.setattr(setupmod.catalog, "entries", lambda lang: [])
    monkeypatch.setattr(setupmod.catalog, "suggest", lambda books: [])
    for name in ("survival_manuals", "kiwix_readers", "llama_engines", "ai_models", "python_runtimes"):
        monkeypatch.setattr(sources, name, lambda: [])
    for name in ("organic_maps_apk", "kiwix_android_apk", "linux_mint_iso"):
        monkeypatch.setattr(sources, name, lambda: None)
    s = Setup()
    s.plan(PLACE, "pt")
    return s


@pytest.fixture
def assets_archive():
    top = f"basemaps-assets-{sources.MAP_ASSETS_VERSION}"
    return tar_bytes({
        f"{top}/fonts/Noto Sans Regular/0-255.pbf": b"regular",
        f"{top}/fonts/Noto Sans Bold/256-511.pbf": b"bold",
        f"{top}/fonts/OFL.txt": b"license",
        f"{top}/sprites/v4/light.json": b"{}",
        f"{top}/sprites/v4/light.png": b"png",
        f"{top}/sprites/v4/dark@2x.png": b"png2",
        f"{top}/sprites/v3/light.json": b"old",
        f"{top}/scripts/build.js": b"script",
        f"{top}/README.md": b"readme",
        f"{top}/other/unwanted.txt": b"unwanted",
        f"{top}/scripts/fonts/unwanted.txt": b"unwanted",
    })


@pytest.fixture
def fake_downloads(monkeypatch, assets_archive):
    # Exercise the real engine's verification, archive installation and manifest writes.
    original = sources.map_assets
    def assets():
        return {**original(), "sha256": hashlib.sha256(assets_archive).hexdigest()}
    monkeypatch.setattr(sources, "map_assets", assets)

    def download(engine, index, relative):
        task = engine._tasks[index]
        if task.id == "map-assets":
            body = assets_archive
        elif task.id == "map-extract":
            body = b"fake pbf"
        else:
            raise AssertionError(f"Unexpected download: {task.id}")
        engine._path(relative).write_bytes(body)
        engine._update(index, bytes=len(body), total=len(body))
    monkeypatch.setattr(Engine, "_download", download)


@pytest.fixture
def startable(planned, fake_downloads, monkeypatch):
    # Replace the pinned source with the checksum of our tiny fixture after planning.
    planned.items["map-view"]["downloads"] = [sources.map_assets()]
    monkeypatch.setattr(Setup, "_app_task", lambda self, kit, from_kit=False:
                        Task(id="app", title="App", kind="step", run=lambda log: None))
    return planned


def fake_process(monkeypatch, *, fail=False):
    commands = []
    class Process:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            assert kwargs["stderr"] == setupmod.subprocess.STDOUT
            self.stdout = io.StringIO("extract.go:612: Extract transferred 138 MB for an archive size of 132 MB\n")
            self.returncode = 7 if fail else 0
            Path(cmd[3]).write_bytes(b"partial" if fail else b"fake pmtiles")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.stdout.close()

        def wait(self):
            return self.returncode

        def kill(self):
            pass
    monkeypatch.setattr(setupmod.subprocess, "Popen", Process)
    return commands


def finish(s):
    assert s.engine.wait(5), "Setup did not finish"
    return {row["id"]: row for row in s.engine.snapshot()["tasks"]}


def test_plan_street_map_estimate_and_presets(planned):
    p = planned.last_plan
    item = next(i for g in p["groups"] for i in g["items"] if i["id"] == "map-view")
    w, s, e, n = p["region"]["bbox"]
    assert item["title"] == "Street map" and item["group"] == "maps"
    assert item["recommended"] and not item["requires"]
    assert item["size"] == int(max(20, min(800, 115 * (e - w) * (n - s))) * 1_000_000) + 14_000_000
    assert 20_000_000 < item["size"] < 815_000_000
    assert "estimated" in item["desc"]
    assert all("map-view" in ids for ids in p["presets"].values())


def test_build_picker_uses_last_entry(monkeypatch):
    def metadata(url):
        assert url == "https://build-metadata.protomaps.dev/builds.json"
        # Intentionally out of lexical order: use the feed order, not a sorted key.
        return [{"key": "20261201.pmtiles"}, BUILD]
    monkeypatch.setattr(sources.net, "get_json", metadata)
    assert sources.street_map() == {"url": "https://build.protomaps.com/20261129.pmtiles",
                                    "version": "20261129.pmtiles"}


def test_empty_builds_are_reported(monkeypatch):
    monkeypatch.setattr(sources.net, "get_json", lambda url: [])
    with pytest.raises(RuntimeError, match="No Protomaps"):
        sources.street_map()


@pytest.mark.parametrize("host", sources.PMTILES_TOOLS)
def test_tool_pinned_and_cached_only_on_setup_host(tmp_path, monkeypatch, host):
    d = sources.pmtiles_tool(host)
    assert d["sha256"] and len(d["sha256"]) == 64
    assert "/v1.31.2/" in d["url"] and d["version"] == "1.31.2"
    binary = "pmtiles.exe" if host.startswith("windows") else "pmtiles"
    if d["url"].endswith(".zip"):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(binary, b"tool")
        body = buffer.getvalue()
    else:
        body = tar_bytes({binary: b"tool"})
    monkeypatch.setattr(sources, "pmtiles_tool", lambda plat: {**d, "sha256": hashlib.sha256(body).hexdigest()})
    monkeypatch.setattr(setupmod, "cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(setupmod, "plat", lambda: host)
    calls = []
    def download(engine, index, relative):
        calls.append(engine._tasks[index].url)
        engine._path(relative).write_bytes(body)
    monkeypatch.setattr(Engine, "_download", download)
    path = Setup()._pmtiles_tool(lambda msg: None)
    assert path == tmp_path / "cache" / "tools" / "pmtiles-1.31.2" / host / binary
    assert path.read_bytes() == b"tool" and path.stat().st_mode & 0o111
    assert Setup()._pmtiles_tool(lambda msg: None) == path
    assert calls == [d["url"]]


def test_assets_archive_installs_only_fonts_and_v4(tmp_path, fake_downloads):
    engine = Engine(tmp_path / "kit")
    engine.start([Setup._task(sources.map_assets())])
    assert engine.wait(5) and engine.snapshot()["state"] == "done"
    root = engine.root / "maps" / "map-assets"
    assert {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} == {
        "fonts/Noto Sans Regular/0-255.pbf", "fonts/Noto Sans Bold/256-511.pbf", "fonts/OFL.txt",
        "sprites/v4/light.json", "sprites/v4/light.png", "sprites/v4/dark@2x.png"}


def test_start_map_command_cache_copy_manifest_and_unchanged_skip(startable, tmp_path, monkeypatch):
    s = startable
    bbox = [-47.2, -24.1, -46.2, -23.0]
    s.last_plan["region"]["bbox"] = bbox
    tool = tmp_path / "cache" / "tools" / "pmtiles-1.31.2" / "linux-arm64" / "pmtiles"
    monkeypatch.setattr(Setup, "_pmtiles_tool", lambda self, log: tool)
    commands = fake_process(monkeypatch)
    s.start(str(tmp_path), ["map-view"])
    rows = finish(s)
    assert rows["map-view"]["state"] == rows["map-assets"]["state"] == "done"
    cmd, = commands
    assert cmd[:3] == [str(tool), "extract", "https://build.protomaps.com/20261129.pmtiles"]
    assert cmd[4:] == ["--bbox=-47.2,-24.1,-46.2,-23.0", "--maxzoom=15"]
    assert Path(cmd[3]).is_relative_to(tmp_path / "cache" / "build")
    kit = tmp_path / "SurvivalDrive" / "kit"
    assert (kit / "maps" / "map.pmtiles").read_bytes() == b"fake pmtiles"
    assert not (kit / "maps" / "map.pmtiles.new").exists()
    manifest = json.loads((kit / ".setup" / "manifest.json").read_text())
    assert manifest["map-view"]["version"] == BUILD["key"]
    assert manifest["map-view"]["size"] == len(b"fake pmtiles")
    assert "Extract transferred 138 MB" in (kit / ".setup" / "setup.log").read_text()
    assert not (kit / "tools").exists()
    assert s.check(str(tmp_path), ["map-view"])["need"] == 0
    s.start(str(tmp_path), ["map-view"])
    assert finish(s)["map-view"]["state"] == "skipped"
    assert len(commands) == 1


@pytest.mark.parametrize("failure", ["extract", "metadata", "assets"])
def test_failed_map_does_not_stop_routes_or_services(startable, tmp_path, monkeypatch, failure):
    s = startable
    executed = []
    monkeypatch.setattr(Setup, "_pmtiles_tool", lambda self, log: tmp_path / "pmtiles")
    monkeypatch.setattr(s, "_build_routing", lambda kit, log: executed.append("routing"))
    monkeypatch.setattr(s, "_build_services", lambda kit, plan, log: executed.append("services"))
    fake_process(monkeypatch, fail=failure == "extract")
    if failure == "metadata":
        monkeypatch.setattr(sources.net, "get_json", lambda url: [])
        assert s.plan(PLACE, "pt")["warnings"]
        s.items["map-view"]["downloads"] = [sources.map_assets()]
    elif failure == "assets":
        s.items["map-view"]["downloads"][0]["sha256"] = "0" * 64
    kit = tmp_path / "SurvivalDrive" / "kit"
    (kit / "maps").mkdir(parents=True)
    (kit / "maps" / "map.pmtiles").write_bytes(b"old map")
    s.start(str(tmp_path), ["map-view", "routing", "services"])
    rows = finish(s)
    assert s.engine.snapshot()["state"] == "error"
    assert rows["map-assets" if failure == "assets" else "map-view"]["state"] == "error"
    assert rows["routing"]["state"] == rows["services"]["state"] == "done"
    assert set(executed) == {"routing", "services"}
    if failure != "assets":
        assert (kit / "maps" / "map.pmtiles").read_bytes() == b"old map"


def test_update_uses_saved_bbox_and_newest_build(startable, tmp_path, monkeypatch):
    s = startable
    monkeypatch.setattr(Setup, "_pmtiles_tool", lambda self, log: tmp_path / "pmtiles")
    commands = fake_process(monkeypatch)
    bbox = [-47.2, -24.1, -46.2, -23.0]
    s.last_plan["region"]["bbox"] = bbox
    s.start(str(tmp_path), ["map-view"])
    finish(s)
    kit = tmp_path / "SurvivalDrive" / "kit"
    monkeypatch.setattr(sources.net, "get_json", lambda url: [BUILD, {"key": "20261130.pmtiles"}])
    s.update(kit)
    assert finish(s)["map-view"]["state"] == "done"
    assert len(commands) == 2 and commands[-1][2].endswith("/20261130.pmtiles")
    assert commands[-1][4] == "--bbox=-47.2,-24.1,-46.2,-23.0"
    assert s.last_plan["region"]["bbox"] == bbox
    manifest = json.loads((kit / ".setup" / "manifest.json").read_text())
    assert manifest["map-view"]["version"] == "20261130.pmtiles"


def test_check_counts_map_components_independently(startable, tmp_path):
    s = startable
    kit = tmp_path / "SurvivalDrive" / "kit"
    (kit / ".setup").mkdir(parents=True)
    (kit / "maps" / "map-assets").mkdir(parents=True)
    (kit / "maps" / "map.pmtiles").write_bytes(b"map")
    manifest = {"map-view": {"version": BUILD["key"], "size": 3},
                "map-assets": {"version": sources.MAP_ASSETS_VERSION}}
    path = kit / ".setup" / "manifest.json"
    path.write_text(json.dumps(manifest))
    assert s.check(str(tmp_path), ["map-view"])["need"] == 0
    manifest["map-view"]["version"] = "old"
    path.write_text(json.dumps(manifest))
    assert s.check(str(tmp_path), ["map-view"])["need"] == s.items["map-view"]["size"] - 14_000_000
    (kit / "maps" / "map.pmtiles").unlink()
    manifest["map-view"]["version"] = BUILD["key"]
    path.write_text(json.dumps(manifest))
    assert s.check(str(tmp_path), ["map-view"])["need"] == s.items["map-view"]["size"] - 14_000_000
    manifest["map-assets"]["version"] = "old"
    path.write_text(json.dumps(manifest))
    assert s.check(str(tmp_path), ["map-view"])["need"] == s.items["map-view"]["size"]
