import logging
from dataclasses import dataclass

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gly", "2")
from gi.repository import Gdk, Gio, GLib, Gly

from unveil.core.fileinfo import PreviewError, translate

# A 250 MP RGBA frame is ~1 GB; beyond that a preview is not worth the memory.
MAX_PIXELS = 250_000_000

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
