# Setup wizard – API contract

The wizard page (`app/ui/setup.html`) talks to the app (`app/survival/server.py`) with these JSON
endpoints. During setup the app runs from the repo or bootstrap cache, **not** from the drive; the
drive is only the download target. All sizes are bytes. All requests and responses are JSON.

## Endpoints

### `GET /setup`
Serves `setup.html`. `/` also serves it when the app has no kit folder yet.

### `GET /api/setup/geocode?q=<text>&lang=<2-letter>`
```json
{"results": [{"display_name": "São Paulo, Região Sudeste, Brasil", "lat": -23.55, "lon": -46.63,
              "bbox": [-46.83, -24.01, -46.37, -23.36], "country_code": "BR", "kind": "municipality"}]}
```

### `POST /api/setup/plan`
Request: `{"place": <one geocode result>, "lang": "pt"}`. `lang` is optional; it defaults to the
browser's `Accept-Language` matched against the country's languages.
```json
{"country": "BR", "lang": "pt", "languages": ["pt", "en"],
 "region": {"bbox": [w, s, e, n], "width_km": 85, "height_km": 122, "extract": "Sudeste"},
 "groups": [
   {"id": "maps", "title": "Maps & routes", "items": [
      {"id": "map-extract", "title": "OpenStreetMap data – Sudeste", "desc": "…", "size": 864000000,
       "recommended": true, "required": false, "requires": []},
      {"id": "routing", "title": "Offline directions (walk, bike, car)", "size": 950000000,
       "recommended": true, "requires": ["map-extract"]},
      {"id": "services", "title": "Hospitals, pharmacies, shelters… directory", "size": 15000000,
       "recommended": true, "requires": ["map-extract"]}]},
   {"id": "library", "title": "Offline library", "items": ["…one per Kiwix book…"]},
   {"id": "ai", "title": "AI assistant", "items": ["engine (all platforms)", "model-small", "model-medium"]},
   {"id": "apps", "title": "Apps", "items": ["library readers (all platforms)", "organic maps apk"]},
   {"id": "linux", "title": "Bootable Linux (Ventoy drives only)", "items": ["…"]}],
 "base": {"id": "app", "title": "The app itself + emergency numbers", "size": 60000000},
 "presets": {"32": ["ids…"], "64": ["ids…"], "128": ["ids…"]}}
```
- An item's `size` may be `null` if it's unknown.
- `requires` lists item ids that must also be selected; the page selects them automatically.
- `base` is always installed.

### `GET /api/setup/drives`
```json
{"drives": [{"mount": "/Volumes/X", "label": "X", "fs": "exfat", "total": 0, "free": 0,
             "removable": true, "fat32": false}]}
```

### `POST /api/setup/check`
Request: `{"mount": "/Volumes/X", "items": ["map-extract", …]}`
```json
{"ok": true, "need": 1234, "free": 5678, "kit": "/Volumes/X/SurvivalDrive", "issues": ["…"],
 "existing": true}
```
`existing` is true when the drive already has a kit with a `config.json`, which makes this an update.

### `POST /api/setup/start`
Request: `{"mount": "/Volumes/X", "items": [...], "place": {...}, "lang": "pt"}` → `{"ok": true}`.
- Saves `config.json` on the drive and starts the job in the background.
- Closing the tab doesn't stop the job.
- Answers 409 if a job is already running.

### `POST /api/update`
No request body. Re-plans from the kit's `config.json` with the newest versions and starts the job.

### `GET /api/setup/progress`
```json
{"state": "idle|running|done|error|cancelled", "kit": "/Volumes/X/SurvivalDrive",
 "bytes": 0, "total": 0, "speed_bps": 0, "eta_s": null, "started": 1795960000.0,
 "tasks": [{"id": "map-extract", "title": "…", "state": "queued|downloading|verifying|extracting|building|done|skipped|error",
            "bytes": 0, "total": 0, "speed_bps": 0, "error": null}]}
```
- `bytes` and `total` cover downloads only.
- Build steps have `total: null` and use the `building` state.

### `POST /api/setup/cancel`
→ `{"ok": true}`. Partial `.part` files are kept, so pressing Start again resumes.

## Rules
- Nothing outside `<mount>/SurvivalDrive/` is ever written or deleted.
- Downloads go to `<dest>.part` on the drive, resume with HTTP Range, are verified (sha256 / md5 when
  the source publishes one), then renamed into place. A file that's already present and current is
  skipped.
- Archives are extracted with symlinks dereferenced (exFAT has none).
