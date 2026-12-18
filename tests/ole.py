import struct

FREE, END, FAT_SECTOR = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


def compound(path, streams):
    """An OLE2 file with the given top-level streams, all kept out of the mini stream."""
    streams = {name: data.ljust(4096, b"\0") for name, data in streams.items()}
    sectors, fat, starts = [], [], {}
    for name, data in streams.items():
        starts[name] = len(sectors)
        count = (len(data) + 511) // 512
        for index in range(count):
            sectors.append(data[index * 512:(index + 1) * 512].ljust(512, b"\0"))
            fat.append(len(sectors) if index < count - 1 else END)
    directory_sector = len(sectors)
    names = list(streams)

    def entry(name, kind, child, right, start, size):
        encoded = name.encode("utf-16-le")
        return (encoded.ljust(64, b"\0") + struct.pack("<HBBIII", len(encoded) + 2, kind, 1, FREE, right, child)
                + b"\0" * 36 + struct.pack("<IQ", start, size))

    directory = entry("Root Entry", 5, 1 if names else FREE, FREE, END, 0)
    for index, name in enumerate(names):
        right = index + 2 if index + 1 < len(names) else FREE
        directory += entry(name, 2, FREE, right, starts[name], len(streams[name]))
    directory = directory.ljust(-(-len(directory) // 512) * 512, b"\0")
    for index in range(len(directory) // 512):
        sectors.append(directory[index * 512:(index + 1) * 512])
        fat.append(len(sectors) if index < len(directory) // 512 - 1 else END)
    fat_sector = len(sectors)
    fat.append(FAT_SECTOR)
    sectors.append(struct.pack(f"<{len(fat)}I", *fat).ljust(512, b"\xff"))
    header = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6)
              + b"\0" * 10 + struct.pack("<IIIIIIII", 1, directory_sector, 0, 4096, END, 0, END, 0)
              + struct.pack("<I", fat_sector) + b"\xff" * (109 * 4 - 4))
    path.write_bytes(header + b"".join(sectors))
    return path


def word(path, text, encrypted=False):
    """A Word 97 document whose text is one compressed (cp1252) piece."""
    body = text.encode("cp1252")
    fib = bytearray(1024)
    struct.pack_into("<HH", fib, 0, 0xA5EC, 0xC1)
    struct.pack_into("<H", fib, 0x0A, 0x0200 | (0x0100 if encrypted else 0))
    struct.pack_into("<H", fib, 32, 14)
    struct.pack_into("<H", fib, 62, 22)
    struct.pack_into("<I", fib, 64 + 12, len(text))
    struct.pack_into("<H", fib, 152, 93)
    plc = struct.pack("<IIHIH", 0, len(text), 0, 0x40000000 | (len(fib) * 2), 0)
    clx = b"\x02" + struct.pack("<I", len(plc)) + plc
    struct.pack_into("<II", fib, 154 + 33 * 8, 0, len(clx))
    return compound(path, {"WordDocument": bytes(fib) + body, "1Table": clx})


def biff(kind, body):
    return struct.pack("<HH", kind, len(body)) + body


def excel(path, name, cells):
    """An Excel 97 workbook with one sheet; cells are (row, column, number or str)."""
    strings = [value for _, _, value in cells if isinstance(value, str)]
    sst = struct.pack("<II", len(strings), len(strings)) + b"".join(
        struct.pack("<HB", len(s), 1) + s.encode("utf-16-le") for s in strings)
    encoded = name.encode("utf-16-le")
    sheet = biff(0x0809, struct.pack("<HH", 0x0600, 0x10) + b"\0" * 12)
    for row, column, value in cells:
        if isinstance(value, str):
            sheet += biff(0x00FD, struct.pack("<HHHI", row, column, 0, strings.index(value)))
        else:
            sheet += biff(0x0203, struct.pack("<HHHd", row, column, 0, value))
    sheet += biff(0x000A, b"")

    def globals_(offset):
        return (biff(0x0809, struct.pack("<HH", 0x0600, 0x05) + b"\0" * 12)
                + biff(0x00E0, b"\0" * 20)
                + biff(0x0085, struct.pack("<IBBBB", offset, 0, 0, len(name), 1) + encoded)
                + biff(0x00FC, sst) + biff(0x000A, b""))

    first = globals_(0)
    return compound(path, {"Workbook": globals_(len(first)) + sheet})


def atom(kind, data, instance=0):
    return struct.pack("<HHI", instance << 4, kind, len(data)) + data


def container(kind, *children, instance=0):
    data = b"".join(children)
    return struct.pack("<HHI", (instance << 4) | 0xF, kind, len(data)) + data


def powerpoint(path, slides):
    """A PowerPoint 97 file; slides are (title, body) and keep their text in the slide list."""
    texts = []
    for title, body in slides:
        texts += [atom(0x03F3, struct.pack("<IIIII", 0, 0, 0, 0, 0)),
                  atom(0x0F9F, struct.pack("<I", 0)), atom(0x0FA0, title.encode("utf-16-le")),
                  atom(0x0F9F, struct.pack("<I", 1)), atom(0x0FA8, body.encode("latin-1"))]
    document = container(0x03E8, container(0x0FF0, *texts))
    return compound(path, {"PowerPoint Document": document})
