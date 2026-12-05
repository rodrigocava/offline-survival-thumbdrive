# Deploy

How code gets from this repo onto a drive. Update this file whenever the process changes.

## Today: legacy drives (São Paulo)

The drive at `/Volumes/Documentos/SaoPauloOffline` is built by the shell scripts in `legacy/`.
Run them from the repo on a Mac, with internet:

```bash
legacy/setup-offline-maps.sh /Volumes/Documentos        # maps, services.json, GraphHopper (legacy)
```

The Java hub's `.jar` isn't in git, so build it first:

```bash
cd legacy/assistant && javac --release 21 -d out src/Assistant.java && jar cfe assistant.jar Assistant -C out . && cd ../..
```

```bash
legacy/setup-library.sh /Volumes/Documentos --with-assistant   # Kiwix, apps, AI engine + models, Java hub
```

The scripts copy themselves to `SaoPauloOffline/tools/`, so the drive can update itself with
`Update everything (Mac).command`. The legacy hub (`legacy/assistant/`) keeps its own frozen copy of
the UI so it keeps working.

## Adding Valhalla routing to an existing drive (manual, for testing)

```bash
.venv/bin/python pipeline/build_routing.py ~/.cache/sp-offline/sao-paulo-region.osm.pbf /Volumes/Documentos/SaoPauloOffline/routing
```

This writes `routing/valhalla.json` and `routing/tiles/` next to the GraphHopper files; they don't
conflict. Then run the new app from this repo with `--root /Volumes/Documentos/SaoPauloOffline`
(see QUICK_START.md). A drive set up by the wizard runs on its own bundled Python instead.

## Publishing the one-liner

The repo is public at https://github.com/rodrigocava/offline-survival-thumbdrive. The bootstrap scripts
download the app from `main` (`archive/refs/heads/main.tar.gz`), so **whatever is on `main` is what new
users get**, and every drive's **Update** button installs it too: run the tests before pushing.
- macOS/Linux: `curl -fsSL https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.sh | sh`
- Windows: `irm https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.ps1 | iex`
- `SURVIVAL_APP_URL` overrides the archive, e.g. a tagged release `archive/refs/tags/vYYYY.MM.DD.tar.gz`.
4. Bumping the bootstrap's Python: update `PBS_TAG`, `PY_VERSION` and the four sha256 values. Take them
   from the GitHub release assets' `digest` field. The drive's runtimes are resolved live (newest 3.13
   build) by `survival/sources.py`.

## The new app on a drive

```
<drive>/SurvivalDrive/
  Start (Mac).command · Start (Windows).bat · Start (Linux).sh   → cd kit; runtime/<plat>/python app/app.py
  README.md · QUICK_START.md · AGENTS.md
  kit/                     everything else, in one folder
    config.json
    app/                   copy of this repo's app/ (survival package, ui, data)
    runtime/<plat>/        CPython 3.13 (python-build-standalone) + pyvalhalla, osmium, reportlab
    maps/ routing/ library/ ai/ apps/ vault/ logs/ linux/ .setup/
```

Drives set up before Dec 2026 had `kit/`'s contents at the top of `SurvivalDrive/`. The start scripts
(and setup, when run from a computer) move them into `kit/`: renames on the same drive, so instant.
Only the app's own folders move; anything else a person put there stays.

```
```

Release steps:
1. `.venv/bin/python -m pytest tests -q` and `shellcheck -S warning legacy/*.sh` must pass.
2. Tag `vYYYY.MM.DD` and zip `app/` + `pipeline/` as the self-update archive (`SCRIPTS_URL` in `tools/self-update.conf` today).
3. The Update tab downloads the zip, stops services, swaps `app/` via a temp folder + rename, and restarts.

## Checks before handing a drive to someone
- [ ] Plug it into a computer with **Wi-Fi off** and start the app: AI ready, library ready, routes ready.
- [ ] Ask the assistant for a walking route and the nearest hospital.
- [ ] Open a library article.
- [ ] Print one emergency card sheet and check the duplex alignment.
- [ ] No personal files in any folder the app serves (`app/ui`, `maps/`).
