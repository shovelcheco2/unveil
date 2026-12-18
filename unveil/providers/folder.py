import time

from gi.repository import Gio, GLib

from unveil.core import worker
from unveil.core.model import Card

# Summing a huge tree (home, /usr) could take minutes; past this the total is shown as partial.
TIME_LIMIT = 1.5
ATTRIBUTES = ",".join((Gio.FILE_ATTRIBUTE_STANDARD_NAME, Gio.FILE_ATTRIBUTE_STANDARD_TYPE,
                       Gio.FILE_ATTRIBUTE_STANDARD_SIZE))


def entries(directory, cancellable):
    enumerator = directory.enumerate_children(
        ATTRIBUTES, Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, cancellable)
    try:
        for entry in enumerator:
            worker.check(cancellable)
            yield entry
    finally:
        enumerator.close(None)


def summarize(folder, cancellable):
    """Returns (direct children, total bytes, whether the total is complete)."""
    children = 0
    total = 0
    pending = []
    for entry in entries(folder, cancellable):
        children += 1
        if entry.get_file_type() == Gio.FileType.DIRECTORY:
            pending.append(folder.get_child(entry.get_name()))
        else:
            total += entry.get_size()

    deadline = time.monotonic() + TIME_LIMIT
    complete = True
    while pending:
        if time.monotonic() > deadline:
            return children, total, False
        directory = pending.pop()
        try:
            for entry in entries(directory, cancellable):
                if entry.get_file_type() == Gio.FileType.DIRECTORY:
                    pending.append(directory.get_child(entry.get_name()))
                else:
                    total += entry.get_size()
        except GLib.Error:
            complete = False
    return children, total, complete


def describe(children, total, complete):
    items = "Vazia" if children == 0 else f"{children} {'item' if children == 1 else 'itens'}"
    size = GLib.format_size(total)
    return (items, f"{size} no total" if complete else f"Mais de {size} no total")


class FolderProvider:
    def can_handle(self, info):
        return info.kind == Gio.FileType.DIRECTORY

    def load(self, info, cancellable, callback):
        worker.run(lambda c: Card(describe(*summarize(info.file, c))), cancellable, callback)
