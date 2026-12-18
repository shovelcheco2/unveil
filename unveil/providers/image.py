import logging
from dataclasses import dataclass

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gly", "2")
gi.require_version("Gtk", "4.0")
gi.require_version("Rsvg", "2.0")
import cairo

gi.require_foreign("cairo")
from gi.repository import Gdk, Gio, GLib, Gly, Gtk, Rsvg

from unveil.core import worker
from unveil.core.fileinfo import PreviewError, translate

# A 250 MP RGBA frame is ~1 GB; beyond that a preview is not worth the memory.
MAX_PIXELS = 250_000_000
# Vectors are rendered so their longer side reaches this, small icons included, like Quick Look.
VECTOR_SIDE = 1024
SVG_TYPES = ("image/svg+xml", "image/svg+xml-compressed")

FORMATS = {
    Gly.MemoryFormat.R8G8B8A8: Gdk.MemoryFormat.R8G8B8A8,
    Gly.MemoryFormat.R8G8B8: Gdk.MemoryFormat.R8G8B8,
}

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImagePreview:
    texture: Gdk.Texture
    width: int
    height: int

    @property
    def size(self):
        return self.width, self.height

    def widget(self, _fit):
        return Gtk.Picture(paintable=self.texture, content_fit=Gtk.ContentFit.SCALE_DOWN,
                           can_shrink=True)


def render_svg(file, cancellable):
    handle = Rsvg.Handle.new_from_gfile_sync(file, Rsvg.HandleFlags.FLAGS_NONE, cancellable)
    has_size, width, height = handle.get_intrinsic_size_in_pixels()
    if not has_size or width <= 0 or height <= 0:
        width = height = VECTOR_SIDE
    scale = VECTOR_SIDE / max(width, height)
    width, height = max(1, round(width * scale)), max(1, round(height * scale))
    worker.check(cancellable)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    viewport = Rsvg.Rectangle()
    viewport.x, viewport.y, viewport.width, viewport.height = 0, 0, width, height
    handle.render_document(cairo.Context(surface), viewport)
    surface.flush()
    texture = texture_from_surface(surface)
    return ImagePreview(texture, width, height)


def texture_from_surface(surface):
    # Cairo ARGB32 is premultiplied BGRA in memory on little-endian machines.
    return Gdk.MemoryTexture.new(
        surface.get_width(), surface.get_height(), Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
        GLib.Bytes.new(bytes(surface.get_data())), surface.get_stride())


def texture_from_frame(frame):
    return Gdk.MemoryTexture.new(
        frame.get_width(), frame.get_height(),
        FORMATS[frame.get_memory_format()],
        frame.get_buf_bytes(), frame.get_stride())


def decode_error(error):
    if error.domain == GLib.quark_to_string(Gio.io_error_quark()):
        return translate(error)
    log.debug("glycin: %s", error.message)
    return PreviewError("Não foi possível decodificar a imagem. O arquivo pode estar corrompido ou usar um formato sem suporte.")


class ImageProvider:
    def __init__(self):
        self._types = frozenset(Gly.Loader.get_mime_types())

    def can_handle(self, info):
        return (info.kind == Gio.FileType.REGULAR
                and Gio.content_type_get_mime_type(info.content_type) in self._types)

    def load(self, info, cancellable, callback):
        if Gio.content_type_get_mime_type(info.content_type) in SVG_TYPES:
            worker.run(lambda c: render_svg(info.file, c), cancellable, self._svg_done(callback))
            return
        loader = Gly.Loader.new(info.file)
        # Restricting the formats keeps the Gly → Gdk mapping explicit.
        loader.set_accepted_memory_formats(
            Gly.MemoryFormatSelection.R8G8B8A8 | Gly.MemoryFormatSelection.R8G8B8)

        def frame_ready(image, result):
            try:
                frame = image.next_frame_finish(result)
            except GLib.Error as error:
                callback(None, decode_error(error))
                return
            texture = texture_from_frame(frame)
            callback(ImagePreview(texture, texture.get_width(), texture.get_height()), None)

        def image_ready(source, result):
            try:
                image = source.load_finish(result)
            except GLib.Error as error:
                callback(None, decode_error(error))
                return
            width, height = image.get_width(), image.get_height()
            if width * height > MAX_PIXELS:
                callback(None, PreviewError(f"Imagem grande demais para pré-visualizar ({width} × {height})."))
                return
            image.next_frame_async(cancellable, frame_ready)

        loader.load_async(cancellable, image_ready)

    @staticmethod
    def _svg_done(callback):
        def done(content, error):
            if error:
                log.debug("rsvg: %s", error)
                error = PreviewError("Não foi possível desenhar a imagem SVG.")
            callback(content, error)
        return done
