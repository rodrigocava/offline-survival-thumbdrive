# SaoPauloOffline – emergency USB drive for São Paulo

Offline "survival" thumb drive (64 GB, exFAT): PDF maps, offline routing, emergency services
directory, offline library (Kiwix), 2FA backup (KeePassXC) and a local AI assistant.
Everything must work with **no internet**, from the drive, on Mac (Apple Silicon; Intel Macs
use the bootable Linux), Windows and Linux. The sections below describe today's SP-only scripts; the
roadmap at the end turns them into a generic app. Updates (internet) run every ~6 months from a Mac.

## Layout

Repo (this folder, copied to `SaoPauloOffline/tools/` on the drive):

| File | Role |
|---|---|
| `setup-offline-maps.sh` | Geofabrik Sudeste PBF → osmium cut of Greater SP → PDFs, services directory + `services.json`, GraphHopper graph, portable Temurin JREs. Work dir `~/.cache/sp-offline`, results copied to the drive. `--update`, `--no-pdf`, `--no-routing`. |
| `render_map.py` | Vector PDF maps (matplotlib). `map_frame()` / `grid_ref()` are shared with `poi_directory.py` – grid refs must match the printed maps. |
| `poi_directory.py` | Services directory PDF (reportlab) + `--json` data file (services, bairros/stations, streets) for the assistant. |
| `setup-library.sh` | Kiwix .zim files (runtime discovery of latest names), kiwix-serve per OS, KeePassXC, Organic Maps APK, and `--with-assistant` (llama.cpp engines, Qwen GGUF models, hub, launchers). `--update`, `--list`, `--profile`, `--models`. |
| `update-all.sh` | Optional self-update from `tools/self-update.conf` (`SCRIPTS_URL=` zip), then maps + library updates. |
| `assistant/src/Assistant.java` | The hub: JDK-only (HttpServer + HttpClient), `javac --release 21`. Serves `ai/ui` on :8765, proxies `/llm` → llama-server :8081, `/kiwix` → :8090, `/gh` → :8989, `/data/services.json`; starts/stops those processes; `/api/status`, `/api/model`. Runs on the drive's `routing/jre`. |
| `assistant/ui/index.html` | Single-file assistant page (vanilla JS): PT/EN, quick prompts, settings in localStorage, prompt-based tool loop (`<tool>{json}</tool>`, stop sequence `</tool>`), tools: find_places, route, search_library, read_article. |
| `assistant/resolve.py` | Parses GitHub/HF JSON (stdin) to pick llama.cpp assets and the newest `unsloth/Qwen<ver>-<n>B-GGUF` Q4_K_M. |
| `ga2keepass.py` | Google Authenticator export QR → KeePassXC CSV (stdlib + optional OpenCV). |

Drive (`SaoPauloOffline/`): `maps/` (PDFs + services.json) · `routing/` (GraphHopper jar, config, graph-cache, `jre/<plat>`) · `library/` (`zims/`, `readers/<plat>/kiwix-serve`) · `ai/` (`engine/<plat>/llama-server`, `models/*.gguf` + `small.current`/`medium.current`, `ui/`, `assistant.jar`, `logs/`) · `apps/` · `tools/` · launchers `*.command` / `*.bat`.

## Hard-won constraints – keep these
- Drive is exFAT: **no symlinks** (always `cp -RL`), files > 4 GB only if not FAT32 (scripts detect FAT32 and skip).
- macOS: `.command` files need right-click → Open the first time; curl downloads carry no quarantine.
- Shell: `set -euo pipefail`; any `$(…)` pipeline that may legitimately match nothing needs `|| true`; guard every `rm -rf` with `${VAR:?}`; pass negative bboxes as `--bbox="$X"` (argparse reads `-46…` as a flag).
- Kiwix multi-book search only works within one language (`books.filter.lang=eng|por`), and kiwix-serve sends **no CORS headers** → always go through the hub proxy.
- GraphHopper 11 requires `import.osm.ignored_highways` in config (empty for foot/bike).
- llama-server: `-m -c --host --port --jinja`, `-ngl 99` on Apple Silicon; disable Qwen thinking per request with `chat_template_kwargs: {"enable_thinking": false}`; reasoning arrives in `reasoning_content` (ignored).
- pyvalhalla wheels are `cp312-abi3` (any Python ≥ 3.12); no Intel-Mac wheel; arm64 Mac wheel needs
  macOS 15+. Its pip entry points (`valhalla_build_tiles` etc.) fail unless on `PATH` → call the
  binaries in `site-packages/valhalla/bin/` directly. Build config with `valhalla_build_config`.
- Keep every piece runnable **without** the hub (separate start scripts, PDFs). Sensitive files (documents, `2fa.kdbx`) are never served over HTTP.

## Testing
- No real OSM data needed for most work: `test/make_sample.py`-style synthetic PBF (pyosmium SimpleWriter) exercises renderer, directory and JSON.
- Mock backends (Python http.server) for llama SSE, kiwix search XML and GraphHopper `/route`; run the hub with `--root <dir> --no-start`, drive the UI with puppeteer-core + Chrome.
- On this Mac you can now also test for real: actual llama-server + Qwen models, kiwix-serve and GraphHopper from the drive.
- Lint: `shellcheck -S warning *.sh`, `python -m py_compile`, rebuild the jar after Java changes:
  `javac --release 21 -d out assistant/src/Assistant.java && jar cfe assistant/assistant.jar Assistant -C out .`

## Roadmap: one localhost app for any location (approved 2026-11-29)
Goal: anyone runs one command, a page at http://localhost:8765 explains the drive, asks for their
city, and downloads everything onto the drive; afterwards: plug in → click the launcher → browser.

Decisions:
- **Python replaces Java.** The hub becomes `app.py` (stdlib only at runtime: `http.server`,
  `sqlite3`, `urllib`, `subprocess`) + vanilla JS + SQLite, on a portable Python ≥ 3.12
  (python-build-standalone) per platform under `runtime/<plat>/`. Port `Assistant.java` (394 lines);
  keep `index.html`. Build-time libs (pyosmium, matplotlib, reportlab, pyvalhalla) are installed into
  the bundled Python during setup/update (online).
- **Valhalla replaces GraphHopper** (tested: SP extract → 157 MB tiles in 13 s, 1.6 GB RAM; routes
  in 3–75 ms, pt-BR directions). Run `valhalla_service` as its own process like llama-server.
- **Platforms:** Apple Silicon Mac (macOS 15+), Windows x64, Linux x64/arm64. **No Intel Mac** –
  those users boot the drive's Linux instead.
- **Map tiles without Java:** extract a bbox from the Protomaps planet build with the `pmtiles` CLI
  (single Go binary per platform) instead of planetiler.

Features:
1. **Setup wizard** – bootstrap `start.command` / `start.bat` / `start.sh` (fetch portable Python +
   app into a cache, open browser). Steps: explain → city (Nominatim, 1 req/s, generic User-Agent) →
   bbox + country + smallest covering Geofabrik extract (`index-v1.json`) → language (browser +
   country) → choose items with sizes (Kiwix catalog, HF, HEAD) and 32/64/128 GB presets → pick drive,
   check free space + FS (never format) → download (`.part` + resume + checksum + rename, progress
   over SSE, survives closing the tab). Choices saved to `config.json` on the drive.
2. **Generalize the pipeline** – no SP hardcoding: region, bboxes, language and PBF URL come from
   `config.json`. Rename `SaoPauloOffline/` to a generic folder.
3. **Home + Services** – Home tab (emergency numbers, service status, data dates, free space),
   Services tab (search/filter/sort by distance, "route here"), services in SQLite (FTS5) instead of
   `services.json`. Keep separate start scripts as fallbacks.
4. **Local emergency numbers** – per-country table shipped with the app (police / ambulance / fire /
   civil defence / disaster SMS lines), chosen from the wizard's country; shown on Home, in the
   services PDF and on the emergency cards.
5. **Offline map** – PMTiles served with HTTP range support, MapLibre GL (bundled + fonts/sprites),
   Valhalla routes, service pins, assistant results.
6. **Personal vault** – upload documents, photos and contacts (`.vcf` from iPhone / Google Contacts)
   through the localhost page. Encrypted at rest with a passphrase (lost drive = exposed IDs);
   decrypted only in the localhost page, never served when Wi-Fi sharing is on. `2fa.kdbx` stays in
   KeePassXC.
7. **Emergency cards PDF** – reportlab, wallet size (85.6 × 54 mm), several per A4 with crop marks,
   duplex: front = person's info (name, blood type, allergies, medication, conditions, address),
   back = personal emergency contacts (from the vault) + local emergency numbers. One per family
   member; generated locally only.
8. **Bootable Linux** – Ventoy-based (data partition stays exFAT, ISOs are just files). Ventoy install
   wipes the drive and has no macOS installer, so it's a guided manual first step; the wizard detects a
   Ventoy drive and offers a live ISO download. The app's Linux build then runs from the live session.
9. **Update tab** – re-run the saved `config.json` choices with streamed progress; stop services
   first, replace app files via temp file + rename, restart after.
10. **Phone page** – Organic Maps, Kiwix, KeePassDX/Strongbox, PocketPal, with QR codes and steps.
Optional later: share on the local Wi-Fi with a PIN (off by default) so phones can use one laptop.
