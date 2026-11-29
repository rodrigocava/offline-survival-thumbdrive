#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  Offline library for the emergency drive
#
#  Puts on the drive (SaoPauloOffline/):
#    library/zims/     offline Wikipedia, medicine, survival/water/disaster manuals, repair
#                      guides, travel guide… (Kiwix .zim files)
#    library/readers/  kiwix-serve for Mac, Windows and Linux + the Kiwix Android app
#    library/Start library …   double-click → opens everything in your browser, no internet
#    apps/             KeePassXC (Mac/Windows/Linux) and Organic Maps for Android
#    ai/               (with --with-assistant) offline AI assistant: llama.cpp engine for
#                      Mac/Windows/Linux, a small (~4B) and a medium (~9B) model - the newest
#                      Qwen GGUF builds - and a web page that searches the library, finds
#                      services and plans routes. "Start assistant" starts everything.
#
#  Usage (macOS / Linux):
#      ./setup-library.sh /Volumes/MYDRIVE                  # 'standard' profile
#      ./setup-library.sh /Volumes/MYDRIVE --profile essential
#      ./setup-library.sh /Volumes/MYDRIVE --list           # show what would be downloaded and sizes
#      ./setup-library.sh /Volumes/MYDRIVE --update         # get newer versions, delete old ones
#      ./setup-library.sh /Volumes/MYDRIVE --with-assistant # add the offline AI (remembered for updates)
#           --models small | medium | small,medium (default)      --no-assistant stops updating it
#
#  Profiles (approximate, sizes change with each release; the script checks free space first):
#      essential   ~3 GB   disaster, medicine, water, food and knots manuals + WikiMed (English)
#      standard    ~25 GB  essential + Wikipedia PT (text only) + Wikipedia EN (summaries)
#                          + iFixit + Wikivoyage
#      full        as much as fits: Wikipedia PT with images + wikiHow, instead of text-only
#
#  The drive must be exFAT (or APFS/ext4) for files over 4 GB. FAT32 can't hold them; the
#  script detects that and skips those files.
# ---------------------------------------------------------------------------
set -euo pipefail

KIWIX="https://download.kiwix.org"
PROFILE=""; UPDATE=0; LIST=0; DRIVE=""; RESERVE_MB=2048; ASSIST=""; MODELS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --profile) PROFILE="$2"; shift ;;
    --update) UPDATE=1 ;;
    --list) LIST=1 ;;
    --with-assistant) ASSIST=1 ;;
    --no-assistant) ASSIST=0 ;;
    --models) MODELS="$2"; shift ;;
    --reserve-mb) RESERVE_MB="$2"; shift ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *) DRIVE="$1" ;;
  esac
  shift
done
[ -n "$DRIVE" ] && [ -d "$DRIVE" ] || { echo "Usage: $0 /path/to/thumbdrive [--profile essential|standard|full] [--update] [--list]"; exit 1; }

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$DRIVE/SaoPauloOffline"
LIB="$DEST/library"
APPS="$DEST/apps"
WORK="${WORK_DIR:-$HOME/.cache/sp-offline}/library"
mkdir -p "$LIB/zims" "$LIB/readers" "$APPS" "$WORK"

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!! %s\033[0m\n' "$*"; }
command -v curl >/dev/null || { echo "curl is required"; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required"; exit 1; }

# profile: remembered on the drive so --update keeps the same selection
if [ -z "$PROFILE" ]; then PROFILE="$(cat "$LIB/.profile" 2>/dev/null || echo standard)"; fi
case "$PROFILE" in essential|standard|full) ;; *) echo "Unknown profile: $PROFILE"; exit 1 ;; esac
[ "$LIST" = 1 ] || echo "$PROFILE" > "$LIB/.profile"

# ---- catalogue: folder | file prefix (date is appended by Kiwix) | description | profiles
CATALOG='
other|zimgit-post-disaster_en_|Post-disaster: shelter, sanitation, first response (humanitarian manuals)|essential standard full
other|zimgit-medicine_en_|Medicine and first aid manuals|essential standard full
other|zimgit-water_en_|Water: finding, treating and storing|essential standard full
other|zimgit-food-preparation_en_|Food preparation and preservation|essential standard full
other|zimgit-knots_en_|Knots|essential standard full
wikipedia|wikipedia_en_medicine_maxi_|WikiMed – Wikipedia medicine articles, English, with images|essential standard full
wikipedia|wikipedia_pt_all_nopic_|Wikipédia em português – todos os artigos, sem imagens|standard
wikipedia|wikipedia_pt_all_maxi_|Wikipédia em português – todos os artigos, com imagens|full
wikipedia|wikipedia_en_all_mini_|English Wikipedia – intro and infobox of every article|standard full
ifixit|ifixit_en_all_|iFixit repair guides (English)|standard full
wikivoyage|wikivoyage_en_all_maxi_|Wikivoyage travel guide (English)|standard full
wikivoyage|wikivoyage_pt_all_maxi_|Wikivoyage em português|standard full
wikihow|wikihow_en_maxi_|wikiHow how-to guides (English)|full
'

# ---- helpers
fs_type() {
  if [ "$(uname -s)" = Darwin ]; then
    diskutil info "$DRIVE" 2>/dev/null | awk -F: '/File System Personality/ {gsub(/^ +/, "", $2); print $2}'
  else
    stat -f -c %T "$DRIVE" 2>/dev/null || true
  fi
}
FS="$(fs_type)"
FAT32=0
case "$(echo "$FS" | tr '[:upper:]' '[:lower:]')" in *fat32*|msdos|vfat|*ms-dos*) FAT32=1 ;; esac
[ "$FAT32" = 1 ] && warn "The drive is FAT32 ($FS): files over 4 GB will be skipped. Reformat it as exFAT to fit the big ones."

free_mb() { df -Pk "$LIB" | awk 'NR==2 {print int($4/1024)}'; }
remote_size_mb() {  # Content-Length after redirects, in MB (0 if unknown)
  { curl -sIL --max-time 30 "$1" || true; } | tr -d '\r' | awk 'tolower($1)=="content-length:" {n=$2} END {print int(n/1048576)}'
}
listing() {  # cached directory listing of a Kiwix folder
  local f
  f="$WORK/listing-$(echo "$1" | tr '/' '_').html"
  if [ ! -s "$f" ] || [ -n "$(find "$f" -mmin +60 2>/dev/null)" ]; then
    curl -fsL --retry 3 "$KIWIX/$1/" -o "$f" || { warn "Could not list $KIWIX/$1/"; : > "$f"; }
  fi
  cat "$f"
}
latest_zim() {  # folder prefix → newest file name
  listing "zim/$1" | grep -oE "href=\"$2[0-9]{4}-[0-9]{2}\.zim\"" | sed 's/^href="//; s/"$//' | sort -u | tail -1  || true
}
download() {  # url dest  (resumable)
  curl -fL --retry 5 --retry-delay 5 -C - -o "$2.part" "$1" || return 1
  mv "$2.part" "$2"
}
github_assets() {  # owner/repo → "name url" per line for the latest release
  curl -fsL "https://api.github.com/repos/$1/releases/latest" | python3 -c '
import json, sys
for a in json.load(sys.stdin).get("assets", []):
    print(a["name"], a["browser_download_url"])'
}

# ---- 1. content
say "Library profile: $PROFILE   (drive: $FS, free: $(free_mb) MB)"
echo "$CATALOG" | while IFS='|' read -r folder prefix desc profiles; do
  [ -n "$folder" ] || continue
  case " $profiles " in *" $PROFILE "*) ;; *) continue ;; esac
  name="$(latest_zim "$folder" "$prefix")"
  if [ -z "$name" ]; then warn "$desc: not found in the Kiwix catalogue right now – skipped"; continue; fi
  url="$KIWIX/zim/$folder/$name"
  # local copies of the same title (any date)
  have=""
  for f in "$LIB/zims/$prefix"*.zim; do [ -e "$f" ] && have="$(basename "$f")"; done
  if [ "$have" = "$name" ]; then
    echo "  ✓ $desc  ($name, up to date)"; continue
  fi
  if [ -n "$have" ] && [ "$UPDATE" = 0 ]; then
    echo "  ✓ $desc  ($have; newer $name available – run with --update)"; continue
  fi
  size="$(remote_size_mb "$url")"
  if [ "$LIST" = 1 ]; then
    printf '  • %-70s %6s MB  %s\n' "$desc" "$size" "$name"; continue
  fi
  if [ "$FAT32" = 1 ] && [ "$size" -ge 4095 ]; then
    warn "$desc is ${size} MB – too big for FAT32, skipped"; continue
  fi
  free="$(free_mb)"
  old_mb=0; [ -n "$have" ] && old_mb=$(( $(du -k "$LIB/zims/$have" | cut -f1) / 1024 ))
  if [ $(( size + RESERVE_MB )) -gt "$free" ]; then
    if [ -n "$have" ] && [ $(( size + RESERVE_MB )) -le $(( free + old_mb )) ]; then
      warn "Not enough room for both versions – removing old $have first"
      rm -f "$LIB/zims/$have"; have=""
    else
      warn "$desc needs ${size} MB, only ${free} MB free (keeping ${RESERVE_MB} MB spare) – skipped"; continue
    fi
  fi
  echo; echo "  ↓ $desc  ($name, ${size} MB)"
  if ! download "$url" "$LIB/zims/$name"; then
    warn "Download of $name failed – run again later to resume"; continue
  fi
  if [ -n "$have" ] && [ "$have" != "$name" ]; then rm -f "$LIB/zims/$have"; echo "    removed old $have"; fi
done
if [ "$LIST" = 1 ]; then
  if [ "$ASSIST" = 1 ] || { [ -z "$ASSIST" ] && [ -f "$DEST/ai/.enabled" ]; }; then
    say "AI assistant (would be downloaded)"
    auto="$(curl -fsL "https://huggingface.co/api/models?author=unsloth&search=Qwen&limit=1000" | python3 "$HERE/assistant/resolve.py" pick-repos || true)"
    for size in small medium; do
      case ",${MODELS:-small,medium}," in *",$size,"*) ;; *) continue ;; esac
      repo="$(echo "$auto" | awk -v s="$size" '$1==s {print $2}')"
      file=""; if [ -n "$repo" ]; then file="$(curl -fsL "https://huggingface.co/api/models/$repo" | python3 "$HERE/assistant/resolve.py" pick-file || true)"; fi
      if [ -n "$file" ]; then printf '  • %-70s %6s MB  %s\n' "AI model ($size)" "$(remote_size_mb "https://huggingface.co/$repo/resolve/main/$file")" "$file"; fi
    done
    echo "  • AI engine for Mac, Windows and Linux                                    ~ 300 MB"
  fi
  echo; echo "Free on drive: $(free_mb) MB"; exit 0
fi

# ---- 2. readers: kiwix-serve for each OS + Android app
say "Kiwix readers"
RELS="$(listing release/kiwix-tools)"
for plat in macos-arm64 macos-x86_64 linux-x86_64 linux-aarch64 win-x86_64 win-i686; do
  file="$(echo "$RELS" | grep -oE "href=\"kiwix-tools_${plat}-[0-9][0-9.]*\.(tar\.gz|tar\.xz|zip)\"" \
          | sed 's/^href="//; s/"$//' | sort -u | sort -V | tail -1 || true)"
  [ -n "$file" ] || continue
  case "$plat" in win-i686) [ -d "$LIB/readers/windows" ] && continue ;; esac
  target="$LIB/readers/$plat"; case "$plat" in win-*) target="$LIB/readers/windows" ;; esac
  if [ -f "$target/.version" ] && [ "$(cat "$target/.version")" = "$file" ]; then echo "  ✓ $plat ($file)"; continue; fi
  echo "  ↓ $plat ($file)"
  download "$KIWIX/release/kiwix-tools/$file" "$WORK/$file" || { warn "Download of $file failed"; continue; }
  tmp="$WORK/x-$plat"; rm -rf "${tmp:?}"; mkdir -p "$tmp"
  case "$file" in *.zip) (cd "$tmp" && unzip -q "$WORK/$file") ;; *) tar -xf "$WORK/$file" -C "$tmp" ;; esac
  bin="$(find "$tmp" -type f \( -name kiwix-serve -o -name kiwix-serve.exe \) | head -1)"
  if [ -z "$bin" ]; then warn "kiwix-serve not found in $file"; continue; fi
  rm -rf "${target:?}"; mkdir -p "$target"
  cp -RL "$(dirname "$bin")"/. "$target"/
  echo "$file" > "$target/.version"
  chmod +x "$target"/kiwix-* 2>/dev/null || true
  rm -rf "${tmp:?}"
done
if ! ls "$LIB/readers"/*/kiwix-serve* >/dev/null 2>&1; then
  warn "No kiwix-serve downloaded – you can still open the .zim files with the Kiwix desktop app (kiwix.org)."
fi
APK="$(listing release/kiwix-android | grep -oE 'href="[A-Za-z0-9._-]*\.apk"' | sed 's/^href="//; s/"$//' | sort -u | sort -V | tail -1 || true)"
if [ -n "$APK" ]; then
  if [ -f "$LIB/readers/$APK" ]; then echo "  ✓ Android app ($APK)"
  else echo "  ↓ Android app ($APK)"; rm -f "$LIB/readers"/*.apk; download "$KIWIX/release/kiwix-android/$APK" "$LIB/readers/$APK" || warn "Download of $APK failed"; fi
fi

# start scripts
cat > "$LIB/start-library-mac-linux.sh" <<'SH'
#!/bin/sh
# Opens the offline library (all .zim files in zims/) in your browser. No internet needed.
cd "$(dirname "$0")" || exit 1
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  B=readers/macos-arm64/kiwix-serve; [ -x "$B" ] || B=readers/macos-x86_64/kiwix-serve ;;
  Darwin-x86_64) B=readers/macos-x86_64/kiwix-serve ;;
  Linux-x86_64)  B=readers/linux-x86_64/kiwix-serve ;;
  Linux-aarch64) B=readers/linux-aarch64/kiwix-serve ;;
esac
if [ -z "${B:-}" ] || [ ! -e "$B" ]; then B=kiwix-serve; fi
chmod +x "$B" 2>/dev/null || true
set -- zims/*.zim
[ -e "$1" ] || { echo "No .zim files in zims/"; exit 1; }
URL=http://localhost:8090
(
  i=0
  while [ $i -lt 60 ]; do
    if curl -s -o /dev/null "$URL"; then
      if command -v open >/dev/null 2>&1; then open "$URL"; else xdg-open "$URL" >/dev/null 2>&1; fi
      echo; echo ">>> Library running at $URL  (close this window or Ctrl+C to stop)"; break
    fi
    sleep 1; i=$((i+1))
  done
) &
exec "$B" --address=127.0.0.1 --port=8090 "$@"
SH
cp "$LIB/start-library-mac-linux.sh" "$LIB/Start library (Mac).command"
cat > "$LIB/start-library-windows.bat" <<'BAT'
@echo off
rem Opens the offline library (all .zim files in zims\) in your browser. No internet needed.
cd /d "%~dp0"
setlocal EnableDelayedExpansion
set "B=readers\windows\kiwix-serve.exe"
if not exist "%B%" set "B=kiwix-serve.exe"
set "ARGS="
for %%f in (zims\*.zim) do set ARGS=!ARGS! "%%f"
start "" /min powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing http://localhost:8090 | Out-Null; Start-Process http://localhost:8090; break}catch{Start-Sleep 1}}"
echo Starting the offline library... it opens in your browser. Close this window to stop it.
"%B%" --address=127.0.0.1 --port=8090 !ARGS!
pause
BAT
awk '{printf "%s\r\n", $0}' "$LIB/start-library-windows.bat" > "$LIB/start.tmp" && mv "$LIB/start.tmp" "$LIB/start-library-windows.bat"
chmod +x "$LIB/start-library-mac-linux.sh" "$LIB/Start library (Mac).command" 2>/dev/null || true

# ---- 3. apps
say "Portable apps"
get_assets() {  # repo dir regex...
  local repo="$1" dir="$2"; shift 2
  local list; list="$(github_assets "$repo" || true)"
  if [ -z "$list" ]; then warn "Could not reach GitHub for $repo – skipped"; return; fi
  mkdir -p "$dir"
  for rx in "$@"; do
    line="$(echo "$list" | grep -E "^[^ ]*$rx " | grep -vE '\.(sig|DIGEST|sha256|asc)( |$)' | head -1 || true)"
    [ -n "$line" ] || continue
    name="${line%% *}"; url="${line#* }"
    if [ -f "$dir/$name" ]; then echo "  ✓ $name"; continue; fi
    echo "  ↓ $name"
    # remove older versions of the same kind
    for old in "$dir"/*; do
      [ -e "$old" ] || continue
      if echo "$(basename "$old")" | grep -qE "$rx\$"; then rm -f "$old"; fi
    done
    download "$url" "$dir/$name" || warn "Download of $name failed"
  done
}
get_assets keepassxreboot/keepassxc "$APPS/KeePassXC" \
  'Win64\.zip' 'arm64\.dmg' 'x86_64\.dmg' 'x86_64\.AppImage'
get_assets organicmaps/organicmaps "$APPS/OrganicMaps-Android" '\.apk'

# ---- 4. offline AI assistant
AI="$DEST/ai"
if [ "$ASSIST" = 0 ]; then rm -f "$AI/.enabled"; fi
if [ "$ASSIST" = 1 ] || { [ -z "$ASSIST" ] && [ -f "$AI/.enabled" ]; }; then
  say "Offline AI assistant"
  mkdir -p "$AI/engine" "$AI/models" "$AI/ui" "$AI/logs"
  if [ -n "$MODELS" ]; then echo "$MODELS" > "$AI/.enabled"; elif [ ! -s "$AI/.enabled" ]; then echo "small,medium" > "$AI/.enabled"; fi
  MODELS="$(cat "$AI/.enabled")"
  RESOLVE="$HERE/assistant/resolve.py"

  # 4a. engine (llama.cpp server) for each OS
  rels="$(curl -fsL "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=20" | python3 "$RESOLVE" engines || true)"
  if [ -z "$rels" ]; then warn "Could not look up the AI engine on GitHub - keeping what's on the drive"; fi
  echo "$rels" | while read -r plat name url tag; do
    [ -n "$plat" ] || continue
    target="$AI/engine/$plat"
    if [ -f "$target/.version" ] && [ "$(cat "$target/.version")" = "$tag" ]; then echo "  ✓ engine $plat ($tag)"; continue; fi
    echo "  ↓ engine $plat ($tag)"
    download "$url" "$WORK/$name" || { warn "Download of $name failed"; continue; }
    tmp="$WORK/x-engine-$plat"; rm -rf "${tmp:?}"; mkdir -p "$tmp"
    case "$name" in *.zip) (cd "$tmp" && unzip -q "$WORK/$name") ;; *) tar -xf "$WORK/$name" -C "$tmp" ;; esac
    bin="$(find "$tmp" -type f \( -name llama-server -o -name llama-server.exe \) | head -1)"
    if [ -z "$bin" ]; then warn "llama-server not found in $name"; rm -rf "${tmp:?}"; continue; fi
    rm -rf "${target:?}"; mkdir -p "$target"
    cp -RL "$(dirname "$bin")"/. "$target"/      # -L: thumb drives can't hold symlinks
    chmod +x "$target"/llama-* 2>/dev/null || true
    echo "$tag" > "$target/.version"
    rm -rf "${tmp:?}"; rm -f "${WORK:?}/${name:?}"
  done

  # 4b. models: newest Qwen GGUF builds, small (~4B) and medium (~9B), Q4_K_M
  [ -f "$AI/models.conf" ] || cat > "$AI/models.conf" <<'CONF'
# Which AI models the assistant uses.  By default each update picks the newest
# "unsloth/Qwen<version>-<size>B-GGUF" build: ~4B for "small", ~9B for "medium".
# To force a specific model, add a line:   pin <small|medium> <huggingface repo> <file.gguf>
#   e.g.  pin medium unsloth/Qwen3.5-9B-GGUF Qwen3.5-9B-Q4_K_M.gguf
# Fallbacks, used when Hugging Face can't be searched:
fallback small unsloth/Qwen3.5-4B-GGUF Qwen3.5-4B-Q4_K_M.gguf
fallback medium unsloth/Qwen3.5-9B-GGUF Qwen3.5-9B-Q4_K_M.gguf
CONF
  auto="$(curl -fsL "https://huggingface.co/api/models?author=unsloth&search=Qwen&limit=1000" | python3 "$RESOLVE" pick-repos || true)"
  for size in small medium; do
    case ",$MODELS," in *",$size,"*) ;; *) continue ;; esac
    repo=""; file=""
    pin="$(awk -v s="$size" '$1=="pin" && $2==s {print $3" "$4}' "$AI/models.conf" | tail -1)"
    if [ -n "$pin" ]; then repo="${pin% *}"; file="${pin#* }"; fi
    if [ -z "$repo" ]; then
      repo="$(echo "$auto" | awk -v s="$size" '$1==s {print $2}')"
      if [ -n "$repo" ]; then
        file="$(curl -fsL "https://huggingface.co/api/models/$repo" | python3 "$RESOLVE" pick-file || true)"
      fi
    fi
    if [ -z "$repo" ] || [ -z "$file" ]; then
      fb="$(awk -v s="$size" '$1=="fallback" && $2==s {print $3" "$4}' "$AI/models.conf" | tail -1)"
      repo="${fb% *}"; file="${fb#* }"
    fi
    if [ -z "$file" ]; then warn "No $size model found"; continue; fi
    cur="$(cat "$AI/models/$size.current" 2>/dev/null || true)"
    if [ "$cur" = "$file" ] && [ -f "$AI/models/$file" ]; then echo "  ✓ $size model ($file)"; continue; fi
    url="https://huggingface.co/$repo/resolve/main/$file"
    size_mb="$(remote_size_mb "$url")"
    if [ "$FAT32" = 1 ] && [ "$size_mb" -ge 4095 ]; then warn "$file is too big for FAT32 - skipped"; continue; fi
    free="$(free_mb)"; old_mb=0
    if [ -n "$cur" ] && [ -f "$AI/models/$cur" ]; then old_mb=$(( $(du -k "$AI/models/$cur" | cut -f1) / 1024 )); fi
    if [ $(( size_mb + RESERVE_MB )) -gt "$free" ]; then
      if [ -n "$cur" ] && [ $(( size_mb + RESERVE_MB )) -le $(( free + old_mb )) ]; then
        warn "Not enough room for both - removing old $cur first"; rm -f "$AI/models/$cur"
      else
        warn "$size model needs ${size_mb} MB, only ${free} MB free - skipped"; continue
      fi
    fi
    echo; echo "  ↓ $size model: $file (${size_mb} MB, from $repo)"
    if ! download "$url" "$AI/models/$file"; then warn "Download of $file failed - run again later to resume"; continue; fi
    echo "$file" > "$AI/models/$size.current"
    if [ -n "$cur" ] && [ "$cur" != "$file" ]; then
      still_used="$(cat "$AI/models/"*.current 2>/dev/null | grep -cx "$cur" || true)"
      if [ "$still_used" = 0 ]; then rm -f "$AI/models/$cur"; echo "    removed old $cur"; fi
    fi
  done

  # 4c. assistant page, hub and launchers
  cp "$HERE/assistant/assistant.jar" "$AI/assistant.jar"
  cp "$HERE/assistant/ui/index.html" "$AI/ui/index.html"
  cat > "$AI/start-assistant-mac-linux.sh" <<'SH'
#!/bin/sh
# Starts the offline assistant (and the library + route planner) and opens it in the browser.
cd "$(dirname "$0")" || exit 1
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  J=../routing/jre/mac-aarch64/Contents/Home/bin/java ;;
  Darwin-x86_64) J=../routing/jre/mac-x64/Contents/Home/bin/java ;;
  Linux-x86_64)  J=../routing/jre/linux-x64/bin/java ;;
  Linux-aarch64) J=../routing/jre/linux-aarch64/bin/java ;;
esac
if [ -z "${J:-}" ] || [ ! -e "$J" ]; then J=java; fi
chmod +x "$J" engine/*/llama-* 2>/dev/null || true
URL=http://localhost:8765
(
  i=0
  while [ $i -lt 90 ]; do
    if curl -s -o /dev/null "$URL/api/status"; then
      if command -v open >/dev/null 2>&1; then open "$URL"; else xdg-open "$URL" >/dev/null 2>&1; fi
      echo; echo ">>> Assistant at $URL - the AI takes a minute to load. Close this window to stop everything."; break
    fi
    sleep 1; i=$((i+1))
  done
) &
exec "$J" -jar assistant.jar "$@"
SH
  cp "$AI/start-assistant-mac-linux.sh" "$AI/Start assistant (Mac).command"
  cat > "$DEST/Start assistant (Mac).command" <<'SH'
#!/bin/sh
cd "$(dirname "$0")/ai" || exit 1
exec sh ./start-assistant-mac-linux.sh
SH
  cat > "$AI/start-assistant-windows.bat" <<'BAT'
@echo off
rem Starts the offline assistant (and the library + route planner) and opens it in the browser.
cd /d "%~dp0"
set "J=..\routing\jre\windows-x64\bin\java.exe"
if not exist "%J%" set "J=java"
start "" /min powershell -NoProfile -Command "for($i=0;$i -lt 90;$i++){try{Invoke-WebRequest -UseBasicParsing http://localhost:8765/api/status | Out-Null; Start-Process http://localhost:8765; break}catch{Start-Sleep 1}}"
echo Starting the offline assistant... it opens in your browser. The AI takes a minute to load.
echo Close this window to stop everything.
"%J%" -jar assistant.jar %*
pause
BAT
  awk '{printf "%s\r\n", $0}' "$AI/start-assistant-windows.bat" > "$AI/start.tmp" && mv "$AI/start.tmp" "$AI/start-assistant-windows.bat"
  chmod +x "$AI/start-assistant-mac-linux.sh" "$AI/Start assistant (Mac).command" "$DEST/Start assistant (Mac).command" 2>/dev/null || true
  if [ ! -f "$DEST/maps/services.json" ]; then
    warn "maps/services.json is missing - run the maps update once so the assistant can find services and places."
  fi
fi

# ---- 5. tools + launchers on the drive
mkdir -p "$DEST/tools"
if [ "$(cd "$DEST/tools" && pwd)" != "$HERE" ]; then
  cp "$HERE/setup-library.sh" "$DEST/tools/"
  for f in ga2keepass.py README.txt QUICK_START.txt update-all.sh; do if [ -f "$HERE/$f" ]; then cp "$HERE/$f" "$DEST/tools/"; fi; done
  for f in README.txt QUICK_START.txt; do if [ -f "$HERE/$f" ]; then cp "$HERE/$f" "$DEST/$f"; fi; done
  if [ -d "$HERE/assistant" ]; then rm -rf "${DEST:?}/tools/assistant"; cp -R "$HERE/assistant" "$DEST/tools/assistant"; fi
fi
cat > "$DEST/tools/update-library.sh" <<'SH'
#!/bin/sh
# Refresh the offline library on this drive (newer Wikipedia etc., readers, apps). Needs internet.
# Close the library first. Options are passed on, e.g.: ./update-library.sh --profile full
cd "$(dirname "$0")" || exit 1
DRIVE="$(cd ../.. && pwd)"
exec bash ./setup-library.sh "$DRIVE" --update "$@"
SH
cat > "$DEST/Update library (Mac).command" <<'SH'
#!/bin/sh
cd "$(dirname "$0")/tools" || exit 1
sh ./update-library.sh
echo; printf 'Finished. Press Enter to close. '; read -r _
SH
cat > "$DEST/Update everything (Mac).command" <<'SH'
#!/bin/sh
cd "$(dirname "$0")/tools" || exit 1
sh ./update-all.sh
echo; printf 'Finished. Press Enter to close. '; read -r _
SH
chmod +x "$DEST/tools/update-library.sh" "$DEST/tools/setup-library.sh" "$DEST/Update library (Mac).command" \
  "$DEST/Update everything (Mac).command" "$DEST/tools/update-all.sh" 2>/dev/null || true

say "Done"
du -sh "$LIB/zims" "$LIB/readers" "$APPS" 2>/dev/null || true
echo "  Free on drive: $(free_mb) MB"
cat <<EOF

  Open the library: double-click on the drive
      library/Start library (Mac).command   ·   library/start-library-windows.bat   ·   library/start-library-mac-linux.sh
  then browse http://localhost:8090 (search works across all books).
  Update later: "Update everything (Mac).command" (maps, routes, library, apps, AI).
EOF
if [ -f "$DEST/ai/.enabled" ]; then
  echo "  AI assistant: double-click \"Start assistant (Mac).command\" on the drive -> http://localhost:8765"
fi
