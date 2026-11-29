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
      {"id": "map-view", "title": "Street map", "desc": "…space is estimated…", "size": 140000000,
       "recommended": true, "required": false, "requires": []},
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
- `map-view` is recommended and included in every preset. Its estimate is
  `max(20, min(800, 115 * (east-west) * (north-south)))` MB for zoom-15 tiles, plus 14 MB
  for installed fonts/icons. Like the routing build size, this is an estimate, not a download length.
  Planning does not run the extractor or download the world map.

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
The saved `bbox` is reused for both the street map and services directory (without padding it again).

### `GET /api/setup/progress`
```json
{"state": "idle|running|done|error|cancelled", "kit": "/Volumes/X/SurvivalDrive",
 "bytes": 0, "total": 0, "speed_bps": 0, "eta_s": null, "started": 1795960000.0,
 "tasks": [{"id": "map-extract", "title": "…", "state": "queued|downloading|verifying|extracting|building|done|skipped|error",
            "bytes": 0, "total": 0, "speed_bps": 0, "error": null}]}
```
- `bytes` and `total` cover downloads only.
- Build steps have `total: null` and use the `building` state.
- Street map installation has independent `map-assets` ("Street map: fonts and icons") and
  `map-view` ("Street map: <place> area") task rows. Extraction output is forwarded to the task
  message and `.setup/setup.log`. A map failure leaves routing and services tasks free to finish;
  the job still reports the map error so it can be retried.

### `POST /api/setup/cancel`
→ `{"ok": true}`. Partial `.part` files are kept, so pressing Start again resumes.

## Street map files and setup tool

Selecting `map-view` installs:

- `maps/map.pmtiles`: Protomaps vector tiles for `region.bbox`, through zoom 15. The latest build is
  the **last** entry of `https://build-metadata.protomaps.dev/builds.json`; its source is
  `https://build.protomaps.com/<key>`. The manifest stores the key (e.g. `20261129.pmtiles`) as
  `map-view.version` and the extracted file's real size. An existing map with the same key is skipped;
  Update extracts again when the newest key changes.
- `maps/map-assets/fonts/<font stack>/<range>.pbf` (including font licenses) and
  `maps/map-assets/sprites/v4/*`: fonts and icons from the SHA-256-pinned `basemaps-assets` tarball
  at commit `028c18f713baecad011301ff7a69acc39bcc2ae7`. Archive filtering retains only `fonts/**`
  and `sprites/v4/**`, strips the enclosing folder, and preserves font stack names with spaces.
  The assets have their own pinned version and manifest entry, so daily tile updates reuse them.

The setup computer downloads the SHA-256-pinned **go-pmtiles v1.31.2** CLI for its own platform
(macOS arm64, Linux x64/arm64 or Windows x64), into
`<setup cache>/tools/pmtiles-1.31.2/<platform>/`. This tool is not installed on the drive. It runs:

```text
pmtiles extract https://build.protomaps.com/<key> <cached-output.pmtiles> --bbox=<w>,<s>,<e>,<n> --maxzoom=15
```

The extract is built in the setup cache, copied to `maps/map.pmtiles.new`, then installed with
`os.replace`, so a failed extraction preserves the previous map. `check()` discounts already installed
map tiles and assets using their manifest versions, independently of the estimated sizes.
The app serves these files at `/data/map.pmtiles` and `/data/map-assets/*`.

## Rules
- Drive writes stay inside `<mount>/SurvivalDrive/`. Setup tools and intermediate build files use
  the setup computer's local cache.
- Downloads go to `<dest>.part` on the drive, resume with HTTP Range, are verified (sha256 / md5 when
  the source publishes one), then renamed into place. A file that's already present and current is
  skipped.
- Archives are extracted with symlinks dereferenced (exFAT has none).
