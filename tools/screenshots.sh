#!/usr/bin/env bash
# Regenerates docs/screenshots/*.png from the real Koin window, in Breeze Light
# and Breeze Dark, English interface, with fictional sample data created in a
# throwaway home folder. Your own Koin data and settings are never read.
# Usage: tools/screenshots.sh
set -euo pipefail

repo="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
out="$repo/docs/screenshots"
mkdir -p "$out"

for scheme in BreezeLight BreezeDark; do
  tmp="$(mktemp -d /tmp/koin-shots.XXXXXX)"
  trap 'rm -rf "$tmp"' EXIT
  mkdir -p "$tmp/.config" "$tmp/.local/share" "$tmp/.cache" "$tmp/run" "$tmp/Documents"
  chmod 700 "$tmp/run"
  icons=breeze; suffix=""
  if [ "$scheme" = BreezeDark ]; then icons=breeze-dark; suffix="-dark"; fi
  {
    cat "/usr/share/color-schemes/$scheme.colors"
    printf '\n[Icons]\nTheme=%s\n\n[General]\nColorScheme=%s\nfont=Noto Sans,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n\n[KDE]\nwidgetStyle=Breeze\n' "$icons" "$scheme"
  } > "$tmp/.config/kdeglobals"
  env -i HOME="$tmp" PATH=/usr/bin:/bin USER="${USER:-user}" \
    LANG=en_US.UTF-8 LANGUAGE=en LC_ALL=en_US.UTF-8 TZ="${TZ:-UTC}" \
    XDG_CONFIG_HOME="$tmp/.config" XDG_DATA_HOME="$tmp/.local/share" XDG_CACHE_HOME="$tmp/.cache" XDG_RUNTIME_DIR="$tmp/run" \
    XDG_DATA_DIRS="/usr/local/share:/usr/share" XDG_DOCUMENTS_DIR="$tmp/Documents" \
    QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=kde KOIN_NO_KEYRING=1 \
    dbus-run-session -- /usr/bin/python3 "$repo/tools/screenshot_capture.py" "$repo" "$out" "$suffix" 2>/dev/null | grep '^saved' || true
  rm -rf "$tmp"
  trap - EXIT
done
if command -v magick >/dev/null 2>&1; then
  for f in "$out"/*.png; do magick "$f" -strip "$f"; done
fi
