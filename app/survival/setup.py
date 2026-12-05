"""Setup wizard + Update: plan what to download, check the drive, run the job.

    plan(place, lang)        → the /api/setup/plan answer (items with sizes, presets)
    check(mount, ids)        → space / file-system issues for that selection
    start(mount, ids, ...)   → writes config.json, runs downloads + build steps in the background
    update(kit)              → re-plan from the kit's config.json with the newest versions and start

Everything is written inside <mount>/SurvivalDrive (KIT_NAME). Heavy builds (Valhalla tiles,
services.json) run in a local cache folder and are then copied onto the drive.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import catalog, config as cfgmod, drives, erase, geo, routing, sources
from .downloads import Engine, Task
from .platform_info import WINDOWS, Layout, plat

KIT_NAME = "SurvivalDrive"   # the folder on the drive: only the start scripts and guides at its top…
DATA_NAME = "kit"            # …and everything else in this one folder inside it
TOP_DOCS = ("README.md", "QUICK_START.md", "AGENTS.md")
# What drives set up before 2026-12-05 kept at the top of SurvivalDrive/ (config.json last: while it's
# still at the top, an interrupted move just continues next time).
OLD_TOP = ("app", "ai", "apps", "library", "linux", "logs", "maps", "pipeline", "routing", "runtime", "vault",
           ".setup", ".app-source", "config.json")


def top_dir(kit: Path) -> Path:
    """SurvivalDrive/ for a kit at SurvivalDrive/kit (an old-layout kit is its own top)."""
    return kit.parent if kit.name == DATA_NAME else kit


def migrate_layout(top: Path) -> bool:
    """Move an old-layout kit (everything at the top of SurvivalDrive/) into SurvivalDrive/kit/. Same drive,
    so these are renames: instant, nothing copied. Only our own folders move."""
    if not (top / "config.json").is_file() or (top / DATA_NAME / "config.json").exists():
        return False
    data = top / DATA_NAME
    data.mkdir(exist_ok=True)
    for name in OLD_TOP:
        for n in (name, "._" + name):            # macOS keeps ._ metadata files next to things on exFAT
            if (top / n).exists() and not (data / n).exists():
                os.replace(top / n, data / n)
    return True


def _runs_from(top: Path) -> bool:
    try:
        Path(__file__).resolve().relative_to(top.resolve())
        return True
    except ValueError:
        return False


def kit_for(mount: str | Path, migrate: bool = False) -> Path:
    """The kit folder on a drive: SurvivalDrive/kit. An old-layout kit is moved into it (migrate=True), unless
    this very app runs from it – then its start script moves it on the next start."""
    top = Path(mount) / KIT_NAME
    if (top / "config.json").is_file() and not (top / DATA_NAME / "config.json").is_file():
        if not migrate or _runs_from(top):
            return top
        migrate_layout(top)
    return top / DATA_NAME
APP_DIR = Path(__file__).resolve().parent.parent          # …/app
REPO_DIR = APP_DIR.parent                                  # …/ (has pipeline/, docs)
GB = 1_000_000_000


def _map_size(bbox: list[float]) -> int:
    w, s, e, n = bbox
    return int(max(20, min(800, 115 * (e - w) * (n - s))) * 1_000_000)


def cache_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") if WINDOWS \
        else Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    d = base / "survival-drive"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _dir_size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else 0


def _replace_dir(src: Path, dest: Path) -> None:
    """Copy src → dest.new, then swap (old → dest.old → deleted). No symlinks on exFAT."""
    new, old = dest.with_name(dest.name + ".new"), dest.with_name(dest.name + ".old")
    for p in (new, old):
        if p.exists():
            shutil.rmtree(p)
    shutil.copytree(src, new, symlinks=False, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    if dest.exists():
        dest.rename(old)
    new.rename(dest)
    if old.exists():
        shutil.rmtree(old)


class Setup:
    def __init__(self) -> None:
        self.runtimes: list[dict] = []
        self.plan_progress: dict = {"running": False, "done": 0, "total": 0, "pending": []}
        self.app_updated = False
        self.engine: Engine | None = None
        self.kit: Path | None = None
        self.items: dict[str, dict] = {}      # id → item (from the last plan)
        self.last_plan: dict | None = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ plan
    def plan(self, place: dict, lang: str | None = None, accept_language: str = "", *,
             bbox: list[float] | None = None) -> dict:
        cc = (place.get("country_code") or "").upper()
        lang = lang or geo.pick_language(accept_language, cc)
        center = (place["lat"], place["lon"]) if "lat" in place else None
        bbox = bbox if bbox is not None else geo.region_bbox(place["bbox"], center=center)
        # Progress for /api/setup/plan-progress: the page shows "(n/total) – <what>" while it waits.
        steps = ["regions", "map", "street_map", "books", "manuals", "readers", "engines", "models", "organicmaps",
                 "kiwix_android", "linux", "runtimes", "sizes"]
        self.plan_progress = {"running": True, "done": 0, "total": len(steps), "pending": list(steps)}
        index = geo.load_index(cache_dir() / "geofabrik-index.json")
        self._tick("regions")
        extract = geo.pick_extract(bbox, index)
        if not extract or not extract.get("parent"):
            # A continent (no parent) is a huge download – e.g. Luxembourg's padded area spills into
            # three neighbours → "europe" (~30 GB). Prefer the extract that holds the place itself.
            # Use the point itself: a country's shape fills too little of its bbox to pass coverage.
            lat, lon = center or ((place["bbox"][1] + place["bbox"][3]) / 2, (place["bbox"][0] + place["bbox"][2]) / 2)
            near = geo.pick_extract([lon - 0.01, lat - 0.01, lon + 0.01, lat + 0.01], index)
            if near and near.get("parent"):
                extract = near
        if not extract:
            raise RuntimeError("No OpenStreetMap extract covers this place")

        def item(id_, group, title, desc, downloads=(), size=None, requires=(), recommended=True, **kw):
            dl = list(downloads)
            if size is None:
                size = sum(d.get("size") or 0 for d in dl) if dl and all(d.get("size") for d in dl) else (
                    sum(d.get("size") or 0 for d in dl) or None)
            return {"id": id_, "group": group, "title": title, "desc": desc, "size": size,
                    "recommended": recommended, "required": False, "requires": list(requires),
                    "downloads": dl, **kw}

        # Resolve sources in parallel – each is a few HTTP requests.
        with ThreadPoolExecutor(8) as ex:
            def submit(key, fn, *args):
                f = ex.submit(fn, *args)
                f.add_done_callback(lambda _f, key=key: self._tick(key))
                return f
            f_map = submit("map", sources.map_extract, extract)
            f_street = submit("street_map", sources.street_map)
            f_books = submit("books", catalog.entries, geo.to_iso639_3(lang) or "eng")
            f_manuals = submit("manuals", sources.survival_manuals)
            f_readers = submit("readers", sources.kiwix_readers)
            f_engines = submit("engines", sources.llama_engines)
            f_models = submit("models", sources.ai_models)
            f_om = submit("organicmaps", sources.organic_maps_apk)
            f_ka = submit("kiwix_android", sources.kiwix_android_apk)
            f_iso = submit("linux", sources.linux_mint_iso)
            f_rt = submit("runtimes", sources.python_runtimes)
        warnings: list[str] = []

        def optional(future, what, empty):
            """Nice-to-have sources (manuals, phone apps, Linux ISO) must not sink the whole plan."""
            try:
                return future.result()
            except Exception as e:  # noqa: BLE001
                warnings.append(f"{what} unavailable right now ({e}) – try again later")
                return empty
        pbf = f_map.result()
        readers = f_readers.result()
        sources.fill_sizes(readers)
        self._tick("sizes")
        pbf_size = pbf.get("size") or 0
        street_source = optional(f_street, "Street map", None)

        items = [
            item("map-view", "maps", "Street map",
                 "Offline streets and landmarks for your area, with fonts and icons. Space is estimated.",
                 [sources.map_assets()], size=_map_size(bbox) + sources.MAP_ASSETS_SIZE,
                 map_source=street_source),
            item("map-extract", "maps", pbf["title"], "Raw map data for the area (also used to rebuild routes offline).", [pbf]),
            item("routing", "maps", "Offline directions (walk, bike, car)",
                 f"Route planner covering all of {extract['name']}.", size=int(pbf_size * 1.15) or None,
                 requires=["map-extract"]),
            item("services", "maps", "Hospitals, pharmacies, police, shelters, water…",
                 "A searchable directory of emergency services around you.", size=max(int(pbf_size * 0.03), 5_000_000),
                 requires=["map-extract"]),
        ]
        books = catalog.suggest(f_books.result())
        for b in books:
            items.append(item("zim:" + b["key"], "library", b["title"],
                              f"{b['group'].title()} · {b['flavour'] or 'standard'}", [sources.kiwix_book(b)],
                              requires=["readers"], recommended=False, book_group=b["group"], flavour=b["flavour"],
                              work=b["work"]))
        for m in optional(f_manuals, "Survival manuals", []):
            items.append(item(m["id"], "library", m["title"], "Practical humanitarian manual (English).", [m],
                              requires=["readers"]))
        items.append(item("readers", "library", "Library readers (Mac, Windows, Linux)",
                          "Programs that open the library offline.", readers))
        models = {m["size_label"]: m for m in f_models.result()}
        items.append(item("ai-engine", "ai", "AI engine (Mac, Windows, Linux)", "Runs the AI models offline.", f_engines.result()))
        for size, m in models.items():
            items.append(item(m["id"], "ai", m["title"],
                              "Fast, works on most laptops (8 GB RAM)." if size == "small" else "Smarter, needs 16 GB RAM.",
                              [m], requires=["ai-engine"], model_size=size))
        for apk in (optional(f_om, "Organic Maps", None), optional(f_ka, "Kiwix for Android", None)):
            if apk:
                items.append(item(apk["id"], "apps", apk["title"], "Install on an Android phone from the drive.", [apk]))
        iso = optional(f_iso, "Linux ISO", None)
        if iso:
            items.append(item(iso["id"], "linux", iso["title"],
                              "Start any PC from about 2012 on (and Intel Macs) from this drive. On the drive step, use "
                              "'Erase this drive…' → 'Also make it bootable' (a Ventoy drive works too).",
                              [iso], recommended=False))

        self.runtimes = f_rt.result()
        # Measured on NTFS: all four runtimes + packages = 1.09 GB (≈ 3× the archive + ~200 MB each).
        base_size = _dir_size(APP_DIR) + _dir_size(REPO_DIR / "pipeline") + sum(
            int((r["size"] or 0) * 3) + 200_000_000 for r in self.runtimes)
        self.items = {i["id"]: i for i in items}
        presets = self._presets(items, base_size)
        for i in items:
            i["recommended"] = i["id"] in presets["64"]
        groups = []
        titles = {"maps": "Maps & routes", "library": "Offline library", "ai": "AI assistant", "apps": "Phone apps",
                  "linux": "Bootable Linux"}
        for g, t in titles.items():
            gi = [{k: v for k, v in i.items() if k not in {"downloads", "map_source"}}
                  for i in items if i["group"] == g]
            if gi:
                groups.append({"id": g, "title": t, "items": gi})
        w, s, e, n = bbox
        km_lat = 111.2
        self.last_plan = {
            "place": place, "country": cc, "lang": lang, "languages": geo.languages_for(cc) + (["en"] if "en" not in geo.languages_for(cc) else []),
            "region": {"bbox": bbox, "width_km": round((e - w) * km_lat * math.cos(math.radians((s + n) / 2))),
                       "height_km": round((n - s) * km_lat), "extract": extract["name"], "extract_id": extract["id"]},
            "groups": groups, "presets": presets, "warnings": warnings,
            "base": {"id": "app", "title": "The app, portable Python for Mac/Windows/Linux, local emergency numbers",
                     "size": base_size},
        }
        return self.last_plan

    def _tick(self, key: str) -> None:
        with self.lock:
            p = self.plan_progress
            if key in p.get("pending", []):
                p["pending"].remove(key)
                p["done"] += 1

    def _presets(self, items: list[dict], base: int) -> dict:
        by = {i["id"]: i for i in items}
        sz = lambda ids: sum(by[i]["size"] or 0 for i in ids if i in by)  # noqa: E731
        core = [i for i in ("map-view", "map-extract", "routing", "services", "readers", "ai-engine", "app:organicmaps",
                            "app:kiwix-android") if i in by]
        manuals = [i["id"] for i in items if i["id"].startswith("zim:zimgit-")]
        out = {}
        for gb, models in ((32, ["model-small"]), (64, ["model-small", "model-medium"]), (128, ["model-small", "model-medium"])):
            ids = core + manuals + [m for m in models if m in by]
            budget = gb * GB * 0.92 - base - sz(ids)      # 8 % headroom (formatting, file system)
            # Greedy like catalog.suggest: medicine > travel > Wikipedia > dictionary > how-to,
            # best flavour (maxi > nopic > mini) that still fits, one flavour per work.
            prio = {"medicine": 0, "wikivoyage": 1, "wikipedia": 2, "wiktionary": 3, "how-to": 4}
            fl = {"maxi": 0, "nopic": 1, "mini": 2}
            books = sorted((i for i in items if i.get("book_group")),
                           key=lambda i: (prio.get(i["book_group"], 9), fl.get(i["flavour"], 3)))
            works = set()
            for b in books:
                work = b["work"]
                if work in works or not b["size"] or b["size"] > budget:
                    continue
                ids.append(b["id"])
                works.add(work)
                budget -= b["size"]
            out[str(gb)] = ids
        return out

    # ------------------------------------------------------------------ check
    def _selection(self, ids: list[str]) -> list[dict]:
        sel, todo = {}, list(ids)
        while todo:
            i = todo.pop()
            if i in self.items and i not in sel:
                sel[i] = self.items[i]
                todo += self.items[i]["requires"]
        return list(sel.values())

    def check(self, mount: str, ids: list[str]) -> dict:
        mount_p = Path(mount)
        kit = kit_for(mount_p)
        if not self.items:   # the app restarted since the page planned: it must plan again
            return {"ok": False, "need": 0, "free": 0, "kit": str(kit), "replan": True, "existing": False,
                    "issues": ["The list of downloads expired – refreshing it."]}
        sel = self._selection(ids)
        need = sum(i["size"] or 0 for i in sel) + (self.last_plan or {}).get("base", {}).get("size", 0)
        # Already-present downloads don't need space again. Use the download manifest (what the engine
        # itself uses to skip): catalog sizes are only approximate – Kiwix rounds to the kilobyte, so an
        # exact size match failed for every book and a Resume asked for 30 GB that was already there.
        try:
            manifest = json.loads((kit / ".setup" / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = {}
        for i in sel:
            for d in i["downloads"]:
                rec = manifest.get(d["id"]) or {}
                if rec.get("version") == d.get("version") and (kit / d["dest"]).exists():
                    need -= sources.MAP_ASSETS_SIZE if i["id"] == "map-view" else (d.get("size") or 0)
            if i["id"] == "map-view":
                source = i.get("map_source") or {}
                rec = manifest.get("map-view") or {}
                if (source.get("version") and rec.get("version") == source["version"]
                        and (kit / "maps" / "map.pmtiles").is_file()):
                    need -= (i["size"] or 0) - sources.MAP_ASSETS_SIZE
            built = {"routing": kit / "routing" / "tiles", "services": kit / "maps" / "services.json"}.get(i["id"])
            if built is not None and built.exists():
                need -= i["size"] or 0
        if all((manifest.get(r["id"]) or {}).get("version") == r.get("version") for r in self.runtimes):
            need -= (self.last_plan or {}).get("base", {}).get("size", 0)   # Python runtimes already there
        need = max(0, need)
        try:
            free = shutil.disk_usage(mount_p).free
        except OSError:
            return {"ok": False, "need": need, "free": 0, "kit": str(kit), "issues": ["Drive not found"], "existing": False}
        issues = drives.check(str(mount_p), need)
        info = next((d for d in drives.list_drives() if d["mount"] == str(mount_p)), {})
        if info.get("fat32"):
            big = [d["dest"].rsplit("/", 1)[-1] for i in sel for d in i["downloads"] if (d.get("size") or 0) >= 4 * 2**30]
            if big:
                issues.append("FAT32 can't hold files over 4 GB – these would be skipped: " + ", ".join(big))
        boot = erase.boot_partition(str(mount_p))
        # Linux chosen but the drive can't boot: the page must make it bootable (or drop Linux) first.
        needs_boot = any(i["group"] == "linux" for i in sel) and not boot["kind"]
        dev = os.environ.get("SURVIVAL_DEV") == "1"   # tests: allow a scratch folder on the system disk
        blocking = [x for x in issues if x.startswith("Not enough space") or "read-only" in x.lower()
                    or ("system" in x.lower() and not dev)]
        return {"ok": not blocking and not needs_boot, "need": need, "free": free, "kit": str(kit), "issues": issues,
                "existing": (kit / "config.json").is_file(), "boot": boot["kind"], "needs_boot": needs_boot}

    # ------------------------------------------------------------------ run
    def running(self) -> bool:
        return bool(self.engine and self.engine.snapshot().get("state") == "running")

    def start(self, mount: str, ids: list[str], place: dict | None = None, lang: str | None = None) -> None:
        with self.lock:
            if self.running():
                raise RuntimeError("A download is already running")
            if not self.last_plan:
                raise RuntimeError("Plan first")
            chk = self.check(mount, ids)
            if not chk["ok"]:
                raise RuntimeError("; ".join(chk["issues"]) or "The drive can't be used")
            kit = kit_for(mount, migrate=True)
            sel = self._selection(ids)
            L = Layout(kit)
            p = self.last_plan
            prev = cfgmod.load(L)
            cfgmod.save(L, {**prev, "place": place or p["place"], "country": p["country"], "lang": lang or p["lang"],
                            "locale": f"{lang or p['lang']}-{p['country']}", "bbox": p["region"]["bbox"],
                            "region": {k: p["region"][k] for k in ("extract", "extract_id")},
                            "selected": sorted(i["id"] for i in sel), "updated": time.strftime("%Y-%m-%d")})
            runtimes = list(self.runtimes)
            running_rt = _running_runtime(kit)
            if WINDOWS and running_rt:
                # Windows locks the running python.exe/DLLs: keep this platform's Python as it is
                # (its packages are still refreshed); it gets replaced by the next update run elsewhere.
                runtimes = [r for r in runtimes if r["plat"] != running_rt]
            downloads = [d for i in sel for d in i["downloads"]] + runtimes
            from_kit = REPO_DIR.resolve() == kit.resolve()
            if from_kit:   # Update running from the drive: fetch the newest app code from GitHub main
                downloads.append(sources.app_source())
            sources.fill_checksums(downloads)
            tasks = [self._app_task(kit, from_kit)] + [self._task(d) for d in downloads]
            for r in self.runtimes:
                # The running Windows runtime isn't re-downloaded, so its packages step has no download to wait for.
                tasks.append(Task(id=f"packages:{r['plat']}", title=f"Install Python packages – {r['plat']}", kind="step",
                                  after=[r["id"]] if r in runtimes else [],
                                  run=lambda log, kit=kit, plat=r["plat"]: install_packages(kit, plat, log)))
            ids_sel = {i["id"] for i in sel}
            if "map-view" in ids_sel:
                tasks.append(self._map_task(kit, p, self.items["map-view"].get("map_source")))
            if "routing" in ids_sel:
                tasks.append(Task(id="routing", title="Build offline directions", kind="step", after=["map-extract"],
                                  run=lambda log, kit=kit: self._build_routing(kit, log)))
            boot = erase.boot_partition(mount)
            for i in sel:   # Linux ISO + our LINUXBOOT partition → unpack it there so the drive boots
                if i["group"] == "linux" and boot["kind"] == "linuxboot":
                    d = i["downloads"][0]
                    tasks.append(Task(id="linux-boot", title="Make the drive bootable (Linux)", kind="step",
                                      after=[d["id"]], run=lambda log, kit=kit, d=d, b=boot["mount"]:
                                      erase.make_bootable(kit / d["dest"], Path(b), d["version"], log)))
            if "services" in ids_sel:
                tasks.append(Task(id="services", title="Build the services directory", kind="step", after=["map-extract"],
                                  run=lambda log, kit=kit, p=p: self._build_services(kit, p, log)))
            for i in sel:
                if i.get("model_size"):
                    d = i["downloads"][0]
                    tasks.append(Task(id=f"pointer:{i['model_size']}", title=f"Select the {i['model_size']} AI model",
                                      kind="step", after=[d["id"]],
                                      run=lambda log, kit=kit, s=i["model_size"], n=d["dest"]: (
                                          (kit / "ai" / "models" / f"{s}.current").write_text(Path(n).name + "\n", encoding="utf-8"))))
            self.kit = kit
            self.app_updated = False
            self.engine = Engine(kit)
            self.engine.start(tasks)

    def update(self, kit: Path) -> None:
        conf = cfgmod.load(Layout(kit))
        if not conf.get("place"):
            raise RuntimeError("This drive has no config.json – run the setup wizard")
        self.plan(conf["place"], conf.get("lang"), bbox=conf.get("bbox"))
        self.start(str(top_dir(kit).parent), conf.get("selected", []), conf["place"], conf.get("lang"))

    def cancel(self) -> None:
        if self.engine:
            self.engine.cancel()

    def progress(self) -> dict:
        if not self.engine:
            return {"state": "idle", "kit": None, "bytes": 0, "total": 0, "speed_bps": 0, "eta_s": None,
                    "started": None, "tasks": []}
        conf = cfgmod.load(Layout(self.kit)) if self.kit else {}
        return {**self.engine.snapshot(), "kit": str(self.kit),
                "place": (conf.get("place") or {}).get("display_name"), "lang": conf.get("lang"),
                # New app code is on the drive but this process still runs the old one.
                "restart_needed": self.app_updated}

    # ------------------------------------------------------------------ tasks
    @staticmethod
    def _task(d: dict) -> Task:
        return Task(id=d["id"], title=d["title"], kind=d.get("kind", "file"), url=d["url"], dest=d["dest"],
                    size=d.get("size"), sha256=d.get("sha256"), md5=d.get("md5"), version=d.get("version"),
                    pick=d.get("pick"), replaces=list(d.get("replaces") or []), exclude=list(d.get("exclude") or []),
                    include=list(d.get("include") or []))

    def _map_task(self, kit: Path, plan: dict, source: dict | None) -> Task:
        area = (plan.get("place") or {}).get("display_name", "").split(",")[0]

        def run(log):
            if not source:
                raise RuntimeError("Street map build unavailable – try again later")
            tool = self._pmtiles_tool(log)
            work = cache_dir() / "build"
            work.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="street-map-", dir=work) as temporary:
                out = Path(temporary) / "map.pmtiles"
                bbox_arg = ",".join(str(v) for v in plan["region"]["bbox"])
                cmd = [str(tool), "extract", source["url"], str(out), f"--bbox={bbox_arg}", "--maxzoom=15"]
                log("Cutting the street map for your area")
                with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding="utf-8", errors="replace") as process:
                    try:
                        for line in process.stdout:
                            log(line.rstrip())
                        if process.wait():
                            raise RuntimeError(f"Street map extraction failed (exit {process.returncode})")
                    except BaseException:
                        process.kill()
                        process.wait()
                        raise
                if not out.is_file() or not out.stat().st_size:
                    raise RuntimeError("Street map extraction produced no map")
                log("Copying the street map to the drive")
                dest = kit / "maps" / "map.pmtiles"
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".new")
                shutil.copy2(out, tmp)
                log("Street map ready")
                os.replace(tmp, dest)

        # No dependency on routing, services or assets: each can finish even if another fails.
        return Task(id="map-view", title=f"Street map: {area} area" if area else "Cutting the street map for your area",
                    kind="step", dest="maps/map.pmtiles", version=source["version"] if source else None, run=run)

    def _pmtiles_tool(self, log) -> Path:
        host = plat()
        d = sources.pmtiles_tool(host)
        root = cache_dir() / "tools" / f"pmtiles-{sources.PMTILES_VERSION}"
        engine = Engine(root)
        log("Preparing the street map extraction tool")
        engine.start([self._task(d)])
        try:
            while not engine.wait(1):
                log("Preparing the street map extraction tool…")
        finally:
            if not engine.wait(0):
                engine.cancel()
                engine.wait()
        row = engine.snapshot()["tasks"][0]
        if row["state"] not in {"done", "skipped"}:
            raise RuntimeError(f"Street map tool: {row['error'] or row['state']}")
        return root / host / ("pmtiles.exe" if host.startswith("windows") else "pmtiles")

    def _app_task(self, kit: Path, from_kit: bool = False) -> Task:
        """Install app/ + pipeline/ on the drive: from this checkout during setup, or – when Update runs
        from the drive itself – from the `main` archive downloaded by the "app-source" task."""
        def run(log):
            src = kit / ".app-source" if from_kit else REPO_DIR
            if not (src / "app" / "app.py").is_file():
                raise RuntimeError(f"No app code found in {src}")
            version = _source_version(kit) if from_kit else _checkout_version()
            if from_kit and version and version == _installed_version(kit):
                log(f"App already at {version[:12]}")
            elif src.resolve() != kit.resolve():
                log(f"Installing app version {(version or 'dev')[:12]}")
                _replace_dir(src / "app", kit / "app")
                if (src / "pipeline").is_dir():
                    _replace_dir(src / "pipeline", kit / "pipeline")
                for name in TOP_DOCS:
                    if (src / name).is_file():
                        shutil.copy2(src / name, top_dir(kit) / name)
                (kit / "app" / "VERSION").write_text((version or "dev") + "\n", encoding="utf-8")
                self.app_updated = from_kit
            write_launchers(top_dir(kit))
        return Task(id="app", title="Install the app on the drive", kind="step", run=run,
                    after=["app-source"] if from_kit else [])

    def _build_routing(self, kit: Path, log) -> None:
        pbf = kit / "maps" / "region.osm.pbf"
        work = cache_dir() / "build" / "routing"
        if work.exists():
            shutil.rmtree(work)
        log("Building routing tiles (this can take a few minutes)")
        routing.build_tiles(pbf, work, log=log)
        log("Copying routing tiles to the drive")
        _replace_dir(work / "tiles", kit / "routing" / "tiles")
        shutil.copy2(work / "valhalla.json", kit / "routing" / "valhalla.json")
        shutil.rmtree(work, ignore_errors=True)

    def _build_services(self, kit: Path, plan: dict, log) -> None:
        sys.path.insert(0, str(REPO_DIR / "pipeline"))
        import services as svcbuild  # pipeline/services.py
        out = cache_dir() / "build" / "services.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        svcbuild.build(kit / "maps" / "region.osm.pbf", tuple(plan["region"]["bbox"]), out, lang=plan["lang"], log=log)
        tmp = kit / "maps" / "services.json.new"
        shutil.copy2(out, tmp)
        os.replace(tmp, kit / "maps" / "services.json")


def _running_runtime(kit: Path) -> str | None:
    """The platform whose bundled Python (kit/runtime/<plat>) runs this process, if any."""
    try:
        rel = Path(sys.executable).resolve().relative_to((kit / "runtime").resolve())
        return rel.parts[0]
    except (ValueError, IndexError):
        return None


def _installed_version(kit: Path) -> str | None:
    try:
        return (kit / "app" / "VERSION").read_text().strip() or None
    except OSError:
        return None


def _source_version(kit: Path) -> str | None:
    """Version (main commit SHA) of the downloaded app archive, from the download manifest."""
    try:
        man = json.loads((kit / ".setup" / "manifest.json").read_text())
        return (man.get("app-source") or {}).get("version")
    except (OSError, ValueError):
        return None


def _checkout_version() -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(REPO_DIR), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return _installed_version(REPO_DIR)


def install_packages(kit: Path, plat: str, log) -> None:
    """pip-install RUNTIME_PACKAGES for `plat` using THIS Python's pip (it can't run the other platforms'
    interpreters), as binary wheels only, into a local folder – then copy into the drive's site-packages."""
    major, minor = sources.PYTHON_MINOR.split(".")
    tag = sources.RUNTIMES[plat][1]
    work = cache_dir() / "build" / f"packages-{plat}"
    shutil.rmtree(work, ignore_errors=True)
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-input",
           "--target", str(work), "--only-binary=:all:", "--platform", tag, "--python-version", f"{major}.{minor}",
           "--implementation", "cp", "--upgrade", *sources.RUNTIME_PACKAGES]
    log(f"Downloading packages for {plat}: {', '.join(sources.RUNTIME_PACKAGES)}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"pip failed for {plat}: {(r.stderr or r.stdout).strip()[-400:]}")
    dest = kit / "runtime" / plat / sources.site_packages(plat)
    dest.mkdir(parents=True, exist_ok=True)
    log(f"Copying packages to the drive ({plat})")
    for item in work.iterdir():
        if item.name in ("__pycache__", "bin"):
            continue
        target = dest / item.name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
        if item.is_dir():
            shutil.copytree(item, target, symlinks=False, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(item, target)
    # The valhalla tools must be executable after the copy (exFAT/zip may drop the bit).
    for f in (dest / "valhalla" / "bin").glob("*"):
        if f.is_file() and not WINDOWS:
            f.chmod(f.stat().st_mode | 0o111)
    shutil.rmtree(work, ignore_errors=True)


def write_launchers(top: Path) -> None:
    """Start scripts at the top of SurvivalDrive/. They move an old-layout kit into kit/, run from kit/,
    prefer the bundled Python (kit/runtime/<plat>/) and fall back to a system python3 ≥ 3.12."""
    kit = top
    mac = """#!/bin/sh
# Double-click to start the Survival Drive (first time: right-click → Open).
cd "$(dirname "$0")" || exit 1
# Drives set up before Dec 2026 kept everything here: move it into kit/ (same drive, so it's instant).
if [ -f config.json ] && [ ! -f kit/config.json ]; then
  mkdir -p kit
  for n in app ai apps library linux logs maps pipeline routing runtime vault .setup .app-source config.json; do
    if [ -e "$n" ] && [ ! -e "kit/$n" ]; then mv "$n" "kit/$n"; fi
    if [ -e "._$n" ] && [ ! -e "kit/._$n" ]; then mv "._$n" "kit/._$n"; fi
  done
fi
if [ -f kit/app/app.py ]; then cd kit || exit 1; fi
PY="runtime/macos-arm64/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
# The app's Restart button exits with code 75: start it again (without opening another browser tab).
export SURVIVAL_LOOP=1
while :; do
  "$PY" app/app.py "$@"
  code=$?
  [ "$code" -eq 75 ] || exit "$code"
  case " $* " in *" --no-browser "*) ;; *) set -- "$@" --no-browser ;; esac
done
"""
    sh = """#!/bin/sh
# Start the Survival Drive. Linux: right-click → Run as a Program, or in a terminal:  sh "Start (Linux).sh"
cd "$(dirname "$0")" || exit 1
# Drives set up before Dec 2026 kept everything here: move it into kit/ (same drive, so it's instant).
if [ -f config.json ] && [ ! -f kit/config.json ]; then
  mkdir -p kit
  for n in app ai apps library linux logs maps pipeline routing runtime vault .setup .app-source config.json; do
    if [ -e "$n" ] && [ ! -e "kit/$n" ]; then mv "$n" "kit/$n"; fi
    if [ -e "._$n" ] && [ ! -e "kit/._$n" ]; then mv "._$n" "kit/._$n"; fi
  done
fi
if [ -f kit/app/app.py ]; then cd kit || exit 1; fi
case "$(uname -m)" in aarch64|arm64) P=linux-arm64 ;; *) P=linux-x64 ;; esac
PY="runtime/$P/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
# The app's Restart button exits with code 75: start it again (without opening another browser tab).
export SURVIVAL_LOOP=1
while :; do
  "$PY" app/app.py "$@"
  code=$?
  [ "$code" -eq 75 ] || exit "$code"
  case " $* " in *" --no-browser "*) ;; *) set -- "$@" --no-browser ;; esac
done
"""
    bat = "@echo off\r\nrem Double-click to start the Survival Drive.\r\ncd /d \"%~dp0\"\r\n" \
          "rem Drives set up before Dec 2026 kept everything here: move it into kit\\ (same drive, instant).\r\n" \
          "if exist config.json if not exist kit\\config.json (\r\n  if not exist kit mkdir kit\r\n" \
          "  for %%n in (app ai apps library linux logs maps pipeline routing runtime vault .setup .app-source config.json) do if exist \"%%n\" if not exist \"kit\\%%n\" move \"%%n\" \"kit\\%%n\" >nul\r\n" \
          ")\r\nif exist kit\\app\\app.py cd kit\r\n" \
          "set PY=runtime\\windows-x64\\python.exe\r\nif not exist \"%PY%\" set PY=python\r\n" \
          "rem The app's Restart button exits with code 75: start it again.\r\nset SURVIVAL_LOOP=1\r\nset EXTRA=\r\n" \
          ":run\r\n\"%PY%\" app\\app.py %* %EXTRA%\r\nif errorlevel 75 if not errorlevel 76 (set EXTRA=--no-browser& goto run)\r\npause\r\n"
    old = top / "start.sh"   # the Linux launcher's name before 2026-12: remove it if it's ours
    try:
        if old.is_file() and "Start the Survival Drive" in old.read_text(encoding="utf-8", errors="replace"):
            old.unlink()
    except OSError:
        pass
    for name, text in (("Start (Mac).command", mac), ("Start (Linux).sh", sh)):
        p = kit / name
        p.write_text(text, encoding="utf-8", newline="\n")   # Windows default is cp1252 (no "→")
        try:
            p.chmod(0o755)
        except OSError:
            pass
    (kit / "Start (Windows).bat").write_bytes(bat.encode())
