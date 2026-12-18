from dataclasses import dataclass

import gi

gi.require_version("Adw", "1")
gi.require_version("GtkSource", "5")
from gi.repository import Adw, Gio, Gtk, GtkSource, Pango

from unveil.core import worker

# Enough for a preview; reading a multi-gigabyte log would only waste memory.
MAX_BYTES = 512 * 1024
SIZE = (760, 560)


@dataclass(frozen=True)
class TextPreview:
    text: str
    truncated: bool
    name: str
    content_type: str

    size = SIZE

    def widget(self, _fit):
        GtkSource.init()
        buffer = GtkSource.Buffer(text=self.text, highlight_syntax=True)
        languages = GtkSource.LanguageManager.get_default()
        buffer.set_language(languages.guess_language(self.name, self.content_type))
        schemes = GtkSource.StyleSchemeManager.get_default()
        dark = Adw.StyleManager.get_default().get_dark()
        buffer.set_style_scheme(schemes.get_scheme("Adwaita-dark" if dark else "Adwaita"))
        view = GtkSource.View(buffer=buffer, editable=False, cursor_visible=False,
                              monospace=True, show_line_numbers=True,
                              wrap_mode=Gtk.WrapMode.WORD_CHAR,
                              top_margin=12, bottom_margin=12, left_margin=6, right_margin=12)
        scroll = Gtk.ScrolledWindow(child=view, vexpand=True)
        if not self.truncated:
            return scroll
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(scroll)
        box.append(Gtk.Label(label="Mostrando só o começo do arquivo.", margin_top=6,
                             margin_bottom=6, css_classes=["dim-label", "caption"],
                             ellipsize=Pango.EllipsizeMode.END))
        return box


def read(info, cancellable):
    stream = info.file.read(cancellable)
    try:
        data = stream.read_bytes(MAX_BYTES + 1, cancellable).get_data()
    finally:
        stream.close(None)
    truncated = len(data) > MAX_BYTES
    data = data[:MAX_BYTES]
    if b"\0" in data:
        return None
    text = data.decode("utf-8", errors="replace")
    if truncated:
        text = text.rsplit("\n", 1)[0]
    return TextPreview(text, truncated, info.name, info.content_type)


class TextProvider:
    def can_handle(self, info):
        return info.kind == Gio.FileType.REGULAR and Gio.content_type_is_a(info.content_type, "text/plain")

    def load(self, info, cancellable, callback):
        worker.run(lambda c: read(info, c), cancellable, callback)
