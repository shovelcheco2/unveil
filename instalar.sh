#!/usr/bin/env bash
set -euo pipefail

APP_ID="io.github.shovelcheco2.Unveil"
TARBALL="https://github.com/shovelcheco2/unveil/archive/refs/heads/main.tar.gz"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
BIN="$HOME/.local/bin"
SCRIPT="$DATA/nautilus/scripts/Unveil"
PREVIEWER="$DATA/dbus-1/services/org.gnome.NautilusPreviewer.service"
AUTOSTART="$CONFIG/autostart/$APP_ID.desktop"

stop_running() {
  gapplication action "$APP_ID" quit 2>/dev/null || return 0
  for _ in $(seq 20); do
    gdbus call --session -d org.freedesktop.DBus -o /org/freedesktop/DBus \
      -m org.freedesktop.DBus.NameHasOwner "$APP_ID" 2>/dev/null | grep -q true || return 0
    sleep 0.1
  done
}

if [[ "${1:-}" == "--remover" ]]; then
  stop_running
  rm -rf "$DATA/unveil"
  rm -f "$BIN/unveil" "$SCRIPT" "$PREVIEWER" "$AUTOSTART" \
        "$DATA/applications/$APP_ID.desktop" \
        "$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"
  update-desktop-database "$DATA/applications" 2>/dev/null || true
  echo "Unveil removido."
  exit 0
fi

deps_ok() {
  /usr/bin/python3 - 2>/dev/null <<'PY'
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gly", "2")
gi.require_version("Poppler", "0.18")
gi.require_version("GtkSource", "5")
gi.require_version("Rsvg", "2.0")
gi.require_foreign("cairo")
from gi.repository import Adw, Gly, Gtk, GtkSource, Poppler, Rsvg
assert (Gtk.get_major_version(), Gtk.get_minor_version()) >= (4, 14)
assert (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 6)
PY
}

if ! deps_ok; then
  . /etc/os-release 2>/dev/null || true
  echo "Faltam dependências: PyGObject com Cairo, GTK 4.14+, libadwaita 1.6+, Glycin 2, Poppler, GtkSourceView 5 e librsvg. Instale com:" >&2
  case " ${ID:-} ${ID_LIKE:-} " in
    *" debian "*|*" ubuntu "*) echo "  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gly-2 gir1.2-poppler-0.18 gir1.2-gtksource-5 gir1.2-rsvg-2.0" >&2 ;;
    *" fedora "*) echo "  sudo dnf install python3-gobject gtk4 libadwaita glycin-libs poppler-glib gtksourceview5 librsvg2" >&2 ;;
    *" arch "*) echo "  sudo pacman -S python-gobject python-cairo gtk4 libadwaita glycin poppler-glib gtksourceview5 librsvg" >&2 ;;
    *) echo "  (veja a seção Requisitos do README)" >&2 ;;
  esac
  echo "Depois rode este instalador de novo." >&2
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [[ ! -d "$SRC/unveil" ]]; then
  SRC="$(mktemp -d)"
  trap 'rm -rf "$SRC"' EXIT
  curl -fsSL "$TARBALL" | tar xz -C "$SRC" --strip-components=1
fi

stop_running
rm -rf "$DATA/unveil"
mkdir -p "$DATA/unveil"
cp -r "$SRC/unveil" "$DATA/unveil/"
find "$DATA/unveil" -name __pycache__ -prune -exec rm -rf {} +
install -Dm755 "$SRC/unveil.sh" "$BIN/unveil"
install -Dm755 "$SRC/integrations/nautilus/Unveil" "$SCRIPT"
install -Dm644 "$SRC/$APP_ID.desktop" "$DATA/applications/$APP_ID.desktop"
install -Dm644 "$SRC/$APP_ID.svg" "$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"

mkdir -p "$(dirname "$PREVIEWER")" "$(dirname "$AUTOSTART")"
cat > "$PREVIEWER" <<SERVICE
[D-BUS Service]
Name=org.gnome.NautilusPreviewer
Exec=$BIN/unveil --gapplication-service
SERVICE
cat > "$AUTOSTART" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Unveil
Exec=$BIN/unveil --gapplication-service
NoDisplay=true
DESKTOP

update-desktop-database "$DATA/applications" 2>/dev/null || true
nohup "$BIN/unveil" --gapplication-service >/dev/null 2>&1 &

echo "Unveil instalado e iniciado junto com a sessão."
echo "No Nautilus: selecione um arquivo e aperte Espaço."
echo "No terminal: unveil ARQUIVO…"
