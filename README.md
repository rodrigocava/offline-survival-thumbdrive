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

Nothing is installed on your computer: the setup keeps its own Python in a cache folder
(`~/.cache/survival-drive`, or `%LOCALAPPDATA%\survival-drive` on Windows).

## Use it, with no internet

1. Plug in the drive and open its `SurvivalDrive` folder.
2. Double-click the launcher for your system:
   - Mac: `Start (Mac).command`. The first time, right-click it and choose Open.
   - Windows: `Start (Windows).bat`.
   - Linux: `start.sh`.
3. Your browser opens at http://localhost:8765.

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
