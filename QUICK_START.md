# Quick start

> **Status (2026-11-29):** the setup wizard works from a developer checkout: it downloads
> everything onto a drive and installs the app and launchers. The bootstrap one-liner and the bundled
> Python aren't built yet, so the drive's launchers use the computer's `python3` (≥ 3.12, with
> pyvalhalla, pyosmium and reportlab installed) for now. See [ROADMAP.md](ROADMAP.md).

## Set up a drive (wizard)

```bash
.venv/bin/python app/app.py
```

With no kit around, the page opens at http://localhost:8765/setup: pick the city, the contents and
the drive, and press Start. Everything goes into `<drive>/SurvivalDrive/`. To develop the page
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
2. **Any time after, offline:** plug in the drive, double-click `Start (Mac).command` / `Start (Windows).bat` / `start.sh`, and the browser opens with everything.
3. **Every ~6 months, with internet:** open the app and press **Update everything**.
