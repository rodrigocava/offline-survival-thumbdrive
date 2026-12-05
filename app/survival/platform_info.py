"""Platform, RAM and drive-layout helpers (stdlib only)."""
from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

WINDOWS = sys.platform.startswith("win")
MACOS = sys.platform == "darwin"


def plat() -> str:
    """macos-arm64 | linux-x64 | linux-arm64 | windows-x64 (others are unsupported but named)."""
    m = platform.machine().lower()
    arm = m in ("arm64", "aarch64") or m.startswith("arm")
    if MACOS:
        return "macos-arm64" if arm else "macos-x64"
    if WINDOWS:
        return "windows-arm64" if arm else "windows-x64"
    return "linux-arm64" if arm else "linux-x64"


def ram_gb() -> int:
    try:
        if MACOS:
            return round(int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True)) / 1e9)
        if WINDOWS:
            class MS(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("tpage", ctypes.c_ulonglong), ("apage", ctypes.c_ulonglong),
                            ("tvirt", ctypes.c_ulonglong), ("avirt", ctypes.c_ulonglong),
                            ("aext", ctypes.c_ulonglong)]
            s = MS()
            s.len = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))  # type: ignore[attr-defined]
            return round(s.total / 1e9)
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) * 1024 / 1e9)
    except Exception:
        pass
    return 0


def exe(name: str) -> str:
    return name + (".exe" if WINDOWS else "")


@dataclass
class Layout:
    """Where things live on the drive. `root` is the kit folder (e.g. /Volumes/X/SurvivalDrive/kit;
    drives set up before Dec 2026: /Volumes/X/SurvivalDrive).

    Matches the legacy SaoPauloOffline layout too, so the new app runs on existing drives.
    """
    root: Path

    @property
    def config(self) -> Path: return self.root / "config.json"
    @property
    def logs(self) -> Path: return self.root / "logs"
    @property
    def maps(self) -> Path: return self.root / "maps"
    @property
    def services_json(self) -> Path: return self.maps / "services.json"
    @property
    def routing(self) -> Path: return self.root / "routing"
    @property
    def valhalla_config(self) -> Path: return self.routing / "valhalla.json"
    @property
    def library(self) -> Path: return self.root / "library"
    @property
    def zims(self) -> Path: return self.library / "zims"
    @property
    def ai(self) -> Path: return self.root / "ai"
    @property
    def models(self) -> Path: return self.ai / "models"

    def kiwix_serve(self, p: str) -> Path:
        d = {"macos-arm64": "macos-arm64", "macos-x64": "macos-x86_64", "linux-arm64": "linux-aarch64",
             "linux-x64": "linux-x86_64"}.get(p, "windows")
        cand = self.library / "readers" / d / exe("kiwix-serve")
        if p == "macos-arm64" and not cand.exists():   # older drives only had the x86_64 build (Rosetta)
            cand = self.library / "readers" / "macos-x86_64" / exe("kiwix-serve")
        return cand

    def llama_server(self, p: str) -> Path:
        return self.ai / "engine" / p / exe("llama-server")


def valhalla_bin_dir() -> Path | None:
    """The valhalla executables ship inside the pyvalhalla wheel (site-packages/valhalla/bin).

    Its pip entry points only work when they are on PATH, so we call the binaries directly.
    """
    import importlib.util
    spec = importlib.util.find_spec("valhalla")
    if not spec or not spec.origin:
        return None
    d = Path(spec.origin).parent / "bin"
    return d if d.is_dir() else None


def valhalla_env() -> dict:
    """On Windows the binaries need the wheel's DLL folder (site-packages/pyvalhalla.libs) on PATH."""
    env = dict(os.environ)
    d = valhalla_bin_dir()
    if WINDOWS and d:
        libs = d.parent.parent / "pyvalhalla.libs"
        env["PATH"] = str(libs) + os.pathsep + env.get("PATH", "")
    return env
