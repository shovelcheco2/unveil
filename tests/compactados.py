import ctypes
import struct
import zlib

from unveil.providers import libarchive


def seven_zip(path, members):
    """Write a 7z with libarchive itself; members maps name to bytes (None for a folder)."""
    lib = libarchive.library()
    lib.archive_write_new.restype = ctypes.c_void_p
    lib.archive_entry_new.restype = ctypes.c_void_p
    for name in ("archive_write_set_format_7zip", "archive_write_close", "archive_write_free",
                 "archive_write_header", "archive_entry_free"):
        getattr(lib, name).argtypes = [ctypes.c_void_p] * (2 if name == "archive_write_header" else 1)
    lib.archive_write_open_filename.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.archive_write_data.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    lib.archive_entry_set_pathname.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.archive_entry_set_size.argtypes = [ctypes.c_void_p, ctypes.c_int64]
    lib.archive_entry_set_filetype.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    lib.archive_entry_set_perm.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    archive = lib.archive_write_new()
    lib.archive_write_set_format_7zip(archive)
    lib.archive_write_open_filename(archive, str(path).encode())
    for name, data in members.items():
        entry = lib.archive_entry_new()
        lib.archive_entry_set_pathname(entry, name.encode())
        lib.archive_entry_set_filetype(entry, 0o040000 if data is None else 0o100000)
        lib.archive_entry_set_perm(entry, 0o644)
        lib.archive_entry_set_size(entry, len(data or b""))
        lib.archive_write_header(archive, entry)
        if data:
            lib.archive_write_data(archive, data, len(data))
        lib.archive_entry_free(entry)
    lib.archive_write_close(archive)
    lib.archive_write_free(archive)
    return path


def rar(path, members):
    """A RAR 4 archive with stored (uncompressed) members; None marks a folder."""
    def block(kind, flags, body, extra=b""):
        header = struct.pack("<BHH", kind, flags, 7 + len(body)) + body
        return struct.pack("<H", zlib.crc32(header) & 0xFFFF) + header + extra

    out = b"Rar!\x1a\x07\x00" + block(0x73, 0, b"\x00" * 6)
    for name, data in members.items():
        folder = data is None
        data = data or b""
        encoded = name.encode()
        body = struct.pack("<IIBIIBBHI", len(data), len(data), 3, zlib.crc32(data), 0, 20, 0x30,
                           len(encoded), 0o40755 if folder else 0o100644) + encoded
        out += block(0x74, 0x8000 | (0xE0 if folder else 0), body, data)
    path.write_bytes(out + block(0x7B, 0x4000, b""))
    return path
