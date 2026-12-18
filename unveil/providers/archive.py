import tarfile
import time
import zipfile
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango

from unveil.core import worker
from unveil.core.fileinfo import PreviewError
from unveil.providers import libarchive

MAX_ENTRIES = 5000
# Compressed tars and solid archives must be decompressed to be listed; stop early on huge ones.
TIME_LIMIT = 2.0
SIZE = (620, 520)

ZIP_TYPES = ("application/zip",)
TAR_TYPES = ("application/x-tar", "application/x-compressed-tar",
             "application/x-bzip2-compressed-tar", "application/x-bzip-compressed-tar",
             "application/x-xz-compressed-tar", "application/x-zstd-compressed-tar",
             "application/x-lzma-compressed-tar")
LIBARCHIVE_TYPES = ("application/vnd.rar", "application/x-rar", "application/x-7z-compressed",
                    "application/vnd.efi.iso", "application/x-cd-image",
                    "application/vnd.ms-cab-compressed")


@dataclass(frozen=True)
class ArchivePreview:
    entries: tuple[tuple[str, int], ...]
    files: int
    total: int
    complete: bool

    size = SIZE

    def widget(self, _fit):
        strings = Gtk.StringList(strings=[name for name, _ in self.entries])
        sizes = dict(self.entries)
        factory = Gtk.SignalListItemFactory()

        def setup(_factory, item):
            name = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE)
            size = Gtk.Label(xalign=1, css_classes=["dim-label", "numeric"])
            row = Gtk.Box(spacing=12, margin_start=16, margin_end=16, margin_top=3,
                          margin_bottom=3)
            row.append(name)
            row.append(size)
            item.set_child(row)

        def bind(_factory, item):
            path = item.get_item().get_string()
            name = item.get_child().get_first_child()
            name.set_label(path)
            name.set_tooltip_text(path)
            entry_size = sizes[path]
            name.get_next_sibling().set_label("" if path.endswith("/") else GLib.format_size(entry_size))

        factory.connect("setup", setup)
        factory.connect("bind", bind)
        view = Gtk.ListView(model=Gtk.NoSelection(model=strings), factory=factory)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Gtk.Label(label=self.summary(), margin_top=8, margin_bottom=8,
                             css_classes=["dim-label"]))
        box.append(Gtk.ScrolledWindow(child=view, vexpand=True))
        return box

    def summary(self):
        files = f"{self.files} {'arquivo' if self.files == 1 else 'arquivos'}"
        text = f"{files} · {GLib.format_size(self.total)} descompactado"
        return text if self.complete else f"Mais de {text}"


def list_zip(path, cancellable):
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            worker.check(cancellable)
            yield member.filename, member.file_size, member.is_dir()


def list_tar(path, cancellable):
    with tarfile.open(path) as archive:
        for member in archive:
            worker.check(cancellable)
            name = member.name + "/" if member.isdir() else member.name
            yield name, member.size, member.isdir()


def list_libarchive(path, cancellable):
    for member in libarchive.entries(path):
        worker.check(cancellable)
        yield member


def read(info, cancellable, lister):
    deadline = time.monotonic() + TIME_LIMIT
    entries, files, total = [], 0, 0
    complete = True
    try:
        for name, size, is_dir in lister(info.file.get_path(), cancellable):
            if not is_dir:
                files += 1
                total += size
            if len(entries) < MAX_ENTRIES:
                entries.append((name, size))
            if time.monotonic() > deadline:
                complete = False
                break
    except (zipfile.BadZipFile, tarfile.TarError, libarchive.ArchiveError, EOFError, OSError) as error:
        if not entries:
            raise PreviewError("Não foi possível ler o arquivo compactado. Ele pode estar corrompido ou protegido.") from error
        complete = False
    return ArchivePreview(tuple(entries), files, total, complete)


class ArchiveProvider:
    def _lister(self, info):
        mime = Gio.content_type_get_mime_type(info.content_type)
        if mime in ZIP_TYPES:
            return list_zip
        if mime in TAR_TYPES:
            return list_tar
        if mime in LIBARCHIVE_TYPES and libarchive.library():
            return list_libarchive
        return None

    def can_handle(self, info):
        return info.kind == Gio.FileType.REGULAR and self._lister(info) is not None

    def load(self, info, cancellable, callback):
        lister = self._lister(info)
        worker.run(lambda c: read(info, c, lister), cancellable, callback)
