#!/bin/sh
# ---------------------------------------------------------------------------
#  Update EVERYTHING on the drive (needs internet; ~every 6 months is plenty):
#    0. the scripts themselves  (only if tools/self-update.conf names where to get them)
#    1. maps, services directory and route planner      (setup-offline-maps.sh --update)
#    2. library, readers, apps and the AI assistant     (setup-library.sh --update)
#  Each step only downloads what changed. Close the route planner, library and
#  assistant first. Run from the drive:  "Update everything (Mac).command"
#  or  sh tools/update-all.sh
# ---------------------------------------------------------------------------
cd "$(dirname "$0")" || exit 1
TOOLS="$(pwd)"
DRIVE="$(cd ../.. && pwd)"

# ---- 0. self-update of the scripts (optional)
#  tools/self-update.conf can contain e.g.
#    SCRIPTS_URL=https://github.com/<you>/<repo>/archive/refs/heads/main.zip
#  (a zip that contains setup-offline-maps.sh, setup-library.sh and the rest of tools/)
SCRIPTS_URL=""
if [ -f "$TOOLS/self-update.conf" ]; then . "$TOOLS/self-update.conf"; fi
if [ -n "$SCRIPTS_URL" ] && [ "${SELF_UPDATED:-0}" != 1 ]; then
  echo "==> 0. Updating the scripts from $SCRIPTS_URL"
  tmp="$(mktemp -d 2>/dev/null || echo "${TMPDIR:-/tmp}/sp-offline-self-update")"
  mkdir -p "$tmp"
  if curl -fsL "$SCRIPTS_URL" -o "$tmp/scripts.zip" && unzip -oq "$tmp/scripts.zip" -d "$tmp/x"; then
    src="$(dirname "$(find "$tmp/x" -name setup-offline-maps.sh | head -1)")"
    if [ -f "$src/setup-offline-maps.sh" ] && [ -f "$src/setup-library.sh" ]; then
      cp -R "$src"/. "$TOOLS"/
      chmod +x "$TOOLS"/*.sh 2>/dev/null || true
      echo "    scripts updated – restarting with the new version"
      SELF_UPDATED=1 exec sh "$TOOLS/update-all.sh" "$@"
    fi
  fi
  echo "    (could not update the scripts – continuing with the current ones)"
fi

status=0
echo; echo "==> 1. Maps, services directory and route planner"
bash "$TOOLS/setup-offline-maps.sh" "$DRIVE" --update || { status=1; echo "!! maps update had a problem (the old maps are still on the drive)"; }

echo; echo "==> 2. Library, apps and AI assistant"
bash "$TOOLS/setup-library.sh" "$DRIVE" --update || { status=1; echo "!! library update had a problem (the old files are still on the drive)"; }

echo
if [ "$status" = 0 ]; then echo "All up to date."; else echo "Finished with warnings – scroll up for lines starting with !!"; fi
exit "$status"
