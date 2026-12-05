# App shell – contract between the pages

The kit's app (`/`, served from `app/ui/`) is a single-page app with a menu. **Chat is one page among
several.** Everything works offline, is vanilla JS (ES modules, no build step, no CDN), and reads the
drive's settings, so nothing is São Paulo-specific. UI languages: English, Portuguese and Spanish.

## Files

| Path | Owner | Role |
|---|---|---|
| `app/ui/index.html` | shell | Layout: left menu (desktop) / bottom bar (≤ 700 px), header status pills, `<main id="page">`. Loads `app.js`. |
| `app/ui/app.js` | shell | Router (`#/home`, `#/map`, …), i18n, shared helpers (`ctx` below), page loading via `import()` |
| `app/ui/style.css` | shell | Design tokens (light + dark), components shared by all pages |
| `app/ui/pages/<id>.js` | per page | `export default { id, icon, title: {en,pt,es}, async render(el, ctx), destroy?(), update?(params), wide? }`. `update` lets a page handle its own hash changes (Back/Forward) without a re-render; `wide: true` drops the 1120 px content limit. |

## Menu (in this order)

| id | Page | Owner |
|---|---|---|
| `home` | Emergency numbers, status, quick actions | shell |
| `map` | Offline street map (PMTiles), services, and directions A→B (walk/bike/car), turn-by-turn. | shell |
| `services` | Search/filter hospitals, pharmacies… by distance; "Route here" | shell |
| `library` | Full width. Left menu in tiers: all books + search → a book's own menu (Wikipedia: its main-page topics and the article's outline; zimgit collections: their document list) + search in that book. Articles render in the app itself (`library-reader.js` sanitizes kiwix HTML); zimgit main pages and PDFs use a frame on kiwix's origin. `#/library?book=<id>&a=<path>` is every page's address. | shell |
| `assistant` | The existing chat (moved from the old index.html, same tools) | shell |
| `cards` | Emergency cards form → PDF | cards agent |
| `vault` | Encrypted files in folders (list view), 2FA codes, contacts. Wide. QR: vendored `qrcode.js` / `jsQR.js`, loaded on demand | vault agent |
| `tips` | Quick emergency guides, preparation checklists (ticks saved in the browser), keeping the kit working; all from `/data/guides.json` (`app/data/guides.json`). Wide. `#/tips?s=<section>` or `?g=now\|prepare\|keep`. "Print the paper kit" (`printkit.js`, also on Home) → `POST /api/printkit` | shell |
| `drive` | Update, diagnostics, storage, versions | shell |

## `ctx`, passed to every page's `render`

```js
ctx = {
  lang,                 // 'en' | 'pt' | 'es' (UI language, saved in localStorage)
  t(dict),              // pick a string from {en, pt, es}
  api(path, body?),     // fetch JSON (POST when body given); throws Error(message) on HTTP errors
  status(),             // cached GET /api/status (config: country, lang, place, bbox…; services up/down)
  data(),               // cached GET /data/services.json (services, places, streets) – may be absent
  go(hash),             // navigate, e.g. go('#/map?to=-23.55,-46.63&label=Hospital X')
  params,               // URLSearchParams of the current hash
  home(),               // the person's saved "home" location {lat, lon, label} or null (localStorage)
  resolvePlace(text),   // name/street/coords → {lat, lon, label} using data() (same logic the chat used)
  km(a, b),             // distance in km
  toast(text),          // small notice
}
```

## Server endpoints a page may use (all already exist unless marked)

`/api/status` (includes `startup: {library|routes|ai: {state: starting|ready|failed, elapsed, expected, measured}}`, which drives the shell's **Starting up** panel; `measured` = the estimate is this drive's last real start time from `logs/startup.json`) · `/api/route?from=lat,lon&to=lat,lon&mode=foot|bike|car&lang=` · `/api/emergency` ·
`/data/services.json` · `/kiwix/*` (search: `/kiwix/search?pattern=&books.filter.lang=`, suggest,
article HTML) · `/llm/*` · `/api/update` · `/diagnostics` · **new:** `/api/cards` (cards agent),
`/api/vault/*` (vault agent), `/data/guides.json`, `POST /api/printkit {lang, paper, parts, home}` → PDF (`survival/printkit.py`).

New server endpoints live in their own module with
`def handle(handler, path: str, query: dict) -> bool` (return True if handled). `server.py` calls it;
only the lead edits `server.py`.

## Map

`app/ui/pages/map.js` owns the Directions form, suggestions, saved home, `?to=lat,lon&label=…`
links, routing errors and turn-by-turn list. The map sits beside the form on desktop and above it
at ≤ 1000 px. Directions also work without map data or WebGL. A missing map explains how to add it
with Update on the Drive page. The services checkbox defaults on and is saved as
`survival.map.services` in localStorage. The route API currently omits maneuver shape indices, so
steps are text rather than map zoom controls.

`app/ui/pages/map-view.js` exports `async createMap(container, ctx, opts)` and owns MapLibre,
PMTiles, the legend and popups. It returns `null` with a friendly message if the map is missing or
cannot initialize. Otherwise it returns:

```js
{ map, showRoute(shape, from, to), clearRoute(),
  setMarker(kind, lat, lon, label), showServices(on), destroy() }
```

`shape` is the route API's `[[lat, lon], …]`; endpoints are `{lat, lon, label}`. Marker kinds are
`from`, `to`, and `home`. Options are `showServices` (default true),
`onSelect(kind, {lat, lon, label})` (popup actions fill the form), and an optional `signal` to cancel
initialization. The page aborts initialization and destroys its map on navigation. Route/service
layers survive live light/dark style changes; map labels use `ctx.lang`. Services are decoded using
`fields.services` from `ctx.data()`, and points appear at zoom 12 and above.

All resources are local: `/vendor/maplibre-gl.mjs` (with its adjacent worker),
`/vendor/maplibre-gl.css`, `/vendor/basemaps.mjs`, and `/vendor/pmtiles.js` (a classic script).
The stylesheet and PMTiles protocol are registered once per page load. Data endpoints are
`HEAD /data/map.pmtiles` (availability), Range requests to `/data/map.pmtiles`,
`/data/map-assets/fonts/{fontstack}/{range}.pbf`, and
`/data/map-assets/sprites/v4/{light|dark}` (`.json`, `.png`, `@2x` variants).
Routing still uses `/api/route?from=lat,lon&to=lat,lon&mode=foot|bike|car&lang=`.
No remote styles, assets, geocoder or CDN are used. Map layout rules are appended to `app/ui/style.css`.
