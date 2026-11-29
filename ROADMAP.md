# Roadmap

Goal: anyone runs **one command**, a page at http://localhost:8765 explains the drive, asks for their
city, and downloads everything onto the drive. Afterwards: plug the drive in, click the launcher,
use everything in the browser, with no internet.

Status key: ✅ done · 🚧 in progress · ⬜ not started

## Decisions (2026-11-29)

| Decision | Why |
|---|---|
| **Python app** (`app/app.py`, stdlib HTTP server + vanilla JS + SQLite) replaces the Java hub | The map/directory pipeline is already Python. `sqlite3` is built in. Easier to hack on. |
| **Portable Python ≥ 3.12 per platform** (python-build-standalone) on the drive under `runtime/<plat>/` | Windows has no Python, and macOS's `python3` is a stub that asks to install Xcode tools. |
| **Valhalla replaces GraphHopper** (`valhalla_service` from the pyvalhalla wheel) | No Java needed, 13 s build instead of minutes, 157 MB instead of 1.1 GB, routes in 3–75 ms. |
| **Platforms:** Apple Silicon Mac (macOS 15+), Windows x64, Linux x64/arm64 | pyvalhalla has no Intel-Mac wheel. Intel Mac users boot the drive's Linux. |
| **Map tiles from Protomaps** (`pmtiles extract` of a bbox) instead of planetiler | Planetiler is Java; the `pmtiles` CLI is one small Go binary. |
| Drive stays **exFAT**; Linux boot via **Ventoy** | Ventoy's data partition is exFAT, so ISOs are just files next to ours. |

## Features

1. 🚧 **Python app core.**
   - ✅ The app itself: static UI with Range support, proxies to `/llm` `/kiwix` `/valhalla`, `/api/status`, `/api/model`, `/api/route`, `/api/emergency`. It starts and stops llama-server, kiwix-serve and valhalla_service.
   - ✅ Routing data build: `pipeline/build_routing.py`.
   - ⬜ Bundle python-build-standalone on the drive.
   - ⬜ Start launchers: `Start (Mac).command`, `Start (Windows).bat`, `start.sh`.
2. ⬜ **Setup wizard.** Steps:
   1. Bootstrap script (fetch the portable Python and the app into a cache, open the browser).
   2. Explain what the drive is and what gets downloaded.
   3. City: Nominatim lookup, at most 1 request per second, generic User-Agent.
   4. Work out the bbox and country, and pick the smallest Geofabrik extract that covers it.
   5. Language, from the browser and the country.
   6. Choose items, with sizes, plus 32 / 64 / 128 GB presets.
   7. Pick the drive and check free space and file system. Never format it.
   8. Download: `.part` + resume + checksum + rename, progress over SSE, keeps going if the tab is closed.

   Choices are saved to `config.json` on the drive.
   - ✅ Backend helpers (`survival/geo.py`, `catalog.py`, `drives.py`, `net.py`), checked against the live Nominatim, Geofabrik and Kiwix services and this Mac's drive.
   - ⬜ Wizard UI pages and `/api/setup/*` endpoints; the download engine.
3. ⬜ **Generalize the pipeline.** Region, bboxes, language and PBF URL come from `config.json`. Templated assistant prompt (it's SP-specific today). Rename `SaoPauloOffline/` to a generic folder.
4. ⬜ **Home + Services tabs.** Home: emergency numbers, service status, data dates, free space. Services: search, filter, sort by distance, "route here". Services move into SQLite (FTS5).
5. 🚧 **Local emergency numbers.** ✅ Data and module (67 countries; BO and ID marked verify). A per-country table (`app/data/emergency_numbers.json`, `survival/emergency.py`). Shown on Home, in the services PDF and on the cards.
6. ⬜ **Offline map.** PMTiles + MapLibre GL (bundled, with fonts and sprites), Valhalla route lines, service pins, assistant results.
7. ⬜ **Personal vault.** Upload documents, photos and contacts (`.vcf`). Encrypted at rest with a passphrase, unlocked only in the localhost page, never served when Wi-Fi sharing is on.
8. 🚧 **Emergency cards PDF.** ✅ Generator (`python -m survival.cards`); ⬜ form in the app; ⬜ localized country names and notes on the cards. Wallet size (85.6 × 54 mm), duplex. Front: the person's medical info. Back: personal contacts + local numbers (`survival/cards.py`).
9. ⬜ **Bootable Linux.** Guided Ventoy setup; it wipes the drive and has no macOS installer, so it's a manual first step. The wizard detects Ventoy and offers a live ISO.
10. ⬜ **Update tab.** Re-run the `config.json` choices with streamed progress. Stop services first, replace app files via temp file + rename, restart after.
11. ⬜ **Phone page.** Organic Maps, Kiwix, KeePassDX/Strongbox and PocketPal, with QR codes and steps.

Optional later: share on the local Wi-Fi with a PIN (off by default) so phones can use one laptop.

## Known issues
- `resolveLocation` in the UI matches names against `services.json` only. Same-named streets are now tie-broken by distance to the route start or home; a proper fix is SQLite FTS with city ranking (feature 4).
- `valhalla_service` ignores SIGTERM, so it's killed after the 5 s grace period on app exit.
