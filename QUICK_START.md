# Quick start

> **Status (2026-11-29):** setup works end to end, tested on macOS and Windows 11. The bootstrap gets its own Python, and the drive
> gets a portable Python for every platform. See [ROADMAP.md](ROADMAP.md).

## Set up a drive (wizard)

macOS (Apple Silicon) / Linux:

```bash
sh bootstrap.sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File bootstrap.ps1
```

The bootstrap downloads a private Python into `~/.cache/survival-drive` (Windows:
`%LOCALAPPDATA%\survival-drive`), installs pyvalhalla, osmium and reportlab into it, and opens the wizard.
Without a checkout, one line does it all:

```bash
curl -fsSL https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.sh | sh
```

```powershell
irm https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.ps1 | iex
```

With no kit around, the page opens at http://localhost:8765/setup: pick the city, the contents and
the drive, and press Start. Everything goes into `<drive>/SurvivalDrive/`: the start scripts and guides at its top, all the rest in `SurvivalDrive/kit/` (`<kit>` below). To develop the page
without network, use `python3 tools/mock_setup_server.py`, then open http://127.0.0.1:8766/setup.
`SURVIVAL_DEV=1` lets you target a folder on the system disk (for tests).

## Developers: run the app

```bash
python3 -m venv .venv
.venv/bin/pip install pyvalhalla reportlab osmium matplotlib numpy cryptography pytest
```

Build routing data from any OSM extract (a Geofabrik `.osm.pbf`) into a kit folder:

```bash
.venv/bin/python pipeline/build_routing.py region.osm.pbf /path/to/kit/routing
```

Start the app against a kit folder. It starts every program it finds there: AI, library and routes.

```bash
.venv/bin/python app/app.py --root /Volumes/Documentos/SaoPauloOffline
```

Then open http://localhost:8765. Useful flags:
- `--no-start`: only serve the page and the proxy (for mock backends).
- `--no-browser`: don't open a browser tab.
- `--port 8799`: use another port.
- `--model small|medium`: pick the AI model size.

Run the tests:

```bash
.venv/bin/python -m pytest tests -q
```

### Kit folder layout the app understands

```
<kit>/config.json            what the wizard chose (country, lang, place, downloads)
<kit>/maps/services.json      services, places and streets for the assistant
<kit>/routing/valhalla.json   + routing/tiles/  (pipeline/build_routing.py)
<kit>/library/zims/*.zim      + library/readers/<plat>/kiwix-serve
<kit>/ai/models/*.gguf        + small.current / medium.current, ai/engine/<plat>/llama-server
<kit>/logs/                   one log per background program
```

## End users (target experience)

1. **First time, with internet:** run the one-line setup command. A page opens: type your city, pick what to download, plug in the drive, press Start.
2. **Any time after, offline:** plug in the drive, double-click `Start (Mac).command` / `Start (Windows).bat` / `Start (Linux).sh`, and the browser opens with everything. (Linux file managers usually open a `.sh` in a text editor on double-click: right-click → *Run as a Program* / *Run in Terminal*, or run `sh "Start (Linux).sh"` in a terminal from the drive's `SurvivalDrive` folder.)
3. **Every ~6 months, with internet:** open the app and press **Update everything**.
