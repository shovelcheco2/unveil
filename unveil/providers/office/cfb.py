import struct

SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
END_OF_CHAIN = 0xFFFFFFFE
NO_STREAM = 0xFFFFFFFF
STREAM, ROOT = 2, 5
# Streams the previews need are small; refuse anything that would load a huge file into memory.
MAX_STREAM = 64 * 1024 * 1024


class CompoundError(ValueError):
    pass


class CompoundFile:
    """Read-only access to the top-level streams of an OLE2 compound file (doc, xls, ppt)."""

    def __init__(self, path):
        with open(path, "rb") as source:
            self.data = source.read()
        data = self.data
        if len(data) < 512 or not data.startswith(SIGNATURE):
            raise CompoundError("não é um arquivo OLE2")
        self.sector = 1 << struct.unpack_from("<H", data, 0x1E)[0]
        self.mini_sector = 1 << struct.unpack_from("<H", data, 0x20)[0]
        if self.sector not in (512, 4096) or self.mini_sector != 64:
            raise CompoundError("cabeçalho inválido")
        first_dir, = struct.unpack_from("<I", data, 0x30)
        self.cutoff, first_mini_fat, _, first_difat, difat_count = struct.unpack_from("<5I", data, 0x38)
        self.fat = self._fat(first_difat, difat_count)
        entries = self._entries(self._chain_bytes(first_dir, self.fat, self.sector, self.sector_at))
        root = entries[0]
        if root[1] != ROOT:
            raise CompoundError("diretório inválido")
        self.mini_stream = self._chain_bytes(root[3], self.fat, self.sector, self.sector_at)[:root[4]]
        mini_fat = self._chain_bytes(first_mini_fat, self.fat, self.sector, self.sector_at)
        self.mini_fat = struct.unpack(f"<{len(mini_fat) // 4}I", mini_fat)
        self.streams = self._children(entries, root[2])

    def sector_at(self, number):
        start = (number + 1) * self.sector
        return self.data[start:start + self.sector]

    def mini_at(self, number):
        start = number * self.mini_sector
        return self.mini_stream[start:start + self.mini_sector]

    def _fat(self, first_difat, difat_count):
        per_sector = self.sector // 4
        sectors = list(struct.unpack_from("<109I", self.data, 0x4C))
        current, seen = first_difat, set()
        for _ in range(difat_count):
            if current >= END_OF_CHAIN or current in seen:
                break
            seen.add(current)
            block = struct.unpack(f"<{per_sector}I", self.sector_at(current))
            sectors.extend(block[:-1])
            current = block[-1]
        fat = []
        for number in sectors:
            if number >= END_OF_CHAIN:
                continue
            block = self.sector_at(number)
            fat.extend(struct.unpack(f"<{len(block) // 4}I", block))
        return fat

    @staticmethod
    def _chain_bytes(start, table, size, read):
        parts, current, seen = [], start, set()
        # A malformed chain can loop; each sector may appear only once.
        while current < len(table) and current not in seen:
            seen.add(current)
            parts.append(read(current))
            if len(parts) * size > MAX_STREAM:
                raise CompoundError("fluxo grande demais")
            current = table[current]
        return b"".join(parts)

    @staticmethod
    def _entries(directory):
        entries = []
        for offset in range(0, len(directory) - 127, 128):
            name_size, kind, _, left, right, child = struct.unpack_from("<HBBIII", directory, offset + 64)
            start, size = struct.unpack_from("<IQ", directory, offset + 116)
            name = directory[offset:offset + max(name_size - 2, 0)].decode("utf-16-le", "replace")
            entries.append((name, kind, child, start, size & 0xFFFFFFFF, left, right))
        return entries

    @staticmethod
    def _children(entries, first):
        streams, pending, seen = {}, [first], set()
        while pending:
            index = pending.pop()
            if index == NO_STREAM or index >= len(entries) or index in seen:
                continue
            seen.add(index)
            name, kind, _, start, size, left, right = entries[index]
            if kind == STREAM:
                streams[name] = (start, size)
            pending += [left, right]
        return streams

    def namelist(self):
        return list(self.streams)

    def read(self, name):
        if name not in self.streams:
            raise KeyError(name)
        start, size = self.streams[name]
        if size > MAX_STREAM:
            raise CompoundError("fluxo grande demais")
        if size < self.cutoff:
            data = self._chain_bytes(start, self.mini_fat, self.mini_sector, self.mini_at)
        else:
            data = self._chain_bytes(start, self.fat, self.sector, self.sector_at)
        return data[:size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False
