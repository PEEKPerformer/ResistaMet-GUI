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
# Press what VoiceOver would call $1. WebKit tells what there is only once
# somebody has asked, so the first question finds an empty window.
press() { for _ in 1 2 3; do press_once "$1" && return; sleep 2; done; return 1; }
press_once() {
  osascript -l JavaScript - "$1" <<'JS'
function run([name]) {
  const app = Application("System Events").processes.whose({ frontmost: true })[0];
  const names = [];
  const found = app.windows[0].entireContents().find((e) => {
    try {
      if (!/Button|CheckBox/.test(e.role())) return false;
      const own = [e.title(), e.description(), e.name()].filter(Boolean).join("/");
      names.push(own);
      return own.includes(name);
    } catch { return false; }
  });
  if (!found) throw new Error(`nothing is called ${name}, only ${names.join(", ")}`);
  found.actions["AXPress"].perform();
}
JS
}
# What the page and what draws it take. They are processes of their own, which
# belong to launchd.
drawing() {
  local pid name
  ps -axo pid=,comm= | grep -E "com.apple.WebKit.(GPU|WebContent)$" | while read -r pid name; do
    echo "  ${name##*.} $(top -l 1 -pid "$pid" -stats mem | tail -1)"
  done
}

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
screencapture -x "$out/mac-3-after-the-views.png"   # Results, the seventh

# An hour of measuring is the ordinary use, with the screen asleep for most of it.
measure() {
  press "Settings" && sleep 2 && press "Practice without an instrument" || return 1
  sleep 5
  type_in 'keystroke "1" using command down'; sleep 2
  # The first press only hands Start the focus, and it takes none in the moment after.
  press "Start" && sleep 3 && press "Start" && sleep 5 && press "Circuit" || return 1
  local minute
  for minute in $(seq 1 "${MINUTES:-2}"); do
    sleep 60; echo "after $minute min of measuring:"; drawing
  done
  screencapture -x "$out/mac-4-running.png"
  pmset displaysleepnow
  for minute in $(seq 1 "${MINUTES:-2}"); do
    sleep 60; echo "after $minute min more with the screen asleep:"; drawing
  done
  caffeinate -u -t 2
}
measure || echo "::warning::No run could be started from outside; its memory was not measured"
screencapture -x "$out/mac-5-the-end.png"

osascript -e "tell application \"$app\" to quit"
gone() { ! shell && ! backend; }
wait_for 30 "The app or its backend was still there after Quit" gone
echo "Started, used and quit."
