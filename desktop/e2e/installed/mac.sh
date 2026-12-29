#!/bin/bash
# mac.sh DMG FOLDER: what a person gets who downloads the Mac app. It is copied
# out of the image, started, given a name, taken through its views and quit.
# WKWebView cannot be driven from outside, so this types as a person would and
# leaves pictures in FOLDER. Only on GitHub: it types into whatever is in front.
set -euo pipefail
[ -n "${CI:-}" ] || { echo "only on GitHub"; exit 1; }
dmg=$1; out=$2; app="$HOME/Applications/ResistaMet.app"
mkdir -p "$out" "$HOME/Applications"
hdiutil attach -nobrowse -readonly -mountpoint "$RUNNER_TEMP/installed" "$dmg"
cp -R "$RUNNER_TEMP/installed/ResistaMet.app" "$app"
hdiutil detach "$RUNNER_TEMP/installed"

backend() { pgrep -f "$app/Contents/Resources/resistamet-api" > /dev/null; }
shell() { pgrep -f "$app/Contents/MacOS/" > /dev/null; }
wait_for() { # SECONDS WHAT COMMAND...
  local left=$1 what=$2; shift 2
  until "$@"; do left=$((left - 1)); [ $left -gt 0 ] || { echo "::error::$what"; return 1; }; sleep 1; done
}
type_in() { osascript -e 'tell application "System Events"' -e "$1" -e 'end tell'; }
# What WebKit draws with, in a process of its own, which belongs to launchd.
drawing() { top -l 1 -o mem -stats pid,command,mem | grep -i "webkit" || true; }

open "$app"
wait_for 150 "The backend did not start" backend
sleep 20
screencapture -x "$out/mac-1-first-start.png"
type_in 'keystroke "Ada"'; type_in 'key code 36'; sleep 2
type_in 'keystroke "film 3"'; sleep 1
screencapture -x "$out/mac-2-ready.png"

echo "before the views:"; drawing
for changes in 210 420; do
  for _ in $(seq 1 30); do
    for digit in 1 2 3 4 5 6 7; do type_in "keystroke \"$digit\" using command down"; sleep 0.2; done
  done
  echo "after $changes changes of view:"; drawing
done
screencapture -x "$out/mac-3-after-the-views.png"

osascript -e "tell application \"$app\" to quit"
gone() { ! shell && ! backend; }
wait_for 30 "The app or its backend was still there after Quit" gone
echo "Started, used and quit."
