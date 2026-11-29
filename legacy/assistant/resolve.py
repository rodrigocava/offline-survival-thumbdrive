#!/usr/bin/env python3
"""Helpers for setup-library.sh (reads JSON on stdin, prints plain lines; no network access here).

  engines    GitHub releases JSON of ggml-org/llama.cpp  → "<platform> <asset name> <url> <tag>" per line
  pick-repos Hugging Face model search JSON              → "small <repo>" and "medium <repo>" (newest Qwen GGUF)
  pick-file  Hugging Face model JSON                     → the Q4_K_M .gguf file name
"""
import json
import re
import sys

ENGINE_ASSETS = {               # drive platform → llama.cpp release asset pattern (CPU builds; Metal on Apple Silicon)
    "macos-arm64": r"-bin-macos-arm64\.(tar\.gz|zip)$",
    "macos-x64": r"-bin-macos-x64\.(tar\.gz|zip)$",
    "linux-x64": r"-bin-ubuntu-x64\.(tar\.gz|zip)$",
    "windows-x64": r"-bin-win-cpu-x64\.zip$",
}
SIZES = {"small": (3.0, 5.0, 4.0), "medium": (7.0, 10.0, 9.0)}   # min, max, ideal billions of parameters


def engines(data):
    for rel in data:
        tag = rel.get("tag_name", "")
        if rel.get("draft") or not re.fullmatch(r"b\d+", tag):
            continue
        assets = rel.get("assets", [])
        found = {}
        for plat, pat in ENGINE_ASSETS.items():
            for a in assets:
                if re.search(pat, a["name"]):
                    found[plat] = a
                    break
        if "macos-arm64" in found and "windows-x64" in found:
            for plat, a in found.items():
                print(plat, a["name"], a["browser_download_url"], tag)
            return 0
    return 1


def pick_repos(data):
    rx = re.compile(r"^unsloth/Qwen(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)B-GGUF$")
    cands = []
    for m in data:
        mid = m.get("id") or m.get("modelId") or ""
        r = rx.match(mid)
        if r:
            cands.append((float(r.group(1)), float(r.group(2)), mid))
    ok = 1
    for size, (lo, hi, ideal) in SIZES.items():
        fit = [c for c in cands if lo <= c[1] <= hi]
        if not fit:
            continue
        best = max(fit, key=lambda c: (c[0], -abs(c[1] - ideal)))
        print(size, best[2])
        ok = 0
    return ok


def pick_file(data):
    names = [s["rfilename"] for s in data.get("siblings", [])]
    for pat in (r"^[^/]*-Q4_K_M\.gguf$", r"^[^/]*Q4_K_M[^/]*\.gguf$", r"^[^/]*-Q4_0\.gguf$"):
        hits = [n for n in names if re.search(pat, n) and "UD-" not in n and not n.startswith("mmproj")]
        if hits:
            print(sorted(hits)[0])
            return 0
    return 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(2)
    sys.exit({"engines": engines, "pick-repos": pick_repos, "pick-file": pick_file}[cmd](payload))
