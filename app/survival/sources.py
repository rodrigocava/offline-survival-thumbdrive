"""Where every download comes from – resolved live at plan time (setup and Update).

Each resolver returns plain dicts describing downloads; `setup.py` turns them into engine tasks.
Download dict keys: id, title, kind ("file"|"archive"), url, dest (relative to the kit), size,
sha256/md5, version, pick (archives), replaces (globs of old versions to delete after success).

Checked live 2026-11-29: Kiwix publishes `<file>.sha256`, Geofabrik `<file>.md5`, GitHub lists
`digest: sha256:…` per asset, Hugging Face `?blobs=true` gives `lfs.sha256`, Linux Mint a
`sha256sum.txt` per release.
"""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor

from . import net

KIWIX = "https://download.kiwix.org"
# Drive platforms → (kiwix-tools build, llama.cpp asset suffix). Intel Macs are not supported.
PLATFORMS = {
    "macos-arm64": ("macos-arm64", "bin-macos-arm64.tar.gz"),
    "linux-x64": ("linux-x86_64", "bin-ubuntu-x64.tar.gz"),
    "linux-arm64": ("linux-aarch64", "bin-ubuntu-arm64.tar.gz"),
    "windows-x64": ("win-x86_64", "bin-win-cpu-x64.zip"),
}
# Folder names the app looks in (platform_info.Layout.kiwix_serve)
KIWIX_DIRS = {"macos-arm64": "macos-arm64", "linux-x64": "linux-x86_64", "linux-arm64": "linux-aarch64",
              "windows-x64": "windows"}
MODEL_SIZES = {"small": (3.0, 5.0, 4.0), "medium": (7.0, 10.0, 9.0)}   # min, max, ideal B params
FALLBACK_MODELS = {"small": "unsloth/Qwen3.5-4B-GGUF", "medium": "unsloth/Qwen3.5-9B-GGUF"}
# Small English humanitarian/survival manuals (zimgit project) – useful whatever the language.
SURVIVAL_MANUALS = ["zimgit-post-disaster_en", "zimgit-medicine_en", "zimgit-water_en",
                    "zimgit-food-preparation_en", "zimgit-knots_en"]


def _vkey(s: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]


_LISTINGS: dict[str, tuple[float, list[str]]] = {}


def _listing(path: str) -> list[str]:
    """A Kiwix folder listing, cached 30 min – download.kiwix.org rate-limits listings (HTTP 429)."""
    import time
    hit = _LISTINGS.get(path)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    html = net.get_text(f"{KIWIX}/{path.strip('/')}/")
    names = sorted(set(re.findall(r'href="([^"?/]+)"', html)))
    _LISTINGS[path] = (time.time(), names)
    return names


def _sha256_file(url: str) -> str | None:
    """`<hex>  name` text files (Kiwix, Organic Maps)."""
    try:
        m = re.match(r"\s*([0-9a-fA-F]{64})\b", net.get_text(url, timeout=20))
        return m[1].lower() if m else None
    except Exception:
        return None


def _digest(asset: dict) -> str | None:
    d = asset.get("digest") or ""
    return d.split(":", 1)[1] if d.startswith("sha256:") else None


# ---------------------------------------------------------------------- maps
PMTILES_VERSION = "1.31.2"
PMTILES_TOOLS = {
    "macos-arm64": ("go-pmtiles-1.31.2_Darwin_arm64.zip",
                    "40528f7f616fcbf91207cd48c8fc023d213f6d86c0cbf1f748732803d1880f3d"),
    "linux-x64": ("go-pmtiles_1.31.2_Linux_x86_64.tar.gz",
                  "3ed7dbf4ec2e6dfe5e25b6f70d1ffc932729f93c86db353bf514dd71010a312f"),
    "linux-arm64": ("go-pmtiles_1.31.2_Linux_arm64.tar.gz",
                    "f8bd47e7ea866863489cad588fbaf2f31f42e5821f7a03f009b3769f05801cb1"),
    "windows-x64": ("go-pmtiles-1.31.2_Windows_x86_64.zip",
                    "a658baa4d7e55020aef6ca17bd9ff9faa1582671266b36f58c52db0ac8e785a1"),
}
MAP_ASSETS_VERSION = "028c18f713baecad011301ff7a69acc39bcc2ae7"
MAP_ASSETS_SIZE = 14_000_000             # installed fonts + icons (archive is about 6.1 MB)


def street_map() -> dict:
    """Daily world builds are ordered oldest first; the key is the installed version."""
    builds = net.get_json("https://build-metadata.protomaps.dev/builds.json")
    if not builds:
        raise RuntimeError("No Protomaps street map build available")
    key = builds[-1]["key"]
    if not re.fullmatch(r"\d{8}\.pmtiles", key):
        raise ValueError("Invalid Protomaps build key")
    return {"url": f"https://build.protomaps.com/{key}", "version": key}


def pmtiles_tool(plat: str) -> dict:
    """Setup-host tool only: install into the setup cache, never onto the drive."""
    if plat not in PMTILES_TOOLS:
        raise RuntimeError(f"Street map extraction is not supported on {plat}")
    name, sha = PMTILES_TOOLS[plat]
    return {"id": "pmtiles-tool", "title": "Street map extraction tool", "kind": "archive",
            "url": f"https://github.com/protomaps/go-pmtiles/releases/download/v{PMTILES_VERSION}/{name}",
            "sha256": sha, "version": PMTILES_VERSION, "dest": plat, "pick": "pmtiles"}


def map_assets() -> dict:
    top = f"basemaps-assets-{MAP_ASSETS_VERSION}"
    return {"id": "map-assets", "title": "Street map: fonts and icons", "kind": "archive",
            "url": f"https://codeload.github.com/protomaps/basemaps-assets/tar.gz/{MAP_ASSETS_VERSION}",
            "sha256": "57e40e8c512bd8042d0a3a251f19d0d1c8523ad963c666c3c6643bada4dc92d0",
            "version": MAP_ASSETS_VERSION, "size": 6_100_000, "dest": "maps/map-assets",
            "pick": "sprites/v4/light.json", "include": [f"{top}/fonts/*", f"{top}/sprites/v4/*"]}


def map_extract(extract: dict) -> dict:
    url = extract["pbf_url"]
    md5 = None
    try:
        md5 = net.get_text(url + ".md5", timeout=20).split()[0].lower()
    except Exception:
        pass
    return {"id": "map-extract", "title": f"OpenStreetMap data – {extract['name']}", "kind": "file",
            "url": url, "dest": "maps/region.osm.pbf", "size": net.head_size(url), "md5": md5,
            "version": md5 or url}


# ---------------------------------------------------------------------- library
def kiwix_book(choice: dict) -> dict:
    url = choice["url"]
    fname = url.rsplit("/", 1)[1]
    work, flavour = choice.get("work") or choice["key"], choice.get("flavour") or ""
    old = f"library/zims/{work}_{flavour}_*.zim" if flavour else f"library/zims/{work}_????-??.zim"
    return {"id": "zim:" + choice["key"], "title": choice["title"], "kind": "file", "url": url,
            "dest": f"library/zims/{fname}", "size": choice.get("size"), "version": fname,
            "sha256_url": url + ".sha256", "replaces": [old]}


def survival_manuals() -> list[dict]:
    files = [f for f in _listing("zim/other") if f.endswith(".zim")]
    out = []
    for prefix in SURVIVAL_MANUALS:
        cands = sorted((f for f in files if re.fullmatch(re.escape(prefix) + r"_\d{4}-\d{2}\.zim", f)), key=_vkey)
        if not cands:
            continue
        f = cands[-1]
        url = f"{KIWIX}/zim/other/{f}"
        out.append({"id": "zim:" + prefix, "title": prefix.replace("zimgit-", "").replace("_en", "").replace("-", " ").title()
                    + " (English manual)", "kind": "file", "url": url, "dest": f"library/zims/{f}",
                    "size": net.head_size(url), "version": f, "sha256_url": url + ".sha256",
                    "replaces": [f"library/zims/{prefix}_????-??.zim"]})
    return out


def kiwix_readers() -> list[dict]:
    files = [f for f in _listing("release/kiwix-tools") if re.match(r"kiwix-tools_.+-\d[\d.]*\.(tar\.gz|zip)$", f)]
    out = []
    for plat, (kplat, _) in PLATFORMS.items():
        cands = sorted((f for f in files if f.startswith(f"kiwix-tools_{kplat}-")), key=_vkey)
        if not cands:
            continue
        f = cands[-1]
        url = f"{KIWIX}/release/kiwix-tools/{f}"
        out.append({"id": f"reader:{plat}", "title": f"Library reader – {plat}", "kind": "archive", "url": url,
                    "dest": f"library/readers/{KIWIX_DIRS[plat]}", "size": None, "version": f,
                    "pick": "kiwix-serve", "sha256_url": url + ".sha256"})
    return out


# ---------------------------------------------------------------------- AI
def llama_engines() -> list[dict]:
    rels = net.get_json("https://api.github.com/repos/ggml-org/llama.cpp/releases", {"per_page": 10})
    for rel in rels:
        tag = rel.get("tag_name", "")
        # llama.cpp marks every build "prerelease", so only drafts are skipped.
        if rel.get("draft") or not re.fullmatch(r"b\d+", tag):
            continue
        assets = {a["name"]: a for a in rel.get("assets", [])}
        found = {p: assets.get(f"llama-{tag}-{suffix}") for p, (_, suffix) in PLATFORMS.items()}
        if all(found.values()):
            return [{"id": f"engine:{p}", "title": f"AI engine – {p}", "kind": "archive",
                     "url": a["browser_download_url"], "dest": f"ai/engine/{p}", "size": a["size"],
                     "sha256": _digest(a), "version": tag, "pick": "llama-server"} for p, a in found.items()]
    raise RuntimeError("No llama.cpp release with builds for every platform")


def _pick_repo(models: list[dict], size: str) -> str:
    rx = re.compile(r"^unsloth/Qwen(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)B-GGUF$")
    lo, hi, ideal = MODEL_SIZES[size]
    cands = []
    for m in models:
        r = rx.match(m.get("id") or m.get("modelId") or "")
        if r and lo <= float(r[2]) <= hi:
            cands.append((float(r[1]), -abs(float(r[2]) - ideal), r[0]))
    return max(cands)[2] if cands else FALLBACK_MODELS[size]


def ai_models() -> list[dict]:
    try:
        models = net.get_json("https://huggingface.co/api/models", {"author": "unsloth", "search": "Qwen", "limit": 1000})
    except Exception:
        models = []
    out = []
    for size in MODEL_SIZES:
        repo = _pick_repo(models, size)
        info = net.get_json(f"https://huggingface.co/api/models/{repo}", {"blobs": "true"})
        sib = [s for s in info.get("siblings", []) if re.search(r"-Q4_K_M\.gguf$", s["rfilename"])
               and "/" not in s["rfilename"] and not s["rfilename"].startswith("mmproj")]
        if not sib:
            continue
        s = sorted(sib, key=lambda x: x["rfilename"])[0]
        name = s["rfilename"]
        out.append({"id": f"model-{size}", "title": f"AI model ({size}) – {name.removesuffix('.gguf')}", "kind": "file",
                    "url": f"https://huggingface.co/{repo}/resolve/main/{name}", "dest": f"ai/models/{name}",
                    "size": s.get("size"), "sha256": (s.get("lfs") or {}).get("sha256"), "version": name,
                    "size_label": size})
    return out


# ---------------------------------------------------------------------- apps / linux
def organic_maps_apk() -> dict | None:
    r = net.get_json("https://api.github.com/repos/organicmaps/organicmaps/releases/latest")
    apk = next((a for a in r.get("assets", []) if a["name"].endswith(".apk")), None)
    if not apk:
        return None
    return {"id": "app:organicmaps", "title": "Organic Maps for Android (offline maps & GPS navigation)",
            "kind": "file", "url": apk["browser_download_url"], "dest": f"apps/{apk['name']}", "size": apk["size"],
            "sha256": _digest(apk), "version": apk["name"], "replaces": ["apps/OrganicMaps-*.apk"]}


def kiwix_android_apk() -> dict | None:
    apks = [f for f in _listing("release/kiwix-android") if f.endswith(".apk") and "standalone" in f]
    if not apks:
        return None
    f = sorted(apks, key=lambda x: _vkey(x.replace("-v", "-")))[-1]
    url = f"{KIWIX}/release/kiwix-android/{f}"
    return {"id": "app:kiwix-android", "title": "Kiwix for Android (reads the library on a phone)", "kind": "file",
            "url": url, "dest": f"apps/{f}", "size": net.head_size(url), "version": f,
            "replaces": ["apps/org.kiwix.kiwixmobile*.apk"]}


def linux_mint_iso(edition: str = "cinnamon") -> dict | None:
    base = "https://mirrors.edge.kernel.org/linuxmint/stable"
    vers = re.findall(r'href="(\d+(?:\.\d+)*)/"', net.get_text(base + "/"))
    if not vers:
        return None
    v = sorted(set(vers), key=_vkey)[-1]
    name = f"linuxmint-{v}-{edition}-64bit.iso"
    sha = None
    try:
        for line in net.get_text(f"{base}/{v}/sha256sum.txt", timeout=20).splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip("*") == name:
                sha = parts[0].lower()
    except Exception:
        pass
    url = f"{base}/{v}/{name}"
    return {"id": "linux:mint", "title": f"Linux Mint {v} ({edition.title()}) – start any PC from this drive", "kind": "file",
            "url": url, "dest": f"linux/{name}", "size": net.head_size(url), "sha256": sha, "version": name,
            "replaces": ["linux/linuxmint-*.iso"]}


# ---------------------------------------------------------------------- the app itself
APP_REPO = "rodrigocava/offline-survival-thumbdrive"
APP_BRANCH = "main"


def app_source() -> dict:
    """The newest app code: the `main` commit's archive, pinned by its SHA (so an unchanged main is
    skipped by the download manifest). SURVIVAL_APP_URL overrides it (tests / tagged releases)."""
    override = os.environ.get("SURVIVAL_APP_URL")
    if override:
        url, version = override, override
    else:
        sha = net.get_json(f"https://api.github.com/repos/{APP_REPO}/commits/{APP_BRANCH}")["sha"]
        url, version = f"https://github.com/{APP_REPO}/archive/{sha}.tar.gz", sha
    return {"id": "app-source", "title": "Newest app version", "kind": "archive", "url": url,
            "dest": ".app-source", "size": None, "version": version, "pick": "app/app.py"}


# ---------------------------------------------------------------------- portable Python
PYTHON_MINOR = "3.13"
# python-build-standalone target triple and the pip platform tag for its wheels.
# macOS 15 because the pyvalhalla wheel is macosx_15_0_arm64; pip also accepts older macOS/manylinux tags.
RUNTIMES = {
    "macos-arm64": ("aarch64-apple-darwin", "macosx_15_0_arm64"),
    "linux-x64": ("x86_64-unknown-linux-gnu", "manylinux_2_28_x86_64"),
    "linux-arm64": ("aarch64-unknown-linux-gnu", "manylinux_2_28_aarch64"),
    "windows-x64": ("x86_64-pc-windows-msvc", "win_amd64"),
}
# Installed into every platform's Python on the drive (routing, services rebuild, cards PDF).
RUNTIME_PACKAGES = ["pyvalhalla", "osmium", "reportlab", "cryptography"]   # cryptography: the vault (AES-GCM)


def site_packages(plat: str) -> str:
    """Relative to runtime/<plat>/."""
    return "Lib/site-packages" if plat.startswith("windows") else f"lib/python{PYTHON_MINOR}/site-packages"


def python_executable(plat: str) -> str:
    return "python.exe" if plat.startswith("windows") else "bin/python3"


def python_runtimes() -> list[dict]:
    """Newest CPython 3.13 'install_only_stripped' build per platform (astral-sh/python-build-standalone)."""
    rel = net.get_json("https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest")
    out = []
    only = {p for p in os.environ.get("SURVIVAL_RUNTIME_PLATFORMS", "").split(",") if p}   # dev/testing only
    for plat, (triple, _) in RUNTIMES.items():
        if only and plat not in only:
            continue
        rx = re.compile(rf"cpython-{re.escape(PYTHON_MINOR)}\.(\d+)\+\d+-{re.escape(triple)}-install_only_stripped\.tar\.gz$")
        cands = [(int(m[1]), a) for a in rel.get("assets", []) if (m := rx.match(a["name"]))]
        if not cands:
            raise RuntimeError(f"No Python {PYTHON_MINOR} build for {plat} in {rel.get('tag_name')}")
        _, a = max(cands, key=lambda c: c[0])
        out.append({"id": f"runtime:{plat}", "title": f"Python for {plat}", "kind": "archive",
                    "url": a["browser_download_url"], "dest": f"runtime/{plat}", "size": a["size"],
                    "sha256": _digest(a), "version": a["name"], "pick": python_executable(plat), "plat": plat,
                    # Case-colliding terminfo names (P4/p4) can't coexist on exFAT/NTFS; Python doesn't need them.
                    "exclude": ["*/share/terminfo/*"]})
    return out


# ---------------------------------------------------------------------- checksums
def fill_checksums(downloads: list[dict]) -> None:
    """Fetch the `.sha256` side files for downloads that only know where theirs is (in parallel)."""
    todo = [d for d in downloads if d.get("sha256_url") and not d.get("sha256")]
    with ThreadPoolExecutor(8) as ex:
        for d, sha in zip(todo, ex.map(lambda d: _sha256_file(d["sha256_url"]), todo)):
            d["sha256"] = sha


def fill_sizes(downloads: list[dict]) -> None:
    todo = [d for d in downloads if d.get("size") is None and d.get("url")]
    with ThreadPoolExecutor(8) as ex:
        for d, size in zip(todo, ex.map(lambda d: net.head_size(d["url"]), todo)):
            d["size"] = size
