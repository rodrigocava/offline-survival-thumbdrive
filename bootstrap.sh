#!/bin/sh
# Survival Drive – setup bootstrap for macOS (Apple Silicon) and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.sh | sh
#   (or, from a checkout:  sh bootstrap.sh)
#
# Downloads a private Python (python-build-standalone, checksum-pinned) and the app into
# ~/.cache/survival-drive, then opens the setup wizard at http://localhost:8765/setup.
# Nothing is installed system-wide; delete ~/.cache/survival-drive to remove it all.
set -eu

# Where the app's source archive comes from when this script isn't run from a checkout.
# Set at release time (see DEPLOY.md); SURVIVAL_APP_URL overrides it.
APP_URL="${SURVIVAL_APP_URL:-https://github.com/rodrigocava/offline-survival-thumbdrive/archive/refs/heads/main.tar.gz}"

PBS_TAG=20261124
PY_VERSION=3.13.18
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  TRIPLE=aarch64-apple-darwin;      SHA=296f0903cccda15a5c9d3d8393cd2204718aeffd9b095a00f812d75c7b1c0967 ;;
  Linux-x86_64)  TRIPLE=x86_64-unknown-linux-gnu;  SHA=b56ceb4fc1d8f0c49b7bd4dc91cd176bad7b86a88b9fc509bae6b10b3ee36692 ;;
  Linux-aarch64|Linux-arm64)
                 TRIPLE=aarch64-unknown-linux-gnu; SHA=300d388cef58ff23f101e1a41512dc51db9adae136b138c61af9ae1b1d9703a7 ;;
  Darwin-x86_64) echo "Intel Macs aren't supported. Use another computer, or boot the drive's Linux." >&2; exit 1 ;;
  *) echo "Unsupported system: $(uname -s) $(uname -m)" >&2; exit 1 ;;
esac

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "This needs '$1' – please install it first." >&2; exit 1; }; }
need curl
need tar
sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/survival-drive"
PY_DIR="$CACHE/python-$PY_VERSION"
PY="$PY_DIR/bin/python3"
mkdir -p "$CACHE"

# 1. Private Python
if [ ! -x "$PY" ]; then
  say "Downloading Python $PY_VERSION (about 30 MB)"
  NAME="cpython-$PY_VERSION+$PBS_TAG-$TRIPLE-install_only_stripped.tar.gz"
  URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/$(printf %s "$NAME" | sed 's/+/%2B/')"
  curl -fL --retry 3 -C - -o "$CACHE/python.tar.gz.part" "$URL"
  if [ "$(sha256 "$CACHE/python.tar.gz.part")" != "$SHA" ]; then
    rm -f "$CACHE/python.tar.gz.part"
    echo "The Python download is corrupted (checksum mismatch). Please run this again." >&2; exit 1
  fi
  rm -rf "${CACHE:?}/python-extract"; mkdir -p "$CACHE/python-extract"
  tar -xzf "$CACHE/python.tar.gz.part" -C "$CACHE/python-extract"
  rm -rf "${PY_DIR:?}"; mv "$CACHE/python-extract/python" "$PY_DIR"
  rm -rf "${CACHE:?}/python-extract" "$CACHE/python.tar.gz.part"
fi

# 2. Packages the setup needs (routing build, services directory, cards)
say "Installing packages (pyvalhalla, osmium, reportlab, cryptography)"
"$PY" -m pip install --quiet --disable-pip-version-check --no-input --upgrade pyvalhalla osmium reportlab cryptography

# 3. The app: this checkout, or the release archive
HERE="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
if [ -n "$HERE" ] && [ -f "$HERE/app/app.py" ]; then
  SRC="$HERE"
else
  case "$APP_URL" in __*) echo "No app archive URL configured – run this script from a checkout, or set SURVIVAL_APP_URL." >&2; exit 1 ;; esac
  say "Downloading the app"
  curl -fL --retry 3 -o "$CACHE/app.tar.gz" "$APP_URL"
  rm -rf "${CACHE:?}/app-new"; mkdir -p "$CACHE/app-new"
  tar -xzf "$CACHE/app.tar.gz" -C "$CACHE/app-new" --strip-components 1
  rm -rf "${CACHE:?}/app"; mv "$CACHE/app-new" "$CACHE/app"; rm -f "$CACHE/app.tar.gz"
  SRC="$CACHE/app"
fi

say "Opening the setup page – keep this window open until the drive is ready (Ctrl+C to stop)"
# Keep the Mac from idle-sleeping while the setup page and downloads run (closing the lid still sleeps).
if command -v caffeinate >/dev/null 2>&1; then exec caffeinate -i "$PY" "$SRC/app/app.py" "$@"; fi
exec "$PY" "$SRC/app/app.py" "$@"
