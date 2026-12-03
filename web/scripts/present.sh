#!/usr/bin/env bash
# Presentation mode for recording the demo video (لو-۷): the app's own ?present=1 mode (125% zoom, technical details
# hidden, starts from home; لو-۱۱), in a browser with no toolbar and a fresh profile (no extensions, no bookmarks bar,
# no saved logins), on a freshly reset demo.
#
#   web/scripts/present.sh chrome  https://<domain>      # Chrome/Chromium, app window without toolbar
#   web/scripts/present.sh firefox https://<domain>      # Firefox, kiosk (full screen; Alt+F4 / Cmd+Q to leave)
#
# Before EVERY take, on the server: `make demo` (resets data and restarts api+worker). Then run this.
# The page zooms itself, so the browser stays at ZOOM=1 by default (raise it only for a small or HiDPI-less screen);
# WINDOW=1920,1080. Close the window to end; the temporary profile is deleted.
set -euo pipefail

browser="${1:-chrome}"
url="${2:-http://localhost:3000}"
# turn the app's presentation mode on (it starts from the home page whatever the path)
case "$url" in *present=*) ;; *\?*) url="$url&present=1" ;; *) url="${url%/}/?present=1" ;; esac
zoom="${ZOOM:-1}"
window="${WINDOW:-1920,1080}"
profile="$(mktemp -d -t aegis-present-XXXXXX)"
trap 'rm -rf "$profile"' EXIT

case "$browser" in
  chrome)
    bin="$(command -v google-chrome || command -v google-chrome-stable || command -v chromium || command -v chromium-browser || true)"
    if [[ -z "$bin" && -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]]; then
      bin="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    fi
    [[ -n "$bin" ]] || { echo "Chrome not found" >&2; exit 1; }
    "$bin" --user-data-dir="$profile" --no-first-run --no-default-browser-check --disable-extensions \
      --disable-features=Translate --disable-notifications --force-device-scale-factor="$zoom" \
      --window-position=0,0 --window-size="$window" --app="$url"
    ;;
  firefox)
    bin="$(command -v firefox || true)"
    if [[ -z "$bin" && -x "/Applications/Firefox.app/Contents/MacOS/firefox" ]]; then bin="/Applications/Firefox.app/Contents/MacOS/firefox"; fi
    [[ -n "$bin" ]] || { echo "Firefox not found" >&2; exit 1; }
    cat > "$profile/user.js" <<PREFS
user_pref("layout.css.devPixelsPerPx", "$zoom");
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.translations.automaticallyPopup", false);
user_pref("dom.webnotifications.enabled", false);
PREFS
    "$bin" --profile "$profile" --no-remote --kiosk "$url"
    ;;
  *)
    echo "usage: $0 chrome|firefox <url>" >&2
    exit 2
    ;;
esac
