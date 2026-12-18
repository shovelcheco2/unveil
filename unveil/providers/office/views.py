from dataclasses import dataclass

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk, Pango

from unveil.providers.office.parsing import TABLE
from unveil.providers.text import with_note

HEADINGS = {1: 1.6, 2: 1.35, 3: 1.15}


def column_name(index):
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(ord("A") + rest) + name
    return name


@dataclass(frozen=True)
class DocumentPreview:
    blocks: tuple[tuple[int, str | tuple[tuple[str, ...], ...]], ...]
    truncated: bool

    size = (760, 640)

    def widget(self, _fit):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=28,
                       margin_bottom=28, margin_start=40, margin_end=40)
        paragraphs = []
        for level, content in self.blocks:
            if level != TABLE:
                paragraphs.append((level, content))
                continue
            if paragraphs:
                page.append(self._text(paragraphs))
                paragraphs = []
            page.append(self._table(content))
        if paragraphs:
            page.append(self._text(paragraphs))
        scroll = Gtk.ScrolledWindow(child=page, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        return with_note(scroll, "Mostrando só o começo do documento.") if self.truncated else scroll

    @staticmethod
    def _text(paragraphs):
        buffer = Gtk.TextBuffer()
        for level, scale in HEADINGS.items():
            buffer.create_tag(f"h{level}", scale=scale, weight=Pango.Weight.BOLD,
                              pixels_above_lines=12)
        buffer.create_tag("h", weight=Pango.Weight.BOLD, pixels_above_lines=8)
        end = buffer.get_end_iter()
        for index, (level, text) in enumerate(paragraphs):
            text = text if index == len(paragraphs) - 1 else text + "\n"
            if level == 0:
                buffer.insert(end, text)
            else:
                buffer.insert_with_tags_by_name(end, text, f"h{level}" if level in HEADINGS else "h")
        return Gtk.TextView(buffer=buffer, editable=False, cursor_visible=False,
                            wrap_mode=Gtk.WrapMode.WORD_CHAR, pixels_below_lines=8,
                            css_classes=["unveil-page"])

    @staticmethod
    def _table(rows):
        grid = Gtk.Grid(css_classes=["unveil-table"], halign=Gtk.Align.START)
        width = max(len(row) for row in rows)
        for number, row in enumerate(rows):
            for column in range(width):
                text = row[column] if column < len(row) else ""
                grid.attach(Gtk.Label(label=text, xalign=0, yalign=0, wrap=True,
                                      wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=36,
                                      selectable=True, hexpand=True),
                            column, number, 1, 1)
        grid.set_margin_top(4)
        grid.set_margin_bottom(8)
        return grid


@dataclass(frozen=True)
class SheetsPreview:
    sheets: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...]
    truncated: bool

    size = (820, 560)

    def widget(self, _fit):
        sheets = [(name, rows) for name, rows in self.sheets if rows]
        if len(sheets) == 1:
            content = self._grid(sheets[0][1])
        else:
            stack = Gtk.Stack(vexpand=True)
            for index, (name, rows) in enumerate(sheets):
                stack.add_titled(self._grid(rows), str(index), name or f"Planilha {index + 1}")
            switcher = Gtk.StackSwitcher(stack=stack, halign=Gtk.Align.CENTER, margin_top=6,
                                         margin_bottom=6, margin_start=12, margin_end=12)
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            content.append(stack)
            content.append(Gtk.ScrolledWindow(child=switcher,
                                              vscrollbar_policy=Gtk.PolicyType.NEVER,
                                              propagate_natural_height=True))
        return with_note(content, "Mostrando só o começo da planilha.") if self.truncated else content

    def _grid(self, rows):
        grid = Gtk.Grid(css_classes=["unveil-sheet"], halign=Gtk.Align.START,
                        valign=Gtk.Align.START)
        width = max(len(row) for row in rows)
        for column in range(width):
            grid.attach(self._cell(column_name(column), header=True), column + 1, 0, 1, 1)
        for number, row in enumerate(rows):
            grid.attach(self._cell(str(number + 1), header=True), 0, number + 1, 1, 1)
            # Empty cells too, so the grid lines stay continuous.
            for column in range(width):
                value = row[column] if column < len(row) else ""
                grid.attach(self._cell(value), column + 1, number + 1, 1, 1)
        return Gtk.ScrolledWindow(child=grid, vexpand=True)

    def _cell(self, text, header=False):
        # Inside a scrolled window cells get their minimum width, which an ellipsizing label
        # shrinks to nothing: only text over the cap ellipsizes, at a fixed width.
        long = len(text) > 32
        label = Gtk.Label(label=text.replace("\n", " "), xalign=0,
                          width_chars=32 if long else -1, max_width_chars=32,
                          ellipsize=Pango.EllipsizeMode.END if long else Pango.EllipsizeMode.NONE,
                          tooltip_text=text if long else None)
        if header:
            label.add_css_class("dim-label")
            label.add_css_class("numeric")
            label.set_xalign(0.5)
        return label


@dataclass(frozen=True)
class SlidesPreview:
    slides: tuple[tuple[str, tuple[str, ...]], ...]
    truncated: bool

    size = (760, 600)

    def widget(self, _fit):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=20,
                      margin_bottom=20, margin_start=20, margin_end=20)
        for number, (title, lines) in enumerate(self.slides, 1):
            box.append(self._slide(number, title, lines))
        clamp = Adw.Clamp(child=box, maximum_size=680)
        scroll = Gtk.ScrolledWindow(child=clamp, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        return with_note(scroll, "Mostrando só os primeiros slides.") if self.truncated else scroll

    def _slide(self, number, title, lines):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["card"])
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=14,
                        margin_bottom=16, margin_start=18, margin_end=18)
        inner.append(Gtk.Label(label=f"Slide {number}", xalign=0,
                               css_classes=["dim-label", "caption", "numeric"]))
        if title:
            inner.append(Gtk.Label(label=title, xalign=0, wrap=True,
                                   wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["title-3"]))
        for line in lines:
            inner.append(Gtk.Label(label=line, xalign=0, wrap=True,
                                   wrap_mode=Pango.WrapMode.WORD_CHAR))
        if not title and not lines:
            inner.append(Gtk.Label(label="Sem texto", xalign=0, css_classes=["dim-label"]))
        card.append(inner)
        return card
