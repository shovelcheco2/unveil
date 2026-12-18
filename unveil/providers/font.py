import subprocess
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gio, Gtk, Pango, PangoCairo

from unveil.core import worker
from unveil.core.fileinfo import PreviewError

SIZE = (720, 520)
SAMPLE = "A rápida raposa marrom pula sobre o cão preguiçoso."
GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz\n0123456789 !?&@%(){}"
POINTS = (12, 18, 24, 36, 48)


@dataclass(frozen=True)
class FontPreview:
    font_map: PangoCairo.FontMap
    family: str
    style: str

    size = SIZE

    def widget(self, _fit):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=24,
                      margin_bottom=24, margin_start=28, margin_end=28)
        box.set_font_map(self.font_map)
        box.append(self._label(f"{self.family} {self.style}".strip(), 30))
        box.append(self._label(GLYPHS, 20))
        for points in POINTS:
            box.append(self._label(SAMPLE, points))
        return Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER)

    def _label(self, text, points):
        # Built in parts: a family like "Noto Sans 3" would be misread by from_string.
        description = Pango.FontDescription.from_string(self.style)
        description.set_family(self.family)
        description.set_size(points * Pango.SCALE)
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_font_desc_new(description))
        return Gtk.Label(label=text, attributes=attributes, xalign=0, wrap=True,
                         selectable=False)


def scan(path):
    result = subprocess.run(["fc-scan", "--format", "%{family[0]}|%{style[0]}\n", "--", path],
                            capture_output=True, text=True, timeout=5)
    first = result.stdout.splitlines()[0] if result.stdout else ""
    family, _, style = first.partition("|")
    if result.returncode != 0 or not family:
        raise PreviewError("Não foi possível ler a fonte. O arquivo pode estar corrompido.")
    return family, style


def load_font(info, cancellable):
    path = info.file.get_path()
    family, style = scan(path)
    worker.check(cancellable)
    font_map = PangoCairo.FontMap.new()
    if not font_map.add_font_file(path):
        raise PreviewError("Não foi possível carregar a fonte.")
    return FontPreview(font_map, family, "" if style.lower() in ("regular", "normal", "book") else style)


def is_font(content_type):
    mime = Gio.content_type_get_mime_type(content_type) or ""
    return mime.startswith("font/") or mime.startswith("application/x-font-")


class FontProvider:
    def can_handle(self, info):
        return info.kind == Gio.FileType.REGULAR and is_font(info.content_type)

    def load(self, info, cancellable, callback):
        worker.run(lambda c: load_font(info, c), cancellable, callback)
