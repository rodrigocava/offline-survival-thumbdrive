# Learnings

Things we found out the hard way. Add a dated entry whenever something surprises you, and move rules
that every change must follow into the short list in `CLAUDE.md`.

## Drive & file system
- **exFAT has no symlinks.** Always copy with `cp -RL` (pyvalhalla, llama.cpp and kiwix archives contain symlinks).
- **FAT32 can't hold files > 4 GB** (big .zim files, 9B models). Detect FAT32 and skip or warn; never format automatically.
- **Copies to exFAT or out of zips can drop the executable bit.** The app re-adds `+x` before launching a binary.
- **The mount point changes per computer** (`/Volumes/X`, `E:\`, `/media/user/X`), so everything on the drive uses paths relative to the kit folder.
- **Atomic writes:** temp file + `os.replace` (for `config.json`, `assistant.jar` and future app updates), because people yank drives.

## macOS
- A downloaded `.command` file needs right-click → Open the first time. Files fetched with curl carry no quarantine flag.
- `python3` on a clean Mac is a stub that asks to install Xcode Command Line Tools. Don't rely on it; bundle Python.

## Shell scripts (legacy/)
- `set -euo pipefail`. Any `$(…)` pipeline that may legitimately match nothing needs `|| true`.
- Guard every `rm -rf` with `${VAR:?}`.
- Pass negative bboxes as `--bbox="$X"`, because argparse reads `-46…` as a flag.

## Kiwix
- The zimgit survival manuals have **no full-text index**: `/search` returns no results, so use title suggestions.
- Multi-book search only works within one language (`books.filter.lang=eng|por`).
- kiwix-serve sends **no CORS headers**, so the page always goes through the app's `/kiwix` proxy.
- kiwix-serve **redirects to its own root** (`/content/<book>` → `/content/<book>/home`). Behind a path proxy
  the `Location` must get the `/kiwix` prefix back (`server.proxied_location`), or the browser lands on our 404 JSON
  (Chrome shows it as an empty "Pretty-print" page).
- zimgit books (water, knots, food…) are **small JS apps** (pouchdb + jQuery) that open PDFs with `target=_blank`.
  The Library page shows books from kiwix's own origin `http://127.0.0.1:8090` with
  `sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox"`. Because the
  origin differs from the app's, book scripts can't reach the app or the vault API. kiwix also sends its own CSP sandbox.
- The OPDS catalog uses **ISO 639-3** language codes (`por`, `eng`), not 2-letter codes.
- In the live catalog `<name>` has **no flavour** (`wikipedia_pt_all` is maxi, nopic *and* mini; the
  flavour is in `<flavour>`). Track the newest book per (name, flavour), or editions collapse.
- Many per-topic subsets exist (`wikipedia_pt_football`, …) and `ted_mul_medicine` is video. Only
  suggest `_all_` editions plus `wikipedia_*_medicine` / mdwiki / wikimed. pt sizes (2026-10):
  Wikipedia maxi 20.6 GB, nopic 7.1 GB, mini 1.7 GB; medicine maxi 0.3 GB; iFixit 3.6 GB.

## llama.cpp
- Flags: `-m -c --host --port --jinja`, plus `-ngl 99` on Apple Silicon.
- Turn off Qwen "thinking" per request with `chat_template_kwargs: {"enable_thinking": false}`. Reasoning text arrives in `reasoning_content`, which we ignore.
- Loading the 4B model (2.7 GB) **from the thumb drive takes ~2 minutes** (USB read speed), so the UI must show a "loading" state.

## Valhalla (tested 2026-11-29, pyvalhalla 3.9.3)
- **Wheels** are `cp312-abi3` (any Python ≥ 3.12) for macOS arm64 (needs **macOS 15+**), manylinux x86_64/aarch64 and win_amd64. There's **no Intel Mac wheel** in any release.
- **The wheel ships the C++ tools** in `site-packages/valhalla/bin/`: `valhalla_build_tiles`, `valhalla_service`, `valhalla_build_admins`, …
- **Its pip entry points are broken:** `venv/bin/valhalla_build_tiles` raises `FileNotFoundError` unless that folder is on `PATH` (`_scripts.py` checks `shutil.which`). Call the binaries in `valhalla/bin/` directly. On Windows, also put `site-packages/pyvalhalla.libs` on `PATH`.
- `valhalla.get_config()` resolves tile paths with `strict=True`, so passing paths that don't exist yet raises. Pass `""` and set `mjolnir.*` afterwards.
- **Relative paths work:** with `tile_dir: "tiles"` and the process cwd at `routing/`, the same config works wherever the drive is mounted.
- `valhalla_service valhalla.json 2` is a real HTTP server (prime_server). Bind it to `tcp://127.0.0.1:8002`, never `*`.
- **SP region extract (153 MB PBF):** builds in **12.8 s**, uses 1.6 GB peak RAM, and produces 157 MB of tiles. Praça da Sé → MASP routes: car 3.4 km / 75 ms, bike 3.7 km / 7 ms, foot 3.0 km / 3 ms.
- **Directions language:** `"language": "pt-BR"` gives Portuguese instructions ("Vire à direita para Rua Senador Feijó").
- Route shapes are polyline **precision 6** (not Google's 5).
- No road near a point → HTTP 400 with `error_code` 171 ("No suitable edges near location").
- `valhalla_service` **ignores SIGTERM**. Kill it after a grace period.
- The old GraphHopper setup needed `import.osm.ignored_highways` in its config (GraphHopper 11). That's irrelevant now, but don't resurrect GraphHopper without it.

## Geocoding & extracts (tested live 2026-11-29)
- Nominatim `boundingbox` is `[south, north, west, east]` as **strings**. Our code converts it to `[w, s, e, n]` floats.
- Admin bboxes can be huge: **Tokyo's reaches its Pacific islands** (~1,000 km). Cap the region at 150 km
  around the geocoded point (not the bbox centre, which can be in the ocean).
- Geofabrik `index-v1.json` has 554 features and loads in ~3.6 s. "Contains every corner" was too strict:
  Buenos Aires' padded box reaches Uruguay → `south-america` (a huge download). Rule now: the extract must
  contain the centre and ≥ 80 % of a 7×7 sample grid; smallest wins. Results: São Paulo → sudeste
  (864 MB), Lisboa → portugal, Buenos Aires → argentina, Berlin → brandenburg (includes Berlin),
  Tokyo → kanto, Porto Alegre → sul, Nairobi → kenya.

## Setup & downloads (tested live 2026-11-29)
- **llama.cpp marks every build as a GitHub "prerelease".** Filter by tag `b\d+`, not by `prerelease`. Assets per platform: `bin-macos-arm64.tar.gz`, `bin-ubuntu-x64.tar.gz`, `bin-ubuntu-arm64.tar.gz`, `bin-win-cpu-x64.zip`. Each asset has a `digest: sha256:…`.
- **Checksums:** Hugging Face `api/models/<repo>?blobs=true` gives `size` and `lfs.sha256` per file. Organic Maps' GitHub assets carry digests. Linux Mint has `sha256sum.txt` per version (22.3 cinnamon = 3.09 GB). kiwix-tools and the Kiwix APK publish none.
- **Avoid continent extracts:** padding a country (Luxembourg) spills into neighbours, and the only extract covering 80 % of that is `europe` (35 GB). Never pick a continent when the place's own point sits in a smaller extract.
- **Cutting a bbox out of a PBF in Python is slow:** pyosmium + `BackReferenceWriter` takes 130 s for 23 M objects, and C++-side `EmptyTagFilter` only saves 20 % while breaking multipolygons. So we route the whole extract and filter services by bbox instead.
- **Valhalla narrative locales:** only listed ones work. `fr-LU` silently gives English, while `fr` gives French. Use the bare language when the locale isn't in the list.
- **Engine task ids end up in temp file names.** Make them file-safe, since `:` isn't allowed on Windows.
- **Wizard drive list:** re-rendering the list on every 3-second poll swallowed clicks, so only re-render when something changed.
- **This dev Mac's system disk is nearly full (~1–2 GB free).** Keep end-to-end tests small (Luxembourg is 48 MB) and clean up `~/.cache/survival-drive/build`.

## Portable Python (tested 2026-11-29)
- python-build-standalone publishes `latest-release.json` and GitHub assets with sha256 digests. Use
  `cpython-3.13.N+TAG-<triple>-install_only_stripped.tar.gz` (22–36 MB). Unix layout: `python/bin/python3`
  (a **symlink** to python3.13, dereferenced on exFAT), `python/lib/python3.13/site-packages`. Windows:
  `python/python.exe`, `python/Lib/site-packages`, and **also** `python/Lib/venv/scripts/nt/python.exe`,
  so archive `pick` takes the shallowest match.
- Extracted size: Python 66 MB (1,683 files), plus packages ≈ 155–203 MB per platform on the drive.
- **This computer's pip can install other platforms' wheels:** `pip install --target DIR --only-binary=:all:
  --platform <tag> --python-version 3.13 --implementation cp pyvalhalla osmium reportlab`. Tags:
  `macosx_15_0_arm64`, `manylinux_2_28_x86_64`, `manylinux_2_28_aarch64`, `win_amd64`. pip also accepts
  older tags (osmium is macosx_11, charset-normalizer manylinux1). All four resolve with no source builds.
- **`curl | sh` has no script path.** `$0` is `sh`, so "am I in a checkout?" checks `dirname $0` for
  `app/app.py`, else downloads the app archive. Launchers and the bootstrap pass `"$@"` through
  (`--no-browser` for tests).
- **Update running from the drive can't copy the app onto itself.** It downloads the `main` archive
  (pinned to the commit SHA from `api.github.com/repos/<repo>/commits/main`) into `.app-source/`
  and installs from there. `.setup/` is reserved by the download engine, so it can't be a task destination.
- **Windows locks a running `python.exe` and its DLLs.** When Update runs on the drive's own Windows
  Python, that platform's runtime download is skipped; its packages are still refreshed.

## Big-region builds (Sudeste 864 MB, measured 2026-11-29 on a 12-core / 26 GB Mac)
- **Routing (valhalla_build_tiles):** 65 s, **11.3 GB peak RSS with 12 threads** (the default is all cores),
  4.9 GB temporary disk, 1.2 GB / 1,546 tiles. With 2 threads: 102 s, 3.8 GB. Memory ≈ 2.4 GB + ~0.75 GB per
  thread, so `routing.build_threads()` = (RAM − 4) / 1.5, capped at the core count (`mjolnir.concurrency`).
- **Services (pipeline/services.py):** 168 s, 2.9 GB RSS, 2.2 GB temporary disk (sparse location file),
  10.8 MB JSON (4,340 services, 4,379 places, 132k streets for the 97 × 122 km region).
- **Geofabrik download:** 864 MB in 3.6 min (~4 MB/s) from here.
- **download.kiwix.org rate-limits folder listings (HTTP 429)** after a burst of plans. `net.get_text`
  retries 429/503 with backoff, listings are cached for 30 min, and optional sources (manuals, APKs, ISO)
  become plan warnings instead of failing the plan.

## Formatting drives
- **macOS:** `diskutil eraseDisk ExFAT <LABEL> MBR /dev/diskN` needs no admin for external disks (~10 s for 64 GB).
  Re-check the identifier right before erasing: disk numbers change after a reboot or replug.
- **exFAT labels:** at most 11 characters; we keep them to A–Z, 0–9, `_` and `-` so every OS accepts them.
- **MBR, not GPT,** for the widest compatibility (old Windows, TVs, car stereos); Ventoy also uses MBR by default.

## Windows (tested on Windows 11 pt-BR, 2026-11-29)
- **Text files are written in cp1252 by default**: `write_text()` without `encoding="utf-8"` crashed on "→" in
  the launchers. Always pass the encoding.
- **Case-insensitive file systems:** NTFS, exFAT and APFS can't hold Linux Python's `share/terminfo/p/p4` and `P/P4`
  side by side, so the archive had "duplicate entries". Runtime tasks exclude `*/share/terminfo/*` (2,871 files Python
  doesn't need).
- **Open files can't be deleted:** osmium's `sparse_file_array` location file stays open until the processor and
  the last object are garbage-collected, so temp cleanup failed with WinError 32. Drop the references, `gc.collect()`,
  and use `TemporaryDirectory(ignore_cleanup_errors=True)`.
- **A running `python.exe` is locked:** Update skips re-downloading the runtime it runs on, and that platform's
  packages step must then not depend on the skipped download. Replacing `app\` itself under the running process
  works, since Python doesn't keep `.py` files open.
- **Drives:** `drives.list_drives()` reports C: and a second internal disk as NTFS, not removable. That's correct; the
  wizard warns about the system disk.
- **Bundled Python size:** all four runtimes plus packages take 1.09 GB on NTFS (Linux builds are the biggest).
- **Localized group names:** on non-English Windows, "Administrators" is "Administradores", so
  `icacls … /grant Administrators:F` fails. Use the well-known SIDs: `*S-1-5-32-544` (Administrators) and
  `*S-1-5-18` (SYSTEM).
- **Testing over SSH:** send PowerShell scripts with `-EncodedCommand` (UTF-16LE base64) to avoid quoting through
  ssh → cmd → PowerShell. Set `$ProgressPreference='SilentlyContinue'` to avoid CLIXML noise. Run `.bat` files with
  `< NUL` so their final `pause` doesn't hang. Forward the app port with `ssh -L` and drive the API from the Mac.

## Street map (tested live 2026-11-29)
- `pmtiles extract https://build.protomaps.com/<YYYYMMDD>.pmtiles out.pmtiles --bbox=… --maxzoom=15` only fetches the
  bbox with HTTP Range requests: São Paulo + 25 km at z15 = **126 MB in 16 s** (z14 42 MB, z13 18 MB). The newest build
  is the last entry of https://build-metadata.protomaps.dev/builds.json. The whole install to an exFAT stick took 87 s
  (the 1,000+ small font files are the slow part).
- The basemaps-assets tarball from codeload at a fixed commit is byte-stable (same sha256 on repeated downloads), so it
  is pinned by commit + sha256.
- `pmtiles.mjs` imports `fflate` by bare name → unusable without a bundler. Use `dist/pmtiles.js` as a classic
  `<script>` (global `pmtiles`). MapLibre 6's `.mjs` finds `maplibre-gl-worker.mjs` next to itself; the server must
  send `.mjs` as `text/javascript`.
- MapLibre's CSS sets `.maplibregl-map{position:relative}`, which beats a plain `.my-class{position:absolute;inset:0}`
  → the map collapses to 0 px height. Use a more specific selector (`.map-canvas.maplibregl-map`).

## Starting from the USB stick (measured 2026-11-29, 64 GB USB 3 stick, exFAT)
- kiwix-serve with 10 books (25 GB, incl. 19.7 GB Wikipedia maxi) takes **~3 min** before it answers on :8090; with one small book it is instant. Valhalla answers in ~30 s, the 9B model (5.7 GB) loads in ~2+ min.
- **"Model loaded" isn't "model read".** llama-server maps the GGUF and only pulls pages off the stick when they're used, so after `/health` said OK the first question still crawled: 1.2 s per prompt token on the 5.7 GB model (a 600-token chat prompt ≈ 12 min, which looked like no answer). Once paged in: 23 prompt tokens in 0.2 s, 31 tokens/s output. The app now asks one 1-token question before it reports the AI ready (`Services._warm_up`), so the Starting up panel includes that time.
- Python itself also feels it: the first vault request takes ~2.5 s (importing `cryptography` from the stick).
- So the app shows a **Starting up** panel. First-start estimates come from file sizes (library ≈ 20 s + 7 s/GB, AI ≈ 15 s + 20 s/GB); after that the real time from `logs/startup.json` (per model size for the AI).

## Assistant UI
- Same-named streets are common across a metro region (e.g. "Avenida Paulista" exists in several municipalities). Without a tie-breaker, the route went 35 km to the wrong one. Break ties by distance to the route's start or home.

## Process
- Codex agents can run in parallel from the terminal: `codex exec -s workspace-write -C <repo> -o <summary.md> "<brief>"`. Its sandbox has **no network**, so give agents fixture-based tasks and a pre-made `.venv`. Give each agent its own files, and tell them not to commit.

## Assistant language
- **Don't name the kit language in the system prompt.** With `kit language: pt` in it, Qwen3.5 9B answered English questions in Portuguese every time, even with "reply in the user's language" in the same prompt, at the end of the prompt, or after tool results. Removing that one phrase fixed it (tested both languages via `/v1/chat/completions`). The library search still defaults to the kit language in code.

## Services directory
- **OSM has contradictory tags.** "A Toca Restaurante" in São Paulo is `amenity=restaurant` + `healthcare=hospital`, so it showed up as a hospital. `pipeline/services.py` now ignores `healthcare=*` when `amenity` is food/drink, a vet, a shop-like place and similar (`NOT_HEALTH`). Not "any non-health amenity": teaching clinics are tagged `amenity=university`/`school` + `healthcare=clinic` and are real.
- **Category names come from the UI, not the data.** `services.json` labels categories in the kit's language only (`"Hospitais"`), which looked wrong in an English UI. The keys are fixed, so `app.js` `CATEGORIES` / `categoryLabel()` names them in en/pt/es and falls back to the data's label for unknown keys.

## Library reader
- **Articles render in the app, not in a frame.** Pages come through the same-origin `/kiwix` proxy, and `library-reader.js` strips scripts, styles, frames, forms, `on*` handlers and `javascript:` URLs, keeps images only from `/kiwix/`, and rewrites links into `#/library?book=…&a=…`. That's what gives Wikipedia a real left menu (its main page's topics) and an article outline. A ZIM can't be "loaded all at once": Wikipedia PT is 19.7 GB of compressed articles and kiwix-serve unpacks one page per request.
- **zimgit collections are small JS apps.** Their document list is `database.js` (`var DATABASE = [...]`, Python repr: `'…'` or `"…"` strings). `parseDatabase` reads it; documents are `files/<name>` PDFs. Their main page still needs its scripts, so it stays in a sandboxed frame on kiwix's origin (127.0.0.1:8090).
- **Chrome won't show a PDF in a sandboxed iframe.** Files go in an unsandboxed frame, still on kiwix's origin so it can't touch the app. Phones don't render PDFs inside a page at all, so ≤ 700 px shows an "Open document ↗" button. Headless Chrome and the Claude app's browser pane have no PDF viewer: PDFs show blank there; check them in a real browser.
- **`node --check file.js` does not catch ES-module syntax errors** in this repo (no `"type": "module"`); copy to a `.mjs` file first, or import it. A stray `//` comment in a one-line block once broke the whole page as "Coming soon".


## Vault: folders and 2FA
- **Folders live in the encrypted index only.** Files stay flat `blobs/<id>`; an item just carries `folder`. Moving and renaming never rewrite encrypted data. Deleting a folder moves its contents up one level instead of deleting files, so a misclick can't lose documents. `move_folder` refuses to move a folder into its own subtree.
- **2FA secrets never leave the server in list calls.** `GET otp` returns current code, next code and seconds left; the page counts down locally and refetches right after the soonest rollover. Secrets come back only from `POST otp-secret` (QR / export), which a cross-site `<img>` or link can't trigger.
- **Import is "find every otpauth link in any text".** KeePassXC CSV, Aegis/2FAS/Bitwarden exports and plain lists all contain `otpauth://` URIs, so one regex covers them. Google Authenticator's transfer QR is `otpauth-migration://offline?data=<base64 protobuf>`; a 30-line varint reader decodes it (no protobuf dependency). `parse_qs` turns `+` in the base64 into a space: put it back.
- **QR images are decoded in the browser** with vendored jsQR on a canvas (scaled to ≤ 1600 px), so no image library is needed on the drive. Camera scanning needs `getUserMedia`, which browsers allow on `http://localhost`.
- **Codes are only as right as the clock.** A wrong system time makes every TOTP code fail; HOTP doesn't care. Noted in AGENTS.md.
- **A `<td>` with `display:flex` stops being a table cell** and breaks the columns. Put the flex wrapper inside the cell.
- **KeePassXC `.kdbx` isn't read directly.** KeePassXC's default KDBX 4 key derivation is Argon2d; `cryptography` only has Argon2id, and pure-Python Argon2d at 64 MB × ~100 rounds is far too slow. KeePassXC's CSV export puts each entry's 2FA as an `otpauth://` link in its `TOTP` column, which the text importer already reads, so the page explains that route when someone picks a `.kdbx`.
- **Apple Contacts `.abbu` is a folder of SQLite databases**: `AddressBook-v22.abcddb` at the top (often nearly empty) and one per account under `Sources/<id>/`, each with a `-wal` journal holding recent changes (2 MB on a real archive). Read with `immutable=1`, the WAL is ignored and contacts go missing. `abbu.py` replays the committed WAL frames onto the bytes (salt + checksum checked), sets header bytes 18–19 to 1 (no WAL for an in-memory copy, else "unable to open database file") and opens it with `sqlite3.deserialize`, so private contacts never touch the disk unencrypted. Matches SQLite's own count exactly (1150 on a real archive, 0.04 s).
- **Browsers can't pick a macOS package as a file**: a `.abbu` comes through as an empty `File`. The page offers a folder picker (`webkitdirectory`) and drag-and-drop (`webkitGetAsEntry` → walk the tree) and sends each database with its journal as one body (`?db=<bytes>` marks the split).

## Menu while starting
- Assistant and Library are disabled in the menu (spinner, `aria-disabled`, a toast on click) while their program loads; Directions only gets the spinner because the map works without routing. The Directions page id is `map`.
- Stacked `<section class="card">` had no gap: `section{margin}` is overridden by `.card{margin:0}`. `.card+.card` (and grid neighbours) now get 14 px; cards inside a `.grid` keep 0.

## Restart button
- **Restart is "exit 75 and let the start script loop".** `os.execv` works on macOS/Linux (same PID, the Terminal window stays, the port rebinds at once because the listening socket isn't inherited), but on Windows exec is emulated as spawn + exit, so the `.bat` would see the app end. All three launchers now loop on 75 (`if errorlevel 75 if not errorlevel 76` in batch) and add `--no-browser` after the first run, since the open page reconnects itself. Run without a launcher (`python app/app.py`), the app re-execs (or spawns on Windows).
- **Any website can POST to localhost.** Before the restart endpoint, nothing stopped another tab from POSTing to `127.0.0.1:8765`. `server.route` now refuses non-GET requests whose `Sec-Fetch-Site` isn't `same-origin`/`none` or whose `Origin` isn't this host. Requests without those headers (curl, tests) still pass: local programs can reach the port anyway.
- **"Library: Unavailable" while it was starting.** `/api/status` reports library/routes as plain up/down, so the menu and pills couldn't tell starting from broken. `serviceOf(status, key)` in `app.js` treats a program the startup bar marks as starting as "loading"; the Library page waits for it instead of showing a 503.
- **The browser pane caches `index.html` and modules hard.** After editing them, `fetch(url, {cache:'reload'})` each file, then reload, or old code runs.
- **The Linux launcher is `Start (Linux).sh`** (was `start.sh`), to sit next to the Mac and Windows ones. Linux file managers (Mint's Nemo, GNOME Files) open a `.sh` in a text editor on double-click unless set to run it, so the docs say right-click → Run as a Program, or `sh "Start (Linux).sh"`. `write_launchers` removes an old `start.sh` only if it's ours (contains "Start the Survival Drive"). The quotes matter: the name has a space and parentheses.
- **Name the reply language; don't describe it.** With the 9B model, "reply in the language of the user's latest message" lost to a Portuguese library article it had just read. The page now guesses the question's language from common words (`guessLang`, falls back to the UI language) and says "The user is writing in English: reply in English" in the system prompt and again after each tool result.
- **Chat markdown: numbered lists keep their numbers** across a bullet sub-list or blank line (`<ol start="3">`), instead of restarting at 1.

## Drive layout: one folder
- **`SurvivalDrive/` shows only what a person needs**: the three start scripts and the guides. Everything else is in `SurvivalDrive/kit/`, which is `Layout.root`, so the app itself didn't change: `app.py --root` already defaults to the folder above `app/`.
- **Old drives move on the next start, in the start script**: while the app isn't running, nothing has files open. Python's `migrate_layout` does the same when setup runs from a computer. Never while this app runs from that drive (`kit_for` returns the old top instead; the new start script moves it next time). These are renames on one volume, so 25+ GB moves instantly. `config.json` moves last, so an interrupted move just continues. Only the names in `OLD_TOP` (and their macOS `._` twins) move.
- **`update(kit)` used `kit.parent` as the drive**: with `kit/` one level deeper that pointed at `SurvivalDrive/`. Use `top_dir(kit).parent`.

## Tips and the paper kit
- **One content file for screen and paper.** `app/data/guides.json` feeds both the Tips page and the printed kit, so they can't drift. Kinds: `guide` (numbered steps), `list` (checkboxes; ticks stay in the browser's localStorage, `prep`), `tip`. Guides are written for a stranger in a panic: short imperative steps, the "don't" in the warning box, and "call the emergency number (see Home or the first page)" instead of a number that differs by country.
- **reportlab's standard fonts only cover cp1252.** Anything else (emoji, `≥`, some arrows) prints as a black box. `printkit._safe` swaps the few we use (→ ≥ ✓ ☐ •) and drops the rest, so section icons stay on screen only. Bundling a TTF would fix it but costs space on every drive.
- **The paper kit reads contacts only from an unlocked vault, and only those with a Relation** (the ones meant as emergency contacts), so printing doesn't dump a whole address book. A locked vault prints blank lines to fill in by hand.
- **The Phone page became a tip.** Untested Android steps would be worse than none; the phone advice (offline maps app, Kiwix, a 2FA app, keep it charged) lives in Tips until someone can test it.

## Header menu
- **Language, Restart and Stop share one ⚙ menu** (top right) instead of a select plus a button. **Stop** posts `/api/stop`, the app exits with code 0, and the start scripts end because they only loop on 75. The page then says it's safe to close the tab and eject, since there's nothing left to reconnect to.

## Assistant: checked guides go into the prompt
- **The 9B model gets bleach doses wrong from memory.** Asked how to make water safe, it said "8 drops of bleach per liter" every time; 8 drops is the US dose *per gallon*, about 4x too much per liter. That answer was even in the README screenshot. Telling it to search the library first didn't help.
- **Fix: when a question matches one of the drive's checked guides** (`GUIDE_MATCH` in `pages/assistant.js`, keyword patterns in EN/PT/ES), the guide's text from `app/data/guides.json` goes into the system prompt with "copy every amount exactly". Now it answers "2 drops per liter, 4 if cloudy". At most 2 guides per question, so the prompt stays small. Add a pattern when adding a guide.
