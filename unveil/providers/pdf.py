import threading
from collections import OrderedDict, deque

import gi

gi.require_version("Graphene", "1.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Poppler", "0.18")
import cairo

gi.require_foreign("cairo")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk, Poppler

from unveil.core import worker
from unveil.core.fileinfo import PreviewError
from unveil.providers.image import texture_from_surface

PAGE_WIDTH = 900
GAP = 12
# Pages are rendered only while visible; a few are kept so scrolling back is instant.
CACHED_PAGES = 12


class Page(Gtk.Widget):
    """Takes its height from the page proportions, so rows have the right size before rendering."""

    def __init__(self, **properties):
        super().__init__(css_classes=["card"], overflow=Gtk.Overflow.HIDDEN, **properties)
        self.ratio = 1.0
        self.texture = None
        self.page = None

    def show(self, page, ratio, texture):
        self.page = page
        self.ratio = ratio
        self.texture = texture
        self.queue_resize()

    def set_texture(self, texture):
        self.texture = texture
        self.queue_draw()

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return 0, PAGE_WIDTH, -1, -1
        width = for_size if for_size > 0 else PAGE_WIDTH
        height = round(width / self.ratio)
        return height, height, -1, -1

    def do_snapshot(self, snapshot):
        bounds = Graphene.Rect().init(0, 0, self.get_width(), self.get_height())
        snapshot.append_color(Gdk.RGBA(red=1, green=1, blue=1, alpha=1), bounds)
        if self.texture:
            snapshot.append_texture(self.texture, bounds)


class PdfPreview:
    def __init__(self, document, cancellable):
        self.document = document
        self.pages = document.get_n_pages()
        self.cancellable = cancellable
        self._sizes = [document.get_page(i).get_size() for i in range(self.pages)]
        self._cache = OrderedDict()
        self._queue = deque()
        self._wake = threading.Condition()
        self._thread = None

    @property
    def size(self):
        width, height = self._sizes[0]
        return PAGE_WIDTH + 2 * GAP, round(height * PAGE_WIDTH / width) + 2 * GAP

    def widget(self, _fit):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup)
        factory.connect("bind", self._bind)
        factory.connect("unbind", self._unbind)
        model = Gtk.NoSelection(model=Gtk.StringList(strings=[str(i) for i in range(self.pages)]))
        view = Gtk.ListView(model=model, factory=factory, css_classes=["background"])
        return Gtk.ScrolledWindow(child=view, hscrollbar_policy=Gtk.PolicyType.NEVER)

    def _setup(self, _factory, item):
        item.set_child(Page(margin_top=GAP // 2, margin_bottom=GAP // 2,
                            margin_start=GAP, margin_end=GAP))
        item.set_activatable(False)
        item.set_selectable(False)
        item.set_focusable(False)

    def _bind(self, _factory, item):
        index = int(item.get_item().get_string())
        width, height = self._sizes[index]
        texture = self._cache.get(index)
        item.get_child().show(index, width / height, texture)
        if texture is None:
            self._request(index, item.get_child())

    def _unbind(self, _factory, item):
        item.get_child().show(None, item.get_child().ratio, None)

    def _request(self, index, view):
        with self._wake:
            self._queue.append((index, view))
            self._wake.notify()
        if self._thread is None:
            self._thread = threading.Thread(target=self._work, daemon=True)
            self._thread.start()

    def _cancelled(self):
        return self.cancellable is not None and self.cancellable.is_cancelled()

    def _work(self):
        while True:
            with self._wake:
                while not self._queue:
                    if self._cancelled():
                        return
                    self._wake.wait(timeout=1)
                # Newest first: those are the pages the user is looking at now.
                index, view = self._queue.pop()
            if self._cancelled():
                return
            if view.page != index:
                continue
            texture = render(self.document.get_page(index), *self._sizes[index])
            GLib.idle_add(self._deliver, index, view, texture)

    def _deliver(self, index, view, texture):
        self._cache[index] = texture
        self._cache.move_to_end(index)
        while len(self._cache) > CACHED_PAGES:
            self._cache.popitem(last=False)
        if view.page == index:
            view.set_texture(texture)
        return GLib.SOURCE_REMOVE


def render(page, width, height):
    scale = PAGE_WIDTH / width
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, PAGE_WIDTH, max(1, round(height * scale)))
    context = cairo.Context(surface)
    context.set_source_rgb(1, 1, 1)
    context.paint()
    context.scale(scale, scale)
    page.render(context)
    surface.flush()
    return texture_from_surface(surface)


def open_document(info, cancellable):
    try:
        document = Poppler.Document.new_from_gfile(info.file, None, cancellable)
    except GLib.Error as error:
        if error.matches(Poppler.Error.quark(), Poppler.Error.ENCRYPTED):
            raise PreviewError("Documento protegido por senha.") from error
        raise PreviewError("Não foi possível ler o PDF. O arquivo pode estar corrompido.") from error
    if document.get_n_pages() == 0:
        raise PreviewError("O PDF não tem páginas.")
    return PdfPreview(document, cancellable)


class PdfProvider:
    def can_handle(self, info):
        return (info.kind == Gio.FileType.REGULAR
                and Gio.content_type_is_a(info.content_type, "application/pdf"))

    def load(self, info, cancellable, callback):
        worker.run(lambda c: open_document(info, c), cancellable, callback)
