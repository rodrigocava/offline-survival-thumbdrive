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
   - ✅ Start launchers written by setup (`Start (Mac).command`, `Start (Windows).bat`, `Start (Linux).sh` (was `start.sh` until 2026-12-05; setup removes the old one)).
2. 🚧 **Setup wizard + downloads.** Contract: [docs/setup-api.md](docs/setup-api.md).
   - ✅ Wizard page `app/ui/setup.html` (EN/PT/ES): welcome → city → contents with sizes and 32/64/128 GB presets → drive check → download progress → done. Served at `/setup`, and at `/` when the app has no kit.
   - ✅ Planner `survival/setup.py` + live sources `survival/sources.py`: Geofabrik extract (md5), Kiwix books and survival manuals (sha256), kiwix-serve and llama.cpp for 4 platforms, Qwen small/medium (sha256), Organic Maps and Kiwix APKs, Linux Mint ISO.
   - ✅ Download engine `survival/downloads.py`: `.part` + Range resume, retries, sha256/md5, safe archive install (no symlinks), manifest-based skip, `replaces` old versions, progress persisted. The job keeps running if the tab is closed.
   - ✅ Build steps: Valhalla tiles for the **whole extract** (built in a local cache, then copied) and a generic `pipeline/services.py` (any country, bbox-filtered, localized categories).
   - ✅ Installs the app, `pipeline/`, launchers and `config.json` on the drive. `/api/update` re-plans from `config.json`.
   - ✅ Tested end to end with Luxembourg into a scratch "drive", then ran the app from that kit: routes in French, services, library, emergency numbers.
   - ✅ Bootstrap: `bootstrap.sh` (macOS arm64, Linux x64/arm64) and `bootstrap.ps1` (Windows x64) fetch a checksum-pinned CPython 3.13 + packages into a user cache and open `/setup`. Tested on this Mac (checkout and app archive) and on Windows 11 pt-BR over SSH (`irm … | iex` from GitHub).
   - ✅ Portable Python on the drive: CPython 3.13 `install_only_stripped` per platform in `runtime/<plat>/`, plus pyvalhalla/osmium/reportlab installed as wheels for each platform with this computer's pip (`--platform --only-binary`). 155–203 MB per platform. Tested: the launcher runs the drive's Python and its valhalla_service.
   - ✅ Contents step is paged: drive size (32/64/128 GB cards, 64 preselected, choice stays highlighted) → Maps → Library → AI → Apps → Linux, each with Back/Next. A sticky space bar on top shows the total vs the drive's usable space (red when over). Book editions (with images / without / short / none) are one choice per book.
   - ✅ Opt-in **Erase drive** on the drive step: lists what's on the drive and requires typing its name. Removable drives only, never the system disk. macOS uses `diskutil eraseDisk ExFAT <NAME> MBR`; Windows uses `Format-Volume` elevated through UAC (untested on a real USB stick); Linux shows instructions.
   - ✅ Dry-run on the real Sudeste extract (864 MB) on this Mac: routing 65 s / 11.3 GB RAM with 12 threads (102 s / 3.8 GB with 2), services 168 s / 2.9 GB, tiles 1.2 GB. Build threads are now capped by RAM.
   - ✅ Published at https://github.com/rodrigocava/offline-survival-thumbdrive. The one-liner (`curl -fsSL …/main/bootstrap.sh | sh`) was tested from GitHub on this Mac.
   - ✅ Update fetches the newest app code: the `main` commit SHA (GitHub API) → archive → `.app-source/` → `app/` + `pipeline/`, with `app/VERSION` holding the SHA. Skipped when unchanged; a restart notice appears afterwards. Tested from a kit on this Mac and on Windows: replacing `app\` under the running Python works; full restart → Update → restart → Update cycle clean.
   - ✅ **Windows end to end** (GameDeck, Windows 11 pt-BR): one-liner, wizard install with all four Python runtimes prepared on Windows, `Start (Windows).bat`, library + routing (French directions) + services + emergency numbers, Update.
   - ⬜ Not yet run as a full real-size install (São Paulo, 27 GB) onto a real drive.
3. ⬜ **Generalize the pipeline.** Region, bboxes, language and PBF URL come from `config.json`. Templated assistant prompt (it's SP-specific today). Rename `SaoPauloOffline/` to a generic folder.
0. ✅ **Tidy drive (2026-12-05):** `SurvivalDrive/` shows only the start scripts and guides; everything else lives in `SurvivalDrive/kit/`. Old drives are moved on the next start (renames, instant).
0. ✅ **Restart (2026-12-05):** ⚙ menu in the header (language, Restart, Stop; Stop exits 0 so the start scripts end), ⟳ Restart (whole app; start scripts loop on exit code 75, else re-exec), Try again per program in the startup bar, cross-site POSTs refused.
0. ✅ **App shell (2026-11-29):** left menu / bottom bar with Home, Directions, Services, Library, Assistant, Emergency cards, Vault, Tips and Drive ([docs/app-shell.md](docs/app-shell.md)). Chat is one page among several, and nothing is São Paulo-specific anymore. A **Starting up** panel under the header shows each background program loading from the stick, with an estimate that learns this drive's real start times.
4. ✅ **Home + Services tabs.** Done in the app shell (Services read services.json client-side; SQLite later if needed). Home: emergency numbers, service status, data dates, free space. Services: search, filter, sort by distance, "route here". Services move into SQLite (FTS5).
5. 🚧 **Local emergency numbers.** ✅ Data and module (67 countries; BO and ID marked verify). A per-country table (`app/data/emergency_numbers.json`, `survival/emergency.py`). Shown on Home, in the services PDF and on the cards.
6. ✅ **Offline map (2026-11-29).** Street map for the area (Protomaps daily build cut with `pmtiles extract`, z15, ~130 MB for São Paulo + 25 km) + MapLibre GL 6 vendored in `app/ui/vendor/`, fonts and icons from basemaps-assets. Directions page: route line with A/B, service dots with popups and "Route here", click the map for "from/to here", light/dark, labels in the UI language. Still to do: show assistant answers and Services results on the map.
7. ✅ **Personal vault.** `survival/vault.py`: scrypt + AES-256-GCM in 4 MiB chunks, auto-lock after 15 min, loopback only, vCard import. Page: `pages/vault.js`. Upload documents, photos and contacts (`.vcf`). Encrypted at rest with a passphrase, unlocked only in the localhost page, never served when Wi-Fi sharing is on. ✅ Folders (nested, move, rename; deleting one moves its contents up) and a file list with search across folders, bulk move/delete and drag-and-drop (2026-12-05). ✅ **2FA backup** (2026-12-05): `survival/otp.py` (TOTP/HOTP, otpauth:// links, Google Authenticator transfer QR), live codes, import from text/file/QR image/camera, per-account QR to move to a new phone, export all. ✅ Contacts: Apple Contacts archives (`.abbu`, `survival/abbu.py`: SQLite + its WAL read in memory), drag-and-drop, filter, remove, re-imports skip duplicates (2026-12-05).
8. ✅ **Emergency cards PDF.** Form page with live preview, save/load via the vault, contacts from the vault. ✅ Generator (`python -m survival.cards`); ⬜ form in the app; ⬜ localized country names and notes on the cards. Wallet size (85.6 × 54 mm), duplex. Front: the person's medical info. Back: personal contacts + local numbers (`survival/cards.py`).
9. 🚧 **Bootable Linux without Ventoy.** "Erase and make bootable" (drive step) creates an MBR layout: exFAT kit first, then a 5 GB FAT32 `LINUXBOOT` partition. When Linux Mint is selected, setup unpacks the ISO onto it (`EFI/BOOT/BOOTX64.EFI` → UEFI boot, Secure Boot via Mint's signed shim). Works the same from macOS, Windows and Linux; no Ventoy and no VM needed.
   - ✅ macOS partitioning, detection and unpacking (tested on a real 64 GB stick).
   - ⬜ Real boot test on a PC (GameDeck: boot menu → USB).
   - ⬜ Windows partitioning on a real USB stick (needs a spare stick in GameDeck).
   - ✅ Ventoy drives are recognized (`VTOYEFI` partition); the ISO just goes on the data partition.
10. 🚧 **Update.** ✅ "⟳ Update" button in the app header (confirm → `/setup` shows progress); ✅ `POST /api/update` (stops services, re-plans from `config.json`, skips current files, rebuilds, restarts after – tested from a kit on its bundled Python); ⬜ restart the app automatically after an app-code update. Re-run the `config.json` choices with streamed progress. Stop services first, replace app files via temp file + rename, restart after.
11. ✅ **Tips + paper kit (2026-12-05)** (replaces the planned Phone page). `app/data/guides.json` (EN/PT/ES): 14 quick emergency guides (call for help, CPR, bleeding, choking, burns, recovery position, heat, safe water, power outage, flood, landslide, fire, earthquake, gas leak), 9 preparation checklists (water, food, go-bag, home kit, first aid, documents, power and light, family plan, special needs) and 7 tips (phone apps, battery, printing, radio, drive upkeep, vault backup, drills). Page `pages/tips.js`; **Print the paper kit** (`survival/printkit.py`): one PDF with emergency numbers, nearest services to home, vault contacts with a Relation, a family plan to fill in, and the guides/lists/tips.
    - ⬜ Phone apps with QR codes (Organic Maps, Kiwix, KeePassDX/Strongbox, PocketPal): untested, only a tip for now.

Optional later: share on the local Wi-Fi with a PIN (off by default) so phones can use one laptop.

## Known issues
- **Unsupported content:** the assistant page (`index.html`) still has a São Paulo title and system prompt (feature 3), and the wizard's item titles come only in English.
- **Big extracts:** routing covers the whole Geofabrik extract (Sudeste → 1.2 GB tiles, 1,546 files). Measured; see the dry-run above. Country-size extracts (e.g. all of Germany) are not measured yet.
- **No full-text search:** the zimgit manuals have no full-text index, so `search_library` finds nothing in them (title search only).
- **Kiwix readers and Kiwix Android APK have no published checksum;** they're verified by size only.
- `resolveLocation` in the UI matches names against `services.json` only. Same-named streets are now tie-broken by distance to the route start or home; a proper fix is SQLite FTS with city ranking (feature 4).
- `valhalla_service` ignores SIGTERM, so it's killed after the 5 s grace period on app exit.
