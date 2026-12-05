#!/usr/bin/env bash
# Extracts the translatable strings (tr() in Python, qsTr() in QML) into
# koin/translations/*.ts and compiles them to the .qm files loaded at runtime.
# Needs Qt 6 Linguist tools (lupdate/lrelease: qt6-tools on Arch,
# qt6-l10n-tools on Debian/Ubuntu). The .qm files are committed, so users never
# need these tools.
# Usage: tools/update-translations.sh [--release-only]
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo"

find_tool() {
  local name="$1" c
  for c in "pyside6-$name" "/usr/lib/qt6/bin/$name" "/usr/lib/x86_64-linux-gnu/qt6/bin/$name" "/usr/lib64/qt6/bin/$name" "$name-qt6" "$name"; do
    if command -v "$c" >/dev/null 2>&1; then
      echo "$c"
      return 0
    fi
  done
  echo "error: $name (Qt 6 Linguist tools) not found" >&2
  return 1
}

lrelease="$(find_tool lrelease)"
if [ "${1:-}" != "--release-only" ]; then
  lupdate="$(find_tool lupdate)"
  for ts in koin/translations/koin_*.ts; do
    "$lupdate" -silent -locations none -no-obsolete koin/*.py koin/qml/*.qml -ts "$ts"
  done
fi
for ts in koin/translations/koin_*.ts; do
  "$lrelease" -silent "$ts" -qm "${ts%.ts}.qm"
done
echo "Translations updated: $(ls koin/translations/*.qm | tr '\n' ' ')"
