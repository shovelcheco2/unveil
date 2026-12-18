import ctypes
import ctypes.util
import functools

OK, EOF, WARN = 0, 1, -20
DIRECTORY = 0o040000


class ArchiveError(Exception):
    pass


@functools.cache
def library():
    """libarchive comes with GNOME (Nautilus and gvfs link to it); None if it is missing."""
    try:
        lib = ctypes.CDLL(ctypes.util.find_library("archive") or "libarchive.so.13")
    except OSError:
        return None
    lib.archive_read_new.restype = ctypes.c_void_p
    for name in ("archive_read_support_filter_all", "archive_read_support_format_all",
                 "archive_read_free"):
        getattr(lib, name).argtypes = [ctypes.c_void_p]
    lib.archive_read_open_filename.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    lib.archive_read_next_header.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    lib.archive_error_string.argtypes = [ctypes.c_void_p]
    lib.archive_error_string.restype = ctypes.c_char_p
    for name in ("archive_entry_pathname_utf8", "archive_entry_pathname"):
        getattr(lib, name).argtypes = [ctypes.c_void_p]
        getattr(lib, name).restype = ctypes.c_char_p
    lib.archive_entry_size.argtypes = [ctypes.c_void_p]
    lib.archive_entry_size.restype = ctypes.c_int64
    lib.archive_entry_filetype.argtypes = [ctypes.c_void_p]
    lib.archive_entry_filetype.restype = ctypes.c_uint
    return lib


def entries(path):
    """Yield (name, size, is_dir) for each member, reading headers only."""
    lib = library()
    archive = lib.archive_read_new()
    try:
        lib.archive_read_support_filter_all(archive)
        lib.archive_read_support_format_all(archive)
        if lib.archive_read_open_filename(archive, path.encode(), 65536) != OK:
            raise ArchiveError(error(lib, archive))
        entry = ctypes.c_void_p()
        while True:
            status = lib.archive_read_next_header(archive, ctypes.byref(entry))
            if status == EOF:
                return
            if status not in (OK, WARN):
                raise ArchiveError(error(lib, archive))
            raw = lib.archive_entry_pathname_utf8(entry) or lib.archive_entry_pathname(entry) or b""
            is_dir = lib.archive_entry_filetype(entry) == DIRECTORY
            name = raw.decode(errors="replace").removeprefix("./")
            if name in ("", ".", "./"):
                continue
            if is_dir and not name.endswith("/"):
                name += "/"
            yield name, lib.archive_entry_size(entry), is_dir
    finally:
        lib.archive_read_free(archive)


def error(lib, archive):
    message = lib.archive_error_string(archive)
    return message.decode(errors="replace") if message else "erro desconhecido"
