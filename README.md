# Survival Drive

An offline emergency kit on a USB drive, for your own city. It includes:
- a street map of your area, with walking, bike and car directions;
- a directory of hospitals, pharmacies, police, shelters and drinking water;
- local emergency numbers;
- offline Wikipedia and survival manuals;
- a small offline AI assistant;
- printable emergency cards;
- optionally, a bootable Linux.

Once the drive is ready, **everything works without internet** on Apple Silicon Macs, Windows and Linux.

![The app's home page: emergency numbers and shortcuts](docs/screenshots/home.png)

## Set up a drive

You need internet and a USB drive (64 GB recommended, formatted exFAT). Run one line:

**macOS (Apple Silicon) / Linux**

```bash
curl -fsSL https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.sh | sh
```

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.ps1 | iex
```

A page opens in your browser (http://localhost:8765/setup):
1. Type your city.
2. Pick what to download. Sizes are shown, and there are presets for 32 / 64 / 128 GB drives.
3. Choose the drive.
4. Press Start.

![Setup wizard, step 1 of 6](docs/screenshots/setup.png)

Nothing is installed on your computer: the setup keeps its own Python in a cache folder
(`~/.cache/survival-drive`, or `%LOCALAPPDATA%\survival-drive` on Windows).

## Use it, with no internet

1. Plug in the drive and open its `SurvivalDrive` folder. It holds just the start scripts, these guides and
   a `kit` folder with everything else.
2. Double-click the launcher for your system:
   - Mac: `Start (Mac).command`. The first time, right-click it and choose Open.
   - Windows: `Start (Windows).bat`.
   - Linux: `Start (Linux).sh`. Double-clicking often opens it in a text editor instead: right-click it and
     choose *Run as a Program* (or *Run in Terminal*), or in a terminal opened in that folder run
     `sh "Start (Linux).sh"`. The same goes for the drive's own Linux on an Intel Mac.
3. Your browser opens at http://localhost:8765.

### What's inside

| | |
|---|---|
| **Directions** on an offline street map, with services as colored dots. Walk, bike or car. | ![Directions with the street map](docs/screenshots/directions.png) |
| **Assistant**: a local AI that answers in your language and can search the drive's books and services. | ![Assistant answering a question](docs/screenshots/assistant.png) |
| **Library**: offline Wikipedia and survival manuals. Pick a book and the left menu becomes that book's own: Wikipedia's topics and the article's sections, or a manual collection's list of documents. Search all books or just one. | ![Library with a book open](docs/screenshots/library.png) |
| **Vault**: an encrypted folder for documents and photos, in folders, plus a backup of your 2FA sign-in codes. Locks itself after 15 minutes. | ![Vault with 2FA codes](docs/screenshots/vault.png) |
| **Tips and the paper kit**: quick guides (CPR, bleeding, fire, flood…), checklists for water, food and a go-bag, and how to keep the kit working. **Print the paper kit** makes one PDF with your emergency numbers, the nearest hospitals, your contacts and a family plan, for when there's no power. | ![Tips with the preparation checklists](docs/screenshots/tips.png) |
| **Emergency cards**: wallet cards with blood type, allergies and contacts, as a PDF. | ![Emergency cards form](docs/screenshots/cards.png) |
| Works on a phone-sized window too, in light or dark mode. | <img src="docs/screenshots/phone-light.png" alt="Home page on a narrow screen, light mode" width="220"> |

### Remove the drive safely

1. In the app, open the **⚙** menu (top right) and choose **Stop**. It stops the AI, library and routes and
   closes the app. (Or press **Ctrl+C** in the Terminal window the launcher opened and wait for `Stopping…`.)
2. Eject the drive:
   - **Mac:** click ⏏ next to SURVIVAL in Finder, or drag the drive to the Trash.
   - **Windows:** **Safely Remove Hardware** in the taskbar, or right-click the drive in File Explorer → **Eject**.
   - **Linux:** the eject button in the file manager.
3. Unplug it when the system says it's safe. If it says the drive is in use, close the browser tab and
   any Finder/Explorer window showing the drive, then try again.

Pulling it out while the app runs won't break the maps or books (they're only read), but a setup or
Update in progress would have to be resumed.

The drive carries its own Python for every system. Every ~6 months, with internet, use
**Update everything** to get fresh maps and articles.

## Built to be light and to adapt to your computer

- **Works on modest laptops.** The step that prepares offline directions scales to the computer's
  memory. On the whole São Paulo region (Brazil's Southeast map, 864 MB):

  | Computer | Time | Peak memory |
  |---|---|---|
  | 12 cores, plenty of RAM | 65 s | 11.3 GB |
  | 8 GB laptop (2 workers) | 102 s | 3.8 GB |

- **Compact directions data.** Walking, bike and car routes for that whole region take 1.2 GB on the
  drive.
- **Downloads survive interruptions.** Every file resumes where it stopped and is checked against the
  publisher's checksum before it's used.
- **Updates only fetch what changed.** Files that are already current are skipped, including the app
  itself.
- **Only what's needed goes on the drive.** It uses trimmed builds of Python, about 150–300 MB per
  system, and no Java.

## Getting help

If something goes wrong:
1. Click **Copy diagnostics** on the setup page, or **🩺** in the app.
2. Paste the text into an AI assistant (Claude, ChatGPT…) or open a GitHub issue with it.

The diagnostics describe the drive, the downloads and the recent logs, with no personal files.
[AGENTS.md](AGENTS.md) tells AI agents how to check on a drive and fix common problems.

## Status

Work in progress. [ROADMAP.md](ROADMAP.md) lists what works and what's next.
- **Developers:** see [QUICK_START.md](QUICK_START.md), plus [LEARNINGS.md](LEARNINGS.md) for the gotchas.
- **Data sources:** maps © OpenStreetMap contributors (Geofabrik extracts; street map tiles by Protomaps, drawn with MapLibre GL), routing by Valhalla,
  library by Kiwix, AI by llama.cpp + Qwen, Python by python-build-standalone.
- **License:** MIT, see [LICENSE](LICENSE). Downloaded content and bundled programs keep their own licenses: OpenStreetMap data is ODbL, Wikipedia is CC BY-SA, and the vendored libraries in `app/ui/vendor/` carry theirs.
