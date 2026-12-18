from dataclasses import dataclass

from gi.repository import Gio, GLib

ATTRIBUTES = ",".join((
    Gio.FILE_ATTRIBUTE_STANDARD_DISPLAY_NAME,
    Gio.FILE_ATTRIBUTE_STANDARD_SIZE,
    Gio.FILE_ATTRIBUTE_STANDARD_CONTENT_TYPE,
    Gio.FILE_ATTRIBUTE_STANDARD_TYPE,
    Gio.FILE_ATTRIBUTE_STANDARD_ICON,
    Gio.FILE_ATTRIBUTE_ACCESS_CAN_READ,
    Gio.FILE_ATTRIBUTE_TIME_MODIFIED,
))


class PreviewError(Exception):
    pass


@dataclass(frozen=True)
class FileInfo:
    file: Gio.File
    name: str
    size: int
    content_type: str
    kind: Gio.FileType
    icon: Gio.Icon | None
    modified: GLib.DateTime | None
    readable: bool

    @property
    def description(self):
        return Gio.content_type_get_description(self.content_type)

    @property
    def size_text(self):
        return GLib.format_size(self.size)

    def summary(self):
        parts = [self.description]
        if self.kind == Gio.FileType.REGULAR:
            parts.append(self.size_text)
        return " · ".join(parts)


def from_gio(file, info):
    return FileInfo(
        file=file,
        name=info.get_display_name(),
        size=info.get_size(),
        content_type=info.get_content_type() or "application/octet-stream",
        kind=info.get_file_type(),
        icon=info.get_icon(),
        modified=info.get_modification_date_time(),
        readable=info.get_attribute_boolean(Gio.FILE_ATTRIBUTE_ACCESS_CAN_READ),
    )


def later(callback, *args):
    def run():
        callback(*args)
        return GLib.SOURCE_REMOVE
    GLib.idle_add(run)


def query(file, cancellable, callback):
    if not file.has_uri_scheme("file"):
        later(callback, None, PreviewError("Só arquivos locais podem ser pré-visualizados."))
        return

    def done(source, result):
        try:
            info = source.query_info_finish(result)
        except GLib.Error as error:
            callback(None, translate(error))
            return
        callback(from_gio(file, info), None)

    file.query_info_async(ATTRIBUTES, Gio.FileQueryInfoFlags.NONE,
                          GLib.PRIORITY_DEFAULT, cancellable, done)


MESSAGES = {
    Gio.IOErrorEnum.NOT_FOUND: "O arquivo não existe mais ou foi movido.",
    Gio.IOErrorEnum.PERMISSION_DENIED: "Sem permissão para ler este arquivo.",
}


def translate(error):
    if isinstance(error, PreviewError):
        return error
    if error.domain == GLib.quark_to_string(Gio.io_error_quark()):
        message = MESSAGES.get(Gio.IOErrorEnum(error.code))
        if message:
            return PreviewError(message)
    return PreviewError(error.message)

