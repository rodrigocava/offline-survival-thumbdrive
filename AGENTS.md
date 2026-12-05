# AGENTS.md – helping someone with their Survival Drive

This guide is for AI agents and assistants (Claude, ChatGPT, Codex, …) helping a person **set up,
check or fix** a Survival Drive. If you're changing the code itself, read [CLAUDE.md](CLAUDE.md) first.

## 1. Find out what's going on

Start with the diagnostics. They describe the system, the drive, the setup/update job, the services and
the recent logs, and they contain no personal files.

| How | When |
|---|---|
| The person clicks **Copy diagnostics** (setup page) or **🩺** (app header) and pastes it to you | Always works; no tools needed |
| `GET http://localhost:8765/diagnostics` (text) or `/api/diagnostics` (JSON) | The app is running on this computer |
| `python app/app.py status` (from the kit or the repo) | In a terminal. It asks a running app first, otherwise reads the kit's files |

Other read-only endpoints (all on `127.0.0.1:8765`):

| Endpoint | Shows |
|---|---|
| `/api/setup/progress` | The download/build job: `state`, bytes, ETA, one row per task with `state`, `error` and `message` |
| `/api/status` | Services (AI model state, library, routes), platform, RAM, `config`, `app_version` |
| `/api/setup/drives` | Mounted drives: free space, file system, removable or not |

Files on the drive. `<drive>/SurvivalDrive/` holds only the three `Start (…)` scripts and the guides (README, QUICK_START, this file); everything else is in `<drive>/SurvivalDrive/kit/`, and the paths below are inside it. (Drives set up before Dec 2026 had it all at the top; the start scripts move it into `kit/` on the next start.)

| File | What it is |
|---|---|
| `config.json` | What was chosen: place, country, language, selected items. Update re-runs these choices. |
| `.setup/progress.json` | Last saved job state (written every 2 s) |
| `.setup/setup.log` | Job start/end, build-step messages, every task error |
| `.setup/manifest.json` | Installed versions; used to skip files that are already current |
| `logs/app.log`, `logs/ai-engine.log`, `logs/library.log`, `logs/routes.log` | The app and its background programs |
| `*.part` | Partial downloads, kept so Resume continues where it stopped |

## 2. Common problems

| Symptom | Likely cause | What to do |
|---|---|---|
| A download "Needs attention": *timed out*, *connection reset*, HTTP 5xx | Slow or flaky mirror | Press **Resume** on the progress page. Finished files are skipped and partial ones continue. Repeat if needed. |
| A big file sits at 100 % or a build step looks frozen | It's being checked, or Linux is being copied to a slow USB stick | Wait: the task shows "Checking… n %" or "Copying Linux… x of y GB". Since Nov 2026, files are checked while they download. |
| HTTP 429 *Too Many Requests* (Kiwix) | download.kiwix.org rate-limits | Wait a few minutes, then Resume. Planning retries by itself. |
| "Not enough space" | Contents bigger than the drive | Go back to Contents: pick Wikipedia *without images* or *short*, or a smaller AI model. Or use a bigger drive. |
| "FAT32 can't hold files over 4 GB" | Drive formatted FAT32 | Use the drive step's **Erase this drive…** (exFAT). Ask the person first: it erases everything. |
| "Linux will be saved… can't start from it" / Next is blocked | Linux chosen, drive not bootable | **Erase this drive…** → **Also make it bootable**, or **Don't include Linux** |
| PC doesn't boot the stick | Legacy BIOS mode or USB not chosen | Use the PC's boot menu (F12/F11/Esc) and pick the USB **UEFI** entry. If needed, enable UEFI in the firmware. Mint works with Secure Boot. |
| Mac says the `.command` can't be opened | Gatekeeper, first launch | Right-click `Start (Mac).command` → **Open** |
| "Port 8765 is busy" | The app is already running | Open http://localhost:8765. Or close the other Terminal window. |
| AI stays "loading" for ~2 min, Library "Unavailable" for ~3 min after starting | Big files load straight from the USB stick (measured: 25 GB of books ≈ 3 min, 9B model ≈ 2 min) | Wait. The **Starting up** panel under the app header shows each one with an estimate; times are remembered in `logs/startup.json`, so later starts show this drive's real times. A 9B model needs 16 GB RAM, so use the small model on 8 GB machines. |
| The assistant doesn't answer the first question for minutes | Before Nov 29 2026 the app said "ready" before the model was actually read from the stick | Update the app. It now warms the model up before saying ready. Or just wait: later questions are fast. |
| 2FA codes in the vault are rejected by every site | The computer's clock is wrong (TOTP codes depend on the time) | Set the date, time and time zone correctly (turn on automatic time when online). Counter-based (HOTP) accounts don't depend on the clock. |
| Vault shows "not found" on the 2FA tab or folders | The app was updated on the drive while it was running | Stop the launcher (Ctrl+C) and start it again. |
| A KeePassXC `.kdbx` can't be imported into the vault's 2FA tab | The database is encrypted (KeePassXC uses Argon2d, which the drive's Python can't compute) | In KeePassXC: Database → Export → CSV File, import that `.csv` in Vault → 2FA codes → Import, then delete the CSV (it holds every password in plain text). |
| The printed paper kit has no nearby hospitals, or no contacts | No home location set, or the vault was locked / contacts have no Relation | Set Home on the Home page; unlock the vault and give emergency contacts a Relation (e.g. "mother"), then Print the paper kit again. Blank lines are left to fill in by hand. |
| An Apple Contacts `.abbu` won't open in the vault's Import .vcf | A `.abbu` is a folder, not a file | Vault → Contacts → "Import Apple Contacts archive (.abbu)" and choose the `.abbu`, or drag it onto the page. Or in Contacts: File → Export → Export vCard… and import the `.vcf`. Only contacts with a phone number are imported. |
| Assistant or Library is greyed out with a spinner in the menu | That program is still loading from the drive | Wait for the ✓ in the startup bar; the item turns on by itself. If it shows ✕, see Drive › Diagnostics. |
| The person wants to close the app or eject the drive | — | **⚙** menu (top right) → **Stop**: stops the AI, library and routes and ends the app (the start script ends too). Then eject. To start again, open the start script on the drive. |
| Something is stuck or an update was copied while the app ran | — | Open the **⚙** menu (top right) → **Restart**: it stops the AI, library and routes and starts everything again; the page reconnects by itself. A program that shows ✕ in the startup bar has its own **Try again**. If the page says the app didn't come back, start it with the launcher on the drive. |
| Startup panel shows ✕ "Didn't start" | The program exited | Check `logs/library.log`, `logs/routes.log` or `logs/ai-engine.log`, and the diagnostics |
| Routes "down" | `routing/` not built yet, or the build failed | Check `.setup/setup.log` for `[routing]`. Run **Update** to rebuild. Building needs ~4 GB RAM on 8 GB machines. |
| Intel Mac | Not supported (no routing engine for it) | Boot the drive's Linux, then open the SURVIVAL drive and run `Start (Linux).sh` (right-click → Run as a Program, or `sh "Start (Linux).sh"` in a terminal) |
| Update says a new app version was installed | The app's own code was updated | Close the window and start the launcher again |

## 3. Actions you may take, and the ones that need a yes

You can do these on the person's request:
- Read everything above.
- `POST /api/setup/cancel`: stops the job (partial files are kept).
- `POST /api/update`: re-runs the drive's choices with the newest versions. It needs internet and stops the services while it runs.
- Resuming a stopped setup: tell the person to press **Resume** on http://localhost:8765/setup. That page holds the choices.

These need the person's **explicit yes**, every time:
- **Erasing or formatting a drive.** This includes `POST /api/setup/erase`. Say which drive and that everything on it will be gone.
- **Deleting anything on the drive.** Includes `*.part` files: they are resume points.
- Anything outside the `SurvivalDrive/` folder. People keep personal files on the same drive. The only exception the app itself makes is its own `LINUXBOOT` partition (it has a `.survival-boot` file).

Never:
- Upload or copy the person's personal files.
- Put their location or diagnostics anywhere they didn't ask for.

## 4. More
- [README.md](README.md): what the kit is and how to use it.
- [QUICK_START.md](QUICK_START.md): running it from the repo.
- [LEARNINGS.md](LEARNINGS.md): measured numbers and platform gotchas.
- [docs/setup-api.md](docs/setup-api.md): the setup API in full.
