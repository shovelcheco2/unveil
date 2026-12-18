from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk, Pango

VIDEO_SIZE = (854, 480)
AUDIO_SIZE = (520, 220)


@dataclass(frozen=True)
class MediaPreview:
    file: Gio.File
    video: bool

    @property
    def size(self):
        return VIDEO_SIZE if self.video else AUDIO_SIZE

    def widget(self, fit):
        stream = Gtk.MediaFile.new_for_file(self.file)
        overlay = Gtk.Overlay()
        overlay.stream = stream
        stream.connect("notify::error", self._failed, overlay)
        if self.video:
            stream.connect("invalidate-size", self._resize, fit)
            overlay.set_child(Gtk.Video(media_stream=stream, autoplay=True,
                                        graphics_offload=Gtk.GraphicsOffloadEnabled.ENABLED))
            return overlay
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, valign=Gtk.Align.CENTER,
                      margin_start=24, margin_end=24)
        box.append(Gtk.Image(icon_name="audio-x-generic", pixel_size=96))
        box.append(Gtk.MediaControls(media_stream=stream))
        overlay.set_child(box)
        stream.play()
        return overlay

    @staticmethod
    def _resize(stream, fit):
        width, height = stream.get_intrinsic_width(), stream.get_intrinsic_height()
        if width > 0 and height > 0:
            fit(width, height)

    @staticmethod
    def _failed(stream, _pspec, overlay):
        error = stream.get_error()
        if error is None:
            return
        overlay.add_overlay(Gtk.Label(
            label=f"Não foi possível reproduzir: {error.message}", wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR, justify=Gtk.Justification.CENTER,
            margin_start=24, margin_end=24, css_classes=["osd", "title-4"],
            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))


class MediaProvider:
    def can_handle(self, info):
        if info.kind != Gio.FileType.REGULAR:
            return False
        mime = Gio.content_type_get_mime_type(info.content_type) or ""
        return mime.startswith("video/") or mime.startswith("audio/")

    def load(self, info, cancellable, callback):
        mime = Gio.content_type_get_mime_type(info.content_type) or ""
        callback(MediaPreview(info.file, mime.startswith("video/")), None)
