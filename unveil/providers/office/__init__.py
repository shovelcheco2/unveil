import logging
import struct
import zipfile
import xml.etree.ElementTree as ET

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib

from unveil.core import worker
from unveil.core.fileinfo import PreviewError
from unveil.providers.image import ImagePreview
from unveil.providers.office import legacy, odf, ooxml
from unveil.providers.office.cfb import CompoundFile

OOXML = "application/vnd.openxmlformats-officedocument."
READERS = {
    OOXML + "wordprocessingml.document": ooxml.read_word,
    OOXML + "wordprocessingml.template": ooxml.read_word,
    "application/vnd.ms-word.document.macroEnabled.12": ooxml.read_word,
    "application/vnd.ms-word.template.macroEnabled.12": ooxml.read_word,
    OOXML + "spreadsheetml.sheet": ooxml.read_spreadsheet,
    OOXML + "spreadsheetml.template": ooxml.read_spreadsheet,
    "application/vnd.ms-excel.sheet.macroEnabled.12": ooxml.read_spreadsheet,
    "application/vnd.ms-excel.template.macroEnabled.12": ooxml.read_spreadsheet,
    OOXML + "presentationml.presentation": ooxml.read_presentation,
    OOXML + "presentationml.template": ooxml.read_presentation,
    OOXML + "presentationml.slideshow": ooxml.read_presentation,
    "application/vnd.ms-powerpoint.presentation.macroEnabled.12": ooxml.read_presentation,
    "application/vnd.ms-powerpoint.slideshow.macroEnabled.12": ooxml.read_presentation,
    "application/vnd.oasis.opendocument.text": odf.read_text,
    "application/vnd.oasis.opendocument.text-template": odf.read_text,
    "application/vnd.oasis.opendocument.spreadsheet": odf.read_spreadsheet,
    "application/vnd.oasis.opendocument.spreadsheet-template": odf.read_spreadsheet,
    "application/vnd.oasis.opendocument.presentation": odf.read_presentation,
    "application/vnd.oasis.opendocument.presentation-template": odf.read_presentation,
}
FLAT = {
    "application/vnd.oasis.opendocument.text-flat-xml": odf.read_text,
    "application/vnd.oasis.opendocument.spreadsheet-flat-xml": odf.read_spreadsheet,
    "application/vnd.oasis.opendocument.presentation-flat-xml": odf.read_presentation,
}
LEGACY = {
    "application/msword": legacy.read_word,
    "application/msword-template": legacy.read_word,
    "application/vnd.ms-excel": legacy.read_excel,
    "application/vnd.ms-powerpoint": legacy.read_powerpoint,
}

log = logging.getLogger(__name__)


def thumbnail(archive):
    part = odf.THUMBNAIL if odf.THUMBNAIL in archive.namelist() else ooxml.thumbnail_part(archive)
    if not part or part not in archive.namelist():
        return None
    try:
        texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(archive.read(part)))
    except GLib.Error:
        # Office on Windows may store WMF/EMF thumbnails, which GTK cannot decode.
        log.debug("miniatura ilegível: %s", part)
        return None
    return ImagePreview(texture, texture.get_width(), texture.get_height())


class FlatDocument:
    """A flat ODF file is a package's content.xml saved on its own; this reads it like one."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def namelist(self):
        return [odf.CONTENT]

    def open(self, name):
        return open(self.path, "rb")


def open_document(mime, path):
    if mime in FLAT:
        return FlatDocument(path)
    if mime in LEGACY:
        return CompoundFile(path)
    return zipfile.ZipFile(path)


def read(info, cancellable, mime):
    reader = READERS.get(mime) or FLAT.get(mime) or LEGACY[mime]
    try:
        with open_document(mime, info.file.get_path()) as document:
            content = reader(document, cancellable)
            if content is None and isinstance(document, zipfile.ZipFile):
                # Images-only documents have no text to show; the embedded thumbnail still helps.
                return thumbnail(document)
            return content
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, IndexError, struct.error,
            EOFError, RecursionError) as error:
        log.debug("documento ilegível: %s", error)
        raise PreviewError("Não foi possível ler o documento. Ele pode estar protegido por senha ou corrompido.") from error


class OfficeProvider:
    def can_handle(self, info):
        mime = Gio.content_type_get_mime_type(info.content_type)
        return info.kind == Gio.FileType.REGULAR and (mime in READERS or mime in FLAT or mime in LEGACY)

    def load(self, info, cancellable, callback):
        mime = Gio.content_type_get_mime_type(info.content_type)
        worker.run(lambda c: read(info, c, mime), cancellable, callback)
