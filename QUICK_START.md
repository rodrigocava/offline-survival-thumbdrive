# Quick start

> **Status (2026-11-29):** the new Python app runs from a developer checkout against an existing
> drive. The one-command setup wizard and the drive launchers aren't built yet (see
> [ROADMAP.md](ROADMAP.md)). Drives built today still use the scripts in `legacy/`.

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
