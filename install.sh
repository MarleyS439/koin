#!/usr/bin/env bash
# Koin installer for the current user (no root needed).
#
#   curl -fsSL https://raw.githubusercontent.com/MarleyS439/koin/main/install.sh | bash
#
# Options:
#   --dry-run     show what would be done, change nothing
#   --yes, -y     do not ask for confirmation
#   --uninstall   remove Koin (your financial data is kept)
#   --purge       with --uninstall: also delete your Koin data (asks you to type DELETE)
#   --source DIR  install from a local copy instead of downloading
#   --ref REF     branch or tag to download (default: main)
#   --help        show this help
#
# Files installed (all under ~/.local):
#   ~/.local/lib/koin/                         program files (+ private venv if needed)
#   ~/.local/bin/koin                          launcher
#   ~/.local/share/applications/io.github.marleys439.koin.desktop
#   ~/.local/share/icons/hicolor/scalable/apps/io.github.marleys439.koin*.svg
#   ~/.local/share/metainfo/io.github.marleys439.koin.metainfo.xml
# Your data stays in ~/.local/share/koink and is never touched by install or
# uninstall (only by --uninstall --purge after you confirm).
#
# The installer never runs sudo. If system packages are missing it prints the
# exact command for your distribution and stops.
set -euo pipefail

APP_ID="io.github.marleys439.koin"
REPO="MarleyS439/koin"
REF="main"
DRY_RUN=0
ASSUME_YES=0
ACTION="install"
PURGE=0
SOURCE_DIR=""

PREFIX="${KOIN_PREFIX:-$HOME/.local}"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
if [ -n "${KOIN_PREFIX:-}" ]; then DATA_HOME="$PREFIX/share"; fi
APP_DIR="$PREFIX/lib/koin"
BIN_DIR="$PREFIX/bin"
LAUNCHER="$BIN_DIR/koin"
DESKTOP_FILE="$DATA_HOME/applications/$APP_ID.desktop"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
METAINFO_FILE="$DATA_HOME/metainfo/$APP_ID.metainfo.xml"
USER_DATA="${HOME}/.local/share/koink"

if [ -t 1 ]; then B=$'\033[1m'; Y=$'\033[33m'; R=$'\033[31m'; N=$'\033[0m'; else B=""; Y=""; R=""; N=""; fi
say() { printf '%s\n' "$*"; }
info() { printf '  %s•%s %s\n' "$B" "$N" "$*"; }
warn() { printf '%swarning:%s %s\n' "$Y" "$N" "$*" >&2; }
die() { printf '%serror:%s %s\n' "$R" "$N" "$*" >&2; exit 1; }
run() {
  if [ "$DRY_RUN" = 1 ]; then printf '    [dry-run] %s\n' "$*"; else "$@"; fi
}

usage() { sed -n '2,27p' "${BASH_SOURCE[0]:-$0}" 2>/dev/null | sed 's/^# \{0,1\}//' || true; }

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    -y|--yes) ASSUME_YES=1 ;;
    --uninstall) ACTION="uninstall" ;;
    --purge) PURGE=1 ;;
    --source) shift; [ $# -gt 0 ] || die "--source needs a folder"; SOURCE_DIR="$1" ;;
    --ref) shift; [ $# -gt 0 ] || die "--ref needs a branch or tag"; REF="$1" ;;
    -h|--help)
      if [ -f "${BASH_SOURCE[0]:-}" ]; then usage; else
        say "Usage: install.sh [--dry-run] [--yes] [--uninstall [--purge]] [--source DIR] [--ref REF]"; fi
      exit 0 ;;
    *) die "unknown option: $1 (see --help)" ;;
  esac
  shift
done
[ "$PURGE" = 1 ] && [ "$ACTION" != "uninstall" ] && die "--purge only works together with --uninstall"
[ "$(id -u)" = 0 ] && die "run this as your normal user, not root: Koin installs into your home folder"

# Reads an answer from the terminal even when the script comes from a pipe.
ask() {
  local prompt="$1" answer=""
  if [ "$ASSUME_YES" = 1 ]; then return 0; fi
  if [ "$DRY_RUN" = 1 ]; then return 0; fi
  if [ -r /dev/tty ]; then
    printf '%s [y/N] ' "$prompt" > /dev/tty
    read -r answer < /dev/tty || answer=""
  else
    die "no terminal to ask for confirmation; run again with --yes"
  fi
  case "$answer" in y|Y|yes|YES|s|S|sim) return 0 ;; *) return 1 ;; esac
}

# ------------------------------------------------------------------ uninstall
do_uninstall() {
  say "Koin will be removed from $PREFIX:"
  for f in "$APP_DIR" "$LAUNCHER" "$DESKTOP_FILE" "$ICON_DIR/$APP_ID.svg" "$ICON_DIR/$APP_ID-symbolic.svg" "$METAINFO_FILE"; do
    if [ -e "$f" ]; then info "$f"; fi
  done
  if [ "$PURGE" = 1 ]; then
    say "Your Koin data will ALSO be deleted: $USER_DATA (ledger, settings, safety copies)."
    say "Backups saved in your backup folder and passwords in KWallet are not touched."
  else
    say "Your data in $USER_DATA is kept."
  fi
  ask "Continue?" || { say "Nothing changed."; exit 0; }
  if [ -f "$LAUNCHER" ] && ! grep -q "Koin launcher (install.sh)" "$LAUNCHER" 2>/dev/null; then
    warn "$LAUNCHER was not created by this installer; leaving it alone"
  else
    run rm -f "$LAUNCHER"
  fi
  run rm -rf "$APP_DIR"
  run rm -f "$DESKTOP_FILE" "$ICON_DIR/$APP_ID.svg" "$ICON_DIR/$APP_ID-symbolic.svg" "$METAINFO_FILE"
  if [ "$PURGE" = 1 ] && [ -d "$USER_DATA" ]; then
    local confirm=""
    if [ "$DRY_RUN" = 1 ]; then
      printf '    [dry-run] rm -rf %s (after typing DELETE)\n' "$USER_DATA"
    elif [ -r /dev/tty ]; then
      printf 'Type DELETE to permanently delete %s: ' "$USER_DATA" > /dev/tty
      read -r confirm < /dev/tty || confirm=""
      if [ "$confirm" = "DELETE" ]; then rm -rf -- "$USER_DATA"; say "Data deleted."; else say "Data kept."; fi
    else
      say "No terminal to confirm; your data was kept in $USER_DATA."
    fi
  fi
  refresh_caches
  say "Koin was removed."
}

refresh_caches() {
  command -v update-desktop-database >/dev/null 2>&1 && run update-desktop-database -q "$DATA_HOME/applications" 2>/dev/null || true
  command -v gtk-update-icon-cache >/dev/null 2>&1 && [ -f "$DATA_HOME/icons/hicolor/index.theme" ] && run gtk-update-icon-cache -q -t "$DATA_HOME/icons/hicolor" 2>/dev/null || true
  command -v kbuildsycoca6 >/dev/null 2>&1 && run kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
}

if [ "$ACTION" = "uninstall" ]; then do_uninstall; exit 0; fi

# ------------------------------------------------------------------ dependencies
distro_family() {
  local id="" like=""
  if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    id="${ID:-}"; like="${ID_LIKE:-}"
  fi
  case " $id $like " in
    *" arch "*|*archlinux*|*cachyos*|*endeavouros*|*manjaro*) echo arch ;;
    *" debian "*|*" ubuntu "*|*neon*) echo debian ;;
    *" fedora "*|*" rhel "*) echo fedora ;;
    *opensuse*|*" suse "*|*sles*) echo suse ;;
    *) echo unknown ;;
  esac
}

# Packages per distribution for: pyside6 kirigami desktop-style dialogs cryptography secret-tool notify-send
pkg_for() {
  local fam="$1" what="$2"
  case "$fam:$what" in
    arch:python3) echo python ;;
    debian:python3|fedora:python3|suse:python3) echo python3 ;;
    arch:pyside6) echo pyside6 ;;
    arch:kirigami) echo kirigami ;;
    arch:style) echo qqc2-desktop-style ;;
    arch:qtdecl) echo qt6-declarative ;;
    arch:crypto) echo python-cryptography ;;
    arch:secret) echo libsecret ;;
    arch:notify) echo libnotify ;;
    debian:pyside6) echo "python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets python3-pyside6.qtqml python3-pyside6.qtquick python3-pyside6.qtquickcontrols2" ;;
    debian:kirigami) echo qml6-module-org-kde-kirigami ;;
    debian:style) echo qml6-module-org-kde-desktop ;;
    debian:qtdecl) echo "qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtquick-dialogs qml6-module-qtquick-templates qml6-module-qtqml-workerscript" ;;
    debian:crypto) echo python3-cryptography ;;
    debian:secret) echo libsecret-tools ;;
    debian:notify) echo libnotify-bin ;;
    fedora:pyside6) echo python3-pyside6 ;;
    fedora:kirigami) echo kf6-kirigami ;;
    fedora:style) echo kf6-qqc2-desktop-style ;;
    fedora:qtdecl) echo qt6-qtdeclarative ;;
    fedora:crypto) echo python3-cryptography ;;
    fedora:secret) echo libsecret ;;
    fedora:notify) echo libnotify ;;
    suse:pyside6) echo python3-pyside6 ;;
    suse:kirigami) echo kf6-kirigami-imports ;;
    suse:style) echo kf6-qqc2-desktop-style ;;
    suse:qtdecl) echo qt6-declarative-imports ;;
    suse:crypto) echo python3-cryptography ;;
    suse:secret) echo libsecret-tools ;;
    suse:notify) echo libnotify-tools ;;
    *) echo "" ;;
  esac
}

install_cmd() {
  case "$1" in
    arch) echo "sudo pacman -S --needed" ;;
    debian) echo "sudo apt install" ;;
    fedora) echo "sudo dnf install" ;;
    suse) echo "sudo zypper install" ;;
    *) echo "" ;;
  esac
}

PYTHON="$(command -v python3 || true)"
FAMILY="$(distro_family)"
MISSING_REQUIRED=()
MISSING_OPTIONAL=()
NEED_VENV=0

qml_module_dir() {
  # Prints the folder of a QML module (e.g. org/kde/kirigami) if found.
  local rel="$1" d
  local dirs=()
  if [ -n "$PYTHON" ]; then
    d="$("$PYTHON" -c 'from PySide6.QtCore import QLibraryInfo as L; print(L.path(L.LibraryPath.QmlImportsPath))' 2>/dev/null || true)"
    [ -n "$d" ] && dirs+=("$d")
  fi
  dirs+=(/usr/lib/qt6/qml /usr/lib64/qt6/qml /usr/lib/x86_64-linux-gnu/qt6/qml /usr/lib/aarch64-linux-gnu/qt6/qml /usr/lib64/qt6/qml)
  if [ -n "${QML_IMPORT_PATH:-}" ]; then
    local extra=()
    IFS=: read -r -a extra <<< "$QML_IMPORT_PATH"
    dirs+=("${extra[@]}")
  fi
  for d in "${dirs[@]}"; do
    if [ -f "$d/$rel/qmldir" ]; then echo "$d/$rel"; return 0; fi
  done
  return 1
}

check_deps() {
  if [ -z "$PYTHON" ]; then MISSING_REQUIRED+=("python3"); return; fi
  if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    die "Python 3.11 or newer is needed (found $("$PYTHON" -V 2>&1))"
  fi
  "$PYTHON" -c 'import PySide6.QtQml, PySide6.QtQuick, PySide6.QtWidgets' >/dev/null 2>&1 || MISSING_REQUIRED+=("pyside6")
  qml_module_dir org/kde/kirigami >/dev/null || MISSING_REQUIRED+=("kirigami")
  qml_module_dir QtQuick/Dialogs >/dev/null || MISSING_REQUIRED+=("qtdecl")
  qml_module_dir org/kde/desktop >/dev/null || MISSING_OPTIONAL+=("style")
  if ! "$PYTHON" -c 'import cryptography.hazmat.primitives.ciphers.aead' >/dev/null 2>&1; then
    if "$PYTHON" -c 'import venv, ensurepip' >/dev/null 2>&1; then NEED_VENV=1; else MISSING_REQUIRED+=("crypto"); fi
  fi
  command -v secret-tool >/dev/null 2>&1 || MISSING_OPTIONAL+=("secret")
  command -v notify-send >/dev/null 2>&1 || MISSING_OPTIONAL+=("notify")
}

describe() {
  case "$1" in
    python3) echo "Python 3.11+" ;;
    pyside6) echo "PySide6 (Qt for Python, Qt 6.6+)" ;;
    kirigami) echo "KDE Kirigami (QML module org.kde.kirigami)" ;;
    qtdecl) echo "Qt Quick Controls/Dialogs QML modules" ;;
    style) echo "KDE desktop style for Qt Quick (qqc2-desktop-style) - recommended, Koin looks plain without it" ;;
    crypto) echo "Python cryptography (encrypted backups)" ;;
    secret) echo "secret-tool (libsecret) - stores SMTP/backup passwords in KWallet" ;;
    notify) echo "notify-send (libnotify) - desktop notifications" ;;
  esac
}

print_pkg_command() {
  local items=("$@") pkgs="" p
  for p in "${items[@]}"; do pkgs="$pkgs $(pkg_for "$FAMILY" "$p")"; done
  local cmd; cmd="$(install_cmd "$FAMILY")"
  if [ -n "$cmd" ] && [ -n "${pkgs// /}" ]; then
    say "    $cmd$pkgs"
    [ "$FAMILY" = debian ] && say "    (package names can differ between Debian/Ubuntu releases; KDE neon and Ubuntu 24.10+ ship them)"
    [ "$FAMILY" = suse ] && say "    (on openSUSE Leap the Qt 6 / KF6 packages may need a newer release or the KDE repositories)"
  else
    say "    Install with your package manager: ${items[*]}"
  fi
}

# ------------------------------------------------------------------ source
TMP_DIR=""
cleanup() { if [ -n "$TMP_DIR" ]; then rm -rf "$TMP_DIR"; fi; }
trap cleanup EXIT

script_dir=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
if [ -z "$SOURCE_DIR" ] && [ -n "$script_dir" ] && [ -f "$script_dir/koin/main.py" ]; then
  SOURCE_DIR="$script_dir"
fi
DOWNLOAD_URL="https://github.com/$REPO/archive/refs/heads/$REF.tar.gz"
case "$REF" in v[0-9]*) DOWNLOAD_URL="https://github.com/$REPO/archive/refs/tags/$REF.tar.gz" ;; esac

check_deps

VERSION="?"
if [ -n "$SOURCE_DIR" ]; then
  [ -f "$SOURCE_DIR/koin/main.py" ] || die "$SOURCE_DIR does not look like a Koin source folder"
  VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SOURCE_DIR/koin/__init__.py")"
fi

say "Koin installer"
if [ -n "$SOURCE_DIR" ]; then
  say "Source: $SOURCE_DIR (version $VERSION)"
else
  say "Source: $DOWNLOAD_URL"
fi
say "This will:"
info "copy the program to $APP_DIR (replacing an older copy)"
if [ "$NEED_VENV" = 1 ]; then info "create a private Python environment in $APP_DIR/venv and install 'cryptography' into it with pip (uses system PySide6/Qt/Kirigami)"; fi
LAUNCHER_FOREIGN=0
if [ -f "$LAUNCHER" ] && ! grep -q "Koin launcher (install.sh)" "$LAUNCHER" 2>/dev/null; then
  LAUNCHER_FOREIGN=1
  info "create the launcher $LAUNCHER (the existing file is kept as $LAUNCHER.bak)"
else
  info "create the launcher $LAUNCHER"
fi
info "add the menu entry $DESKTOP_FILE"
info "add the icon to $ICON_DIR and the AppStream metadata to $DATA_HOME/metainfo"
say "Your data (${USER_DATA}) is not touched. Nothing is installed system-wide and sudo is never used."

if [ ${#MISSING_REQUIRED[@]} -gt 0 ]; then
  say ""
  say "Missing required system packages:"
  for m in "${MISSING_REQUIRED[@]}"; do info "$(describe "$m")"; done
  all=("${MISSING_REQUIRED[@]}")
  if [ ${#MISSING_OPTIONAL[@]} -gt 0 ]; then all+=("${MISSING_OPTIONAL[@]}"); fi
  say "Install them with:"
  print_pkg_command "${all[@]}"
  say "Then run this installer again."
  if [ "$DRY_RUN" = 1 ]; then say "[dry-run] stopping here; nothing was changed."; exit 0; fi
  exit 1
fi
if [ ${#MISSING_OPTIONAL[@]} -gt 0 ]; then
  say ""
  say "Optional packages not found (Koin works without them):"
  for m in "${MISSING_OPTIONAL[@]}"; do info "$(describe "$m")"; done
  say "To add them:"
  print_pkg_command "${MISSING_OPTIONAL[@]}"
fi
say ""

ask "Install Koin now?" || { say "Nothing changed."; exit 0; }

if [ -z "$SOURCE_DIR" ]; then
  command -v curl >/dev/null 2>&1 || die "curl is needed to download Koin"
  TMP_DIR="$(mktemp -d)"
  if [ "$DRY_RUN" = 1 ]; then
    say "    [dry-run] download $DOWNLOAD_URL and extract it"
    SOURCE_DIR="$TMP_DIR/koin-src"
  else
    say "Downloading…"
    curl -fsSL "$DOWNLOAD_URL" -o "$TMP_DIR/koin.tar.gz" || die "download failed: $DOWNLOAD_URL"
    mkdir -p "$TMP_DIR/koin-src"
    tar -xzf "$TMP_DIR/koin.tar.gz" -C "$TMP_DIR/koin-src" --strip-components=1
    SOURCE_DIR="$TMP_DIR/koin-src"
    [ -f "$SOURCE_DIR/koin/main.py" ] || die "the download does not contain Koin"
    VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SOURCE_DIR/koin/__init__.py")"
  fi
fi

# ------------------------------------------------------------------ install
STAGE="$APP_DIR.new"
run rm -rf "$STAGE"
run mkdir -p "$STAGE/koin/qml" "$STAGE/koin/translations" "$STAGE/koin/data"
run cp "$SOURCE_DIR"/koin/*.py "$STAGE/koin/"
run cp "$SOURCE_DIR"/koin/qml/*.qml "$STAGE/koin/qml/"
run cp "$SOURCE_DIR"/koin/translations/*.qm "$STAGE/koin/translations/"
run cp "$SOURCE_DIR/data/$APP_ID.svg" "$SOURCE_DIR/data/$APP_ID-symbolic.svg" "$STAGE/koin/data/"
run cp "$SOURCE_DIR/LICENSE" "$STAGE/LICENSE"

PY_RUN="$PYTHON"
if [ "$NEED_VENV" = 1 ]; then
  say "Creating the private Python environment (this downloads 'cryptography' from PyPI)…"
  run "$PYTHON" -m venv --system-site-packages "$STAGE/venv"
  run "$STAGE/venv/bin/python" -m pip install --quiet --disable-pip-version-check "cryptography>=41"
  PY_RUN="$APP_DIR/venv/bin/python"
fi

if [ "$DRY_RUN" = 1 ]; then
  say "    [dry-run] replace $APP_DIR with the new copy"
else
  rm -rf "$APP_DIR.old"
  if [ -d "$APP_DIR" ]; then mv "$APP_DIR" "$APP_DIR.old"; fi
  mv "$STAGE" "$APP_DIR"
  rm -rf "$APP_DIR.old"
  if [ "$NEED_VENV" = 1 ]; then
    # venv scripts contain the staging path; recreate them in place
    "$PYTHON" -m venv --system-site-packages --upgrade "$APP_DIR/venv" >/dev/null
  fi
fi

run mkdir -p "$BIN_DIR" "$(dirname "$DESKTOP_FILE")" "$ICON_DIR" "$(dirname "$METAINFO_FILE")"
if [ "$LAUNCHER_FOREIGN" = 1 ]; then run cp -p "$LAUNCHER" "$LAUNCHER.bak"; fi
if [ "$DRY_RUN" = 1 ]; then
  say "    [dry-run] write $LAUNCHER"
else
  cat > "$LAUNCHER" <<EOF_LAUNCHER
#!/bin/sh
# Koin launcher (install.sh) - version $VERSION
PYTHONPATH="$APP_DIR\${PYTHONPATH:+:\$PYTHONPATH}" exec "$PY_RUN" -m koin.main "\$@"
EOF_LAUNCHER
  chmod 755 "$LAUNCHER"
fi
run install -m 644 "$SOURCE_DIR/data/$APP_ID.svg" "$ICON_DIR/$APP_ID.svg"
run install -m 644 "$SOURCE_DIR/data/$APP_ID-symbolic.svg" "$ICON_DIR/$APP_ID-symbolic.svg"
run install -m 644 "$SOURCE_DIR/data/$APP_ID.metainfo.xml" "$METAINFO_FILE"
if [ "$DRY_RUN" = 1 ]; then
  say "    [dry-run] write $DESKTOP_FILE (Exec=$LAUNCHER)"
else
  sed -e "s|^Exec=koin$|Exec=$LAUNCHER|" -e "s|^TryExec=koin$|TryExec=$LAUNCHER|" \
    "$SOURCE_DIR/data/$APP_ID.desktop" > "$DESKTOP_FILE"
  chmod 644 "$DESKTOP_FILE"
fi
refresh_caches

if [ "$DRY_RUN" = 1 ]; then
  say "[dry-run] done; nothing was changed."
  exit 0
fi
say "Koin $VERSION is installed. Open it from the application menu or run: koin"
for legacy in "$DATA_HOME/applications/org.kde.koin.desktop" "$DATA_HOME/applications/koin.desktop"; do
  if [ -f "$legacy" ]; then
    say "Note: an older Koin menu entry exists ($legacy). Remove it to avoid a duplicate: rm '$legacy'"
  fi
done
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) say "Note: $BIN_DIR is not in your PATH; the menu entry works anyway." ;; esac
say "To remove it later: curl -fsSL https://raw.githubusercontent.com/$REPO/main/install.sh | bash -s -- --uninstall"
