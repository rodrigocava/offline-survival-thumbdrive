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
| `app/ui/pages/<id>.js` | per page | `export default { id, icon, title: {en,pt,es}, async render(el, ctx), destroy?() }` |

## Menu (in this order)

| id | Page | Owner |
|---|---|---|
| `home` | Emergency numbers, status, quick actions | shell |
| `map` | Directions A→B (walk/bike/car), turn-by-turn. A map view comes later (PMTiles). | shell |
| `services` | Search/filter hospitals, pharmacies… by distance; "Route here" | shell |
| `library` | Search across all books, read articles in the page | shell |
| `assistant` | The existing chat (moved from the old index.html, same tools) | shell |
| `cards` | Emergency cards form → PDF | cards agent |
| `vault` | Encrypted personal documents, photos, contacts | vault agent |
| `phone` | Android apps on the drive + steps | shell |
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
`/api/vault/*` (vault agent).

New server endpoints live in their own module with
`def handle(handler, path: str, query: dict) -> bool` (return True if handled). `server.py` calls it;
only the lead edits `server.py`.
