# Survival drive – offline emergency USB kit

An offline "survival" thumb drive: maps, offline routing, an emergency services directory, an offline
library (Kiwix), a 2FA backup (KeePassXC), a local AI assistant, and soon a personal vault and
emergency cards. Everything must work with **no internet**, from the drive, on Apple Silicon Macs,
Windows and Linux (Intel Macs boot the drive's Linux). It started as a São Paulo-only kit
(`legacy/`) and is becoming a generic app anyone can set up for their own city.

**Read first:** [ROADMAP.md](ROADMAP.md) (decisions, features, status) · [LEARNINGS.md](LEARNINGS.md)
(why things are the way they are) · [QUICK_START.md](QUICK_START.md) (run it) · [DEPLOY.md](DEPLOY.md)
(get it onto a drive). When you learn something non-obvious, add it to LEARNINGS.md. When a feature
moves, update ROADMAP.md.

## Layout

| Path | Role |
|---|---|
| `app/app.py` | Entry point: `python app/app.py --root <kit>` → http://localhost:8765 |
| `app/survival/server.py` | Stdlib `ThreadingHTTPServer`: static UI (Range support), proxies `/llm` `/kiwix` `/valhalla`, `/api/status` `/api/model` `/api/route` `/api/emergency` `/api/restart` `/api/stop` `/api/service/restart`, `/data/services.json`. POSTs from other websites are refused (Origin / Sec-Fetch-Site). |
| `app/survival/services.py` | Starts and stops kiwix-serve :8090, llama-server :8081 and valhalla_service :8002; model state |
| `app/survival/routing.py` | Valhalla config (relative paths), tile build, `/route` → simple steps + shape |
| `app/survival/platform_info.py` | Platform name, RAM, kit `Layout`, where the valhalla binaries are |
| `app/survival/config.py` | `config.json` on the drive (wizard choices), atomic writes |
| `app/survival/{emergency,cards}.py` + `app/data/emergency_numbers.json` | Local emergency numbers and the emergency cards PDF |
| `app/data/guides.json` · `app/survival/printkit.py` · `app/ui/pages/{tips,printkit}.js` | Tips page content (guides, checklists, upkeep tips, EN/PT/ES) and the printed paper kit PDF built from it (`POST /api/printkit`) |
| `app/survival/{net,geo,catalog,drives}.py` | Wizard backend: Nominatim, Geofabrik extract choice, languages, Kiwix catalog, drive detection |
| `app/survival/setup.py` · `sources.py` · `downloads.py` | Wizard/Update: plan + presets, live download sources, download engine (resume, checksums, archives, manifest) – API in `docs/setup-api.md` |
| `app/survival/vault.py` · `api_vault.py` · `otp.py` · `abbu.py` | Encrypted vault (files in folders, contacts, 2FA), its `/api/vault/*` API, TOTP/HOTP + otpauth import, Apple Contacts archive reader |
| `app/survival/erase.py` | Opt-in "Erase and format", optionally bootable: exFAT kit partition first plus a 5 GB FAT32 `LINUXBOOT` holding the unpacked Linux Mint ISO (UEFI boot). Also detects boot partitions and unpacks the ISO. macOS `diskutil`, Windows Storage cmdlets via UAC, Linux: instructions only. |
| `app/ui/vendor/` | Vendored MapLibre GL 6.20 (`maplibre-gl.mjs` + worker + css), `pmtiles.js` (classic script → global `pmtiles`), Protomaps `basemaps.mjs`, with their BSD licenses. `qrcode.js` (qrcode-generator, MIT) and `jsQR.js` (Apache-2.0) for the vault's 2FA QR codes, loaded as classic scripts on demand. Map page: `app/ui/pages/map.js` + `map-view.js` (see docs/app-shell.md). |
| `app/ui/setup.html` | Setup wizard page (EN/PT/ES) at `/setup`; `tools/mock_setup_server.py` serves it with canned data |
| `pipeline/services.py` | Generic services.json builder (any country, bbox-filtered) |
| `app/survival/diagnostics.py` · `AGENTS.md` | Diagnostics text (`/diagnostics`, `app.py status`, Copy diagnostics / 🩺 buttons) and the guide for AI agents helping a person. Keep AGENTS.md's problem table in sync with new failure modes. |
| `bootstrap.sh` · `bootstrap.ps1` | One-liner setup: checksum-pinned CPython 3.13 + packages in a user cache, then `/setup` |
| `app/ui/index.html` | Single-file assistant page (vanilla JS, PT/EN, prompt-based tool loop with `<tool>{json}</tool>`) |
| `pipeline/build_routing.py` | PBF → `routing/valhalla.json` + `routing/tiles/` |
| `legacy/` | The SP-only shell scripts, Java hub and PDF renderers that build today's drives. They keep their own frozen UI copy. `render_map.py` / `poi_directory.py` move to `pipeline/` during the generalize step. |
| `tests/` | pytest; `conftest.py` puts `app/` on `sys.path` |

## Rules – keep these
- **Drive layout:** `SurvivalDrive/` = three `Start (…)` scripts + README/QUICK_START/AGENTS; everything else in `SurvivalDrive/kit/` (`Layout.root`, `setup.kit_for(mount)`, `DATA_NAME`). Old drives are moved in by the start scripts / `setup.migrate_layout`; only names in `OLD_TOP` move.
- **Drive is exFAT:** no symlinks (`cp -RL`), no files > 4 GB on FAT32, mount point varies, so use **relative paths** on the drive.
- **Runtime code is stdlib-only Python ≥ 3.12**, plus what's bundled in the drive's Python (pyvalhalla, reportlab, cryptography). No frameworks.
- **Call the valhalla binaries in `site-packages/valhalla/bin/` directly.** The pip entry points are broken.
- **Kiwix sends no CORS headers,** so always go through the app proxy. Multi-book search works within one language only.
- **llama-server:** turn off Qwen thinking per request with `chat_template_kwargs: {"enable_thinking": false}`.
- **Restart = exit code 75; Stop (⚙ menu, `/api/stop`) = exit 0.** The start scripts (`setup.write_launchers`) loop on it with `SURVIVAL_LOOP=1`; without them `app.py` re-execs itself (Windows: new process). Keep the loop if you touch the launchers.
- **Bind everything to 127.0.0.1.** Private files (vault, `2fa.kdbx`, documents) are never served over HTTP.
- **Keep every piece runnable without the app** (separate start scripts, PDFs).
- **Shell:** `set -euo pipefail`, `|| true` on pipelines that may match nothing, `${VAR:?}` before `rm -rf`, `--bbox="$X"` for negative numbers.
- **Never format a drive without explicit consent:** only the wizard's opt-in Erase (`survival/erase.py`), and only for removable/external drives that aren't the system disk, after the person types the drive's name. **Never write outside the kit folder** (people keep personal files on the same drive). The one exception is the `LINUXBOOT` partition *we* created, recognized by its `.survival-boot` marker file.

## Testing
- Dev env: `.venv` (see QUICK_START.md). `.venv/bin/python -m pytest tests -q`.
- Real end-to-end on this Mac: `app/app.py --root <kit>`, with the drive's `ai/` and `library/` symlinked into a scratch kit plus a Valhalla build of `~/.cache/sp-offline/sao-paulo-region.osm.pbf`. Drive the UI in the browser pane.
- Mock backends (Python http.server) for llama SSE and kiwix search XML with `--no-start`.
- Lint: `shellcheck -S warning legacy/*.sh`, `python -m py_compile`.
- Parallel work: codex agents via `codex exec -s workspace-write` (no network in its sandbox; see LEARNINGS.md).
