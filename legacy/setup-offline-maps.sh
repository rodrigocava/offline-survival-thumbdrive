#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  São Paulo offline maps → thumb drive
#
#  Puts on the drive:
#    • SaoPauloOffline/maps/   vector PDF maps (whole city on A0 + Centro expandido on A1)
#      and an emergency services directory (hospitals, UPAs, pharmacies, police, fire…)
#    • SaoPauloOffline/routing/  GraphHopper offline route planner with turn-by-turn
#      directions for car / bike / foot, plus portable Java for Mac, Windows and Linux,
#      so it runs on any computer you plug the drive into, with no internet.
#
#  Usage (macOS / Linux; on Windows run it inside WSL):
#      ./setup-offline-maps.sh /Volumes/MYDRIVE          # macOS
#      ./setup-offline-maps.sh /media/$USER/MYDRIVE      # Linux
#
#  Options:
#      --no-pdf          skip the PDF maps
#      --no-routing      skip the route planner
#      --jre current     only bundle Java for this computer's OS (default: all platforms)
#      --region-bbox minlon,minlat,maxlon,maxlat   area for routing (default: Greater SP + Santos)
#      --update          fetch the latest OpenStreetMap data (only if Geofabrik has a newer file)
#                        and rebuild the PDFs and routing graph. The drive gets an
#                        'Update maps' launcher that runs this for you.
#
#  Needs: curl, tar, unzip, python3 (for the PDF). Optional but recommended: osmium-tool
#  (brew install osmium-tool / sudo apt install osmium-tool) – cuts the download to the
#  São Paulo region, which makes routing import ~10x faster and the drive much smaller.
#
#  Downloads ~2 GB in total (Geofabrik Southeast Brazil extract + Java + GraphHopper).
#  Map data © OpenStreetMap contributors, ODbL.
# ---------------------------------------------------------------------------
set -euo pipefail

GH_VERSION="11.0"
JAVA_MAJOR="21"
PBF_URL="https://download.geofabrik.de/south-america/brazil/sudeste-latest.osm.pbf"
GH_URL="https://repo1.maven.org/maven2/com/graphhopper/graphhopper-web/${GH_VERSION}/graphhopper-web-${GH_VERSION}.jar"
# Greater São Paulo, ABC, Guarulhos, Jundiaí, Mogi and the coast down to Santos/Guarujá
REGION_BBOX="-47.15,-24.10,-45.95,-23.05"
CITY_BBOX="-46.83,-24.01,-46.36,-23.35"
CENTRO_BBOX="-46.735,-23.635,-46.565,-23.495"
ALL_PLATFORMS="linux-x64 mac-aarch64 mac-x64 windows-x64"

DO_PDF=1; DO_ROUTING=1; JRE_MODE="all"; UPDATE=0
DRIVE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --no-pdf) DO_PDF=0 ;;
    --no-routing) DO_ROUTING=0 ;;
    --update) UPDATE=1 ;;
    --jre) JRE_MODE="$2"; shift ;;
    --region-bbox) REGION_BBOX="$2"; shift ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *) DRIVE="$1" ;;
  esac
  shift
done
[ -n "$DRIVE" ] || { echo "Usage: $0 /path/to/thumbdrive [--no-pdf] [--no-routing] [--jre current]"; exit 1; }
[ -d "$DRIVE" ] || { echo "Not a directory: $DRIVE"; exit 1; }

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$DRIVE/SaoPauloOffline"
WORK="${WORK_DIR:-$HOME/.cache/sp-offline}"
mkdir -p "$WORK" "$DEST"

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!! %s\033[0m\n' "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required tool: $1"; exit 1; }; }
fetch() {  # fetch URL FILE  (resumable, skips if already complete)
  if [ -s "$2" ] && [ ! -f "$2.part" ]; then echo "  already have $(basename "$2")"; return; fi
  touch "$2.part"
  curl -fL --retry 3 -C - -o "$2" "$1"
  rm -f "$2.part"
}

need curl; need tar
[ "$DO_ROUTING" = 1 ] && need unzip
[ "$DO_PDF" = 1 ] && need python3

# ---- host platform
case "$(uname -s)" in
  Darwin) HOST_OS=mac ;;
  Linux)  HOST_OS=linux ;;
  *) echo "Run this on macOS or Linux (on Windows: inside WSL)."; exit 1 ;;
esac
case "$(uname -m)" in
  x86_64|amd64) HOST_ARCH=x64 ;;
  arm64|aarch64) HOST_ARCH=aarch64 ;;
  *) echo "Unsupported CPU: $(uname -m)"; exit 1 ;;
esac
HOST_PLAT="$HOST_OS-$HOST_ARCH"

if [ "$HOST_OS" = mac ]; then MEM_MB=$(( $(sysctl -n hw.memsize) / 1048576 ));
else MEM_MB=$(( $(awk '/MemTotal/ {print $2}' /proc/meminfo) / 1024 )); fi

# ---- 1. OpenStreetMap data
say "1/5  Downloading OpenStreetMap data for Southeast Brazil (Geofabrik, ~1.5 GB)"
FULL_PBF="$WORK/sudeste-latest.osm.pbf"
if [ "$UPDATE" = 1 ] && [ -s "$FULL_PBF" ]; then
  echo "  checking Geofabrik for newer data than $(date -r "$FULL_PBF" '+%Y-%m-%d %H:%M')…"
  rm -f "$FULL_PBF.new"
  curl -fL --retry 3 -z "$FULL_PBF" -o "$FULL_PBF.new" "$PBF_URL"
  if [ -s "$FULL_PBF.new" ]; then
    mv "$FULL_PBF.new" "$FULL_PBF"; echo "  downloaded newer data"
  else
    rm -f "$FULL_PBF.new"; echo "  already up to date – nothing to rebuild unless files are missing"
  fi
else
  fetch "$PBF_URL" "$FULL_PBF"
fi

REGION_PBF="$WORK/sao-paulo-region.osm.pbf"
CLIPPED=0
if command -v osmium >/dev/null 2>&1; then
  say "     Cutting out the São Paulo region ($REGION_BBOX)"
  if [ ! -s "$REGION_PBF" ] || [ "$FULL_PBF" -nt "$REGION_PBF" ]; then
    osmium extract --strategy complete_ways -b "$REGION_BBOX" --overwrite -o "$REGION_PBF" "$FULL_PBF"
  fi
  CLIPPED=1
else
  warn "osmium-tool not found – using the whole Southeast extract (slower import, needs more RAM, bigger drive footprint)."
  warn "Install it with 'brew install osmium-tool' or 'sudo apt install osmium-tool' and re-run to speed this up."
  REGION_PBF="$FULL_PBF"
fi

# ---- 2. PDF maps
if [ "$DO_PDF" = 1 ]; then
  say "2/5  Rendering PDF maps"
  VENV="$WORK/venv"
  [ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip >/dev/null
  "$VENV/bin/pip" install -q "osmium>=4" matplotlib numpy
  "$VENV/bin/pip" install -q reportlab
  mkdir -p "$DEST/maps"
  # re-render a PDF only if it's missing or older than the data or the script that draws it
  stale() { [ ! -s "$1" ] || [ "$FULL_PBF" -nt "$1" ] || [ "$2" -nt "$1" ]; }
  if stale "$WORK/sao-paulo-A0.pdf" "$HERE/render_map.py"; then
    "$VENV/bin/python" "$HERE/render_map.py" "$REGION_PBF" "$WORK/sao-paulo-A0.pdf" \
        --bbox="$CITY_BBOX" --paper A0 --title "São Paulo"
  else echo "  sao-paulo-A0.pdf is current"; fi
  if stale "$WORK/sao-paulo-centro-A1.pdf" "$HERE/render_map.py"; then
    "$VENV/bin/python" "$HERE/render_map.py" "$REGION_PBF" "$WORK/sao-paulo-centro-A1.pdf" \
        --bbox="$CENTRO_BBOX" --paper A1 --title "São Paulo – Centro expandido"
  else echo "  sao-paulo-centro-A1.pdf is current"; fi
  if stale "$WORK/servicos-de-emergencia.pdf" "$HERE/poi_directory.py" || [ ! -s "$WORK/services.json" ]; then
    "$VENV/bin/python" "$HERE/poi_directory.py" "$REGION_PBF" "$WORK/servicos-de-emergencia.pdf" --json "$WORK/services.json" \
        --map-bbox="$CITY_BBOX" --centro-bbox="$CENTRO_BBOX"
  else echo "  servicos-de-emergencia.pdf is current"; fi
  cp "$WORK/sao-paulo-A0.pdf" "$WORK/sao-paulo-centro-A1.pdf" "$WORK/servicos-de-emergencia.pdf" "$WORK/services.json" "$DEST/maps/"
else
  say "2/5  Skipping PDF maps"
fi

install_tools() {  # put this script + an 'Update maps' launcher on the drive
  mkdir -p "$DEST/tools"
  if [ "$(cd "$DEST/tools" && pwd)" != "$HERE" ]; then
    cp "$HERE/setup-offline-maps.sh" "$HERE/render_map.py" "$HERE/poi_directory.py" "$DEST/tools/"
    for f in setup-library.sh ga2keepass.py update-all.sh QUICK_START.txt; do if [ -f "$HERE/$f" ]; then cp "$HERE/$f" "$DEST/tools/"; fi; done
    if [ -d "$HERE/assistant" ]; then rm -rf "${DEST:?}/tools/assistant"; cp -R "$HERE/assistant" "$DEST/tools/assistant"; fi
    [ -f "$HERE/README.txt" ] && cp "$HERE/README.txt" "$DEST/tools/README.txt" && cp "$HERE/README.txt" "$DEST/README.txt"
    if [ -f "$HERE/QUICK_START.txt" ]; then cp "$HERE/QUICK_START.txt" "$DEST/QUICK_START.txt"; fi
  fi
  cat > "$DEST/tools/update-maps.sh" <<'SH'
#!/bin/sh
# Refresh the OpenStreetMap data on this drive (PDF maps + route planner). Needs internet.
# Close the route planner first. Extra options are passed on, e.g.: ./update-maps.sh --no-pdf
cd "$(dirname "$0")" || exit 1
DRIVE="$(cd ../.. && pwd)"
exec bash ./setup-offline-maps.sh "$DRIVE" --update "$@"
SH
  cat > "$DEST/Update maps (Mac).command" <<'SH'
#!/bin/sh
cd "$(dirname "$0")/tools" || exit 1
sh ./update-maps.sh
echo; printf 'Finished. Press Enter to close. '; read -r _
SH
  cat > "$DEST/Update everything (Mac).command" <<'SH'
#!/bin/sh
cd "$(dirname "$0")/tools" || exit 1
sh ./update-all.sh
echo; printf 'Finished. Press Enter to close. '; read -r _
SH
  chmod +x "$DEST/tools/update-maps.sh" "$DEST/tools/setup-offline-maps.sh" "$DEST/Update maps (Mac).command" \
    "$DEST/Update everything (Mac).command" "$DEST/tools/update-all.sh" 2>/dev/null || true
}

if [ "$DO_ROUTING" = 0 ]; then
  install_tools
  say "Done. Files are in $DEST"; exit 0
fi

# ---- 3. Portable Java
say "3/5  Downloading portable Java $JAVA_MAJOR (Eclipse Temurin)"
if [ "$JRE_MODE" = current ]; then PLATFORMS="$HOST_PLAT"; else PLATFORMS="$ALL_PLATFORMS"; fi
case " $PLATFORMS " in *" $HOST_PLAT "*) ;; *) PLATFORMS="$PLATFORMS $HOST_PLAT" ;; esac
mkdir -p "$WORK/jre"
for plat in $PLATFORMS; do
  os="${plat%-*}"; arch="${plat#*-}"
  ext="tar.gz"; [ "$os" = windows ] && ext="zip"
  archive="$WORK/jre-$plat.$ext"
  echo "  $plat"
  fetch "https://api.adoptium.net/v3/binary/latest/$JAVA_MAJOR/ga/$os/$arch/jre/hotspot/normal/eclipse" "$archive"
  if [ ! -d "$WORK/jre/$plat" ]; then
    tmp="$WORK/jre/.tmp-$plat"; rm -rf "${tmp:?}"; mkdir -p "$tmp"
    if [ "$ext" = zip ]; then unzip -q "$archive" -d "$tmp"; else tar -xzf "$archive" -C "$tmp"; fi
    mv "$tmp"/* "$WORK/jre/$plat"; rmdir "$tmp"
  fi
done
if [ "$HOST_OS" = mac ]; then HOST_JAVA="$WORK/jre/$HOST_PLAT/Contents/Home/bin/java";
else HOST_JAVA="$WORK/jre/$HOST_PLAT/bin/java"; fi
"$HOST_JAVA" -version 2>&1 | head -1

# ---- 4. GraphHopper + import
say "4/5  Building the offline routing graph (GraphHopper $GH_VERSION) – this takes a while"
GHW="$WORK/routing"
mkdir -p "$GHW/data"
fetch "$GH_URL" "$GHW/graphhopper-web.jar"

cat > "$GHW/config.yml" <<'YAML'
# GraphHopper offline config – São Paulo. Docs: https://github.com/graphhopper/graphhopper
graphhopper:
  datareader.file: data/region.osm.pbf
  graph.location: graph-cache
  profiles:
    - name: car
      turn_costs:
        vehicle_types: [motorcar, motor_vehicle]
        u_turn_costs: 60
      custom_model_files: [car.json]
    - name: bike
      custom_model_files: [bike.json]
    - name: foot
      custom_model_files: [foot.json]
  profiles_ch:
    - profile: car
    - profile: bike
    - profile: foot
  profiles_lm: []
  graph.encoded_values: car_access, car_average_speed, road_access, bike_priority, bike_access, roundabout, bike_average_speed, bike_road_access, foot_access, foot_priority, foot_average_speed, foot_road_access, average_slope, mtb_rating, hike_rating, country, road_class, road_environment, max_speed
  # must be present in GraphHopper 11; empty because the bike and foot profiles need footways, paths and cycleways
  import.osm.ignored_highways: ""
  prepare.min_network_size: 200
  prepare.subnetworks.threads: 1
  routing.snap_preventions_default: tunnel, bridge, ferry
  routing.non_ch.max_waypoint_distance: 1000000
  graph.dataaccess.default_type: RAM_STORE

server:
  application_connectors:
    - type: http
      port: 8989
      bind_host: localhost
      max_request_header_size: 50k
  request_log:
    appenders: []
  admin_connectors:
    - type: http
      port: 8990
      bind_host: localhost

logging:
  appenders:
    - type: console
      time_zone: UTC
      log_format: "%d{HH:mm:ss} %-5level %logger{24} - %msg%n"
YAML

if [ "$CLIPPED" = 1 ]; then cp "$REGION_PBF" "$GHW/data/region.osm.pbf";
else ln -sf "$REGION_PBF" "$GHW/data/region.osm.pbf"; fi

if [ "$CLIPPED" = 1 ]; then WANT_MB=6144; else WANT_MB=14336; fi
HEAP_MB=$(( MEM_MB * 70 / 100 )); [ "$HEAP_MB" -gt "$WANT_MB" ] && HEAP_MB=$WANT_MB
if [ "$HEAP_MB" -lt 3072 ]; then warn "Only ${MEM_MB} MB RAM – the import may run out of memory."; fi
echo "  Using ${HEAP_MB} MB Java heap (machine has ${MEM_MB} MB)"

if [ -f "$GHW/graph-cache/properties" ] && [ "$GHW/graph-cache/properties" -nt "$REGION_PBF" ]; then
  echo "  graph already built – skipping import"
else
  rm -rf "${GHW:?}/graph-cache"
  ( cd "$GHW" && "$HOST_JAVA" -Xmx${HEAP_MB}m -jar graphhopper-web.jar import config.yml )
fi

# ---- 5. Copy to the drive
say "5/5  Copying the route planner to the drive"
R="$DEST/routing"
mkdir -p "$R/data" "$R/jre"
cp "$GHW/graphhopper-web.jar" "$GHW/config.yml" "$R/"
if cmp -s "$GHW/graph-cache/properties" "$R/graph-cache/properties" 2>/dev/null; then
  echo "  routing graph on the drive is already current"
else
  rm -rf "${R:?}/graph-cache"; cp -RL "$GHW/graph-cache" "$R/graph-cache"
fi
if [ "$CLIPPED" = 1 ]; then cp "$GHW/data/region.osm.pbf" "$R/data/"; fi
for plat in $PLATFORMS; do
  if [ ! -d "$R/jre/$plat" ]; then
    echo "  java for $plat"
    cp -RL "$WORK/jre/$plat" "$R/jre/$plat"   # -L: thumb drives (FAT/exFAT) can't hold symlinks
  fi
done

cat > "$R/start-mac-linux.sh" <<'SH'
#!/bin/sh
# Starts the offline São Paulo route planner and opens it in your browser.
cd "$(dirname "$0")"
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  J=jre/mac-aarch64/Contents/Home/bin/java ;;
  Darwin-x86_64) J=jre/mac-x64/Contents/Home/bin/java ;;
  Linux-x86_64)  J=jre/linux-x64/bin/java ;;
  Linux-aarch64) J=jre/linux-aarch64/bin/java ;;
esac
if [ -z "${J:-}" ] || [ ! -e "$J" ]; then J=java; fi
chmod +x "$J" 2>/dev/null || true
URL=http://localhost:8989
(
  i=0
  while [ $i -lt 120 ]; do
    if curl -s -o /dev/null "$URL/info"; then
      if command -v open >/dev/null 2>&1; then open "$URL"; else xdg-open "$URL" >/dev/null 2>&1; fi
      echo; echo ">>> Route planner running at $URL  (close this window or press Ctrl+C to stop)"; break
    fi
    sleep 2; i=$((i+1))
  done
) &
exec "$J" -Xmx__HEAP__ -jar graphhopper-web.jar server config.yml
SH
cp "$R/start-mac-linux.sh" "$R/Start (Mac).command"

cat > "$R/start-windows.bat" <<'BAT'
@echo off
rem Starts the offline Sao Paulo route planner and opens it in your browser.
cd /d "%~dp0"
set "J=jre\windows-x64\bin\java.exe"
if not exist "%J%" set "J=java"
start "" /min powershell -NoProfile -Command "for($i=0;$i -lt 120;$i++){try{Invoke-WebRequest -UseBasicParsing http://localhost:8989/info | Out-Null; Start-Process http://localhost:8989; break}catch{Start-Sleep 2}}"
echo Starting route planner... it opens in your browser when ready. Close this window to stop it.
"%J%" -Xmx__HEAP__ -jar graphhopper-web.jar server config.yml
pause
BAT
# heap for running = graph size * 1.5 + 1 GB
GRAPH_MB=$(du -sm "$R/graph-cache" | cut -f1)
RUN_HEAP_MB=$(( GRAPH_MB * 3 / 2 + 1024 ))
echo "  graph is ${GRAPH_MB} MB → start scripts use ${RUN_HEAP_MB} MB Java heap"
for f in "$R/start-mac-linux.sh" "$R/Start (Mac).command" "$R/start-windows.bat"; do
  sed "s/__HEAP__/${RUN_HEAP_MB}m/" "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
awk '{printf "%s\r\n", $0}' "$R/start-windows.bat" > "$R/start-windows.bat.tmp" && mv "$R/start-windows.bat.tmp" "$R/start-windows.bat"
chmod +x "$R/start-mac-linux.sh" "$R/Start (Mac).command" 2>/dev/null || true

install_tools

say "Done!"
du -sh "$DEST"/* 2>/dev/null || true
cat <<EOF

  PDF maps:       $DEST/maps/
  Route planner:  double-click one of these on the drive:
                    routing/Start (Mac).command
                    routing/start-windows.bat
                    routing/start-mac-linux.sh   (Linux)
                  then use http://localhost:8989 – works with no internet.
EOF
