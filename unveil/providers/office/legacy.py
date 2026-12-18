import struct
import time

from unveil.core import worker
from unveil.providers.office.cfb import CompoundError
from unveil.providers.office.ooxml import BUILTIN_FORMATS, DATE, format_number, number_style
from unveil.providers.office.parsing import (MAX_CHARS, MAX_COLS, MAX_ROWS, MAX_SHEETS,
                                             MAX_SLIDES, TIME_LIMIT, Collector, trim)
from unveil.providers.office.views import DocumentPreview, SheetsPreview, SlidesPreview

ENCRYPTED = "protegido por senha"


def u16(data, offset):
    return struct.unpack_from("<H", data, offset)[0]


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


# Word 97-2003 (.doc)

WORD_DROPPED = dict.fromkeys(map(ord, "\x01\x02\x03\x04\x05\x08\x1f"))
WORD_DROPPED.update({0x1E: "-", 0x0B: "\n", 0x0C: "\r", 0x0E: "\r"})


def word_pieces(document, table, ccp_text, rgfclcb):
    fc_clx, lcb_clx = struct.unpack_from("<II", document, rgfclcb + 33 * 8)
    clx = table[fc_clx:fc_clx + lcb_clx]
    position = 0
    while position < len(clx) and clx[position] == 1:
        position += 3 + struct.unpack_from("<h", clx, position + 1)[0]
    if position >= len(clx) or clx[position] != 2:
        raise CompoundError("tabela de trechos ausente")
    size = u32(clx, position + 1)
    plc = clx[position + 5:position + 5 + size]
    count = (len(plc) - 4) // 12
    cps = struct.unpack_from(f"<{count + 1}I", plc)
    wanted = min(ccp_text, MAX_CHARS)
    parts, done = [], 0
    for index in range(count):
        if done >= wanted:
            break
        length = min(cps[index + 1] - cps[index], wanted - done)
        if length <= 0:
            continue
        fc = u32(plc, 4 * (count + 1) + 8 * index + 2)
        if fc & 0x40000000:
            start = (fc & 0x3FFFFFFF) // 2
            parts.append(document[start:start + length].decode("cp1252", "replace"))
        else:
            parts.append(document[fc:fc + 2 * length].decode("utf-16-le", "replace"))
        done += length
    return "".join(parts), ccp_text > wanted


def field_results(text):
    """Keeps what a field shows and drops its code: \\x13 code \\x14 result \\x15."""
    out, stack = [], []
    for char in text:
        if char == "\x13":
            stack.append(False)
        elif char == "\x14":
            if stack:
                stack[-1] = True
        elif char == "\x15":
            if stack:
                stack.pop()
        elif all(stack):
            out.append(char)
    return "".join(out)


def read_word(compound, cancellable):
    document = compound.read("WordDocument")
    # Word 97 and later sign 0xA5EC; Word 6 and 95 sign 0xA5DC.
    if len(document) < 0x20 or u16(document, 0) not in (0xA5EC, 0xA5DC):
        raise CompoundError("não é um documento do Word")
    fib, flags = u16(document, 2), u16(document, 0x0A)
    if flags & 0x0100:
        raise CompoundError(ENCRYPTED)
    if fib < 0xC1:
        # Word 6 and 95: text is stored in one run unless the file was fast-saved.
        if flags & 0x0004:
            return None
        start, end = struct.unpack_from("<II", document, 0x18)
        text = document[start:min(end, start + MAX_CHARS)].decode("cp1252", "replace")
        truncated = end - start > MAX_CHARS
    else:
        csw = u16(document, 32)
        fib_lw = 34 + csw * 2 + 2
        cslw = u16(document, fib_lw - 2)
        ccp_text = u32(document, fib_lw + 3 * 4)
        rgfclcb = fib_lw + cslw * 4 + 2
        table = compound.read("1Table" if flags & 0x0200 else "0Table")
        text, truncated = word_pieces(document, table, ccp_text, rgfclcb)
    worker.check(cancellable)
    # A cell ends in \x07 and a row in one more; cells become tab-separated lines.
    text = field_results(text).translate(WORD_DROPPED).replace("\x07\x07", "\r").replace("\x07", "\t")
    out = Collector()
    for paragraph in text.split("\r"):
        out.add(0, paragraph.strip("\t"))
    if not out.blocks:
        return None
    return DocumentPreview(tuple(out.blocks), out.full or truncated)


# Excel 97-2003 (.xls)

BOF, EOF, CONTINUE = 0x0809, 0x000A, 0x003C
ERRORS = {0x00: "#NULO!", 0x07: "#DIV/0!", 0x0F: "#VALOR!", 0x17: "#REF!", 0x1D: "#NOME?",
          0x24: "#NÚM!", 0x2A: "#N/D"}


def biff_records(data, start=0):
    position = start
    while position + 4 <= len(data):
        kind, size = struct.unpack_from("<HH", data, position)
        yield kind, data[position + 4:position + 4 + size]
        position += 4 + size


class Segments:
    """Bytes split over a record and its CONTINUE records; strings restate their width at each split."""

    def __init__(self, parts):
        self.parts, self.index, self.position = parts, 0, 0

    def _next(self):
        self.index += 1
        self.position = 0
        if self.index >= len(self.parts):
            raise IndexError("fim dos dados")

    def take(self, size):
        out = b""
        while len(out) < size:
            part = self.parts[self.index]
            if self.position >= len(part):
                self._next()
                continue
            chunk = part[self.position:self.position + size - len(out)]
            self.position += len(chunk)
            out += chunk
        return out

    def chars(self, count, high):
        out = []
        while count:
            part = self.parts[self.index]
            if self.position >= len(part):
                self._next()
                high = self.parts[self.index][0] & 1
                self.position = 1
                continue
            width = 2 if high else 1
            taken = min(count, (len(part) - self.position) // width)
            if taken == 0:
                self._next()
                continue
            raw = part[self.position:self.position + taken * width]
            out.append(raw.decode("utf-16-le" if high else "latin-1", "replace"))
            self.position += taken * width
            count -= taken
        return "".join(out)


def unicode_string(data, offset, count_size=2):
    count = data[offset] if count_size == 1 else u16(data, offset)
    flags = data[offset + count_size]
    start = offset + count_size + 1
    if flags & 1:
        return data[start:start + 2 * count].decode("utf-16-le", "replace")
    return data[start:start + count].decode("latin-1")


def shared_table(parts, cancellable):
    reader = Segments(parts)
    strings = []
    try:
        _, unique = struct.unpack("<II", reader.take(8))
        for index in range(unique):
            if index % 2000 == 0:
                worker.check(cancellable)
            count, flags = struct.unpack("<HB", reader.take(3))
            runs = struct.unpack("<H", reader.take(2))[0] if flags & 0x08 else 0
            extra = struct.unpack("<i", reader.take(4))[0] if flags & 0x04 else 0
            strings.append(reader.chars(count, flags & 1))
            reader.take(4 * runs + max(extra, 0))
    except (IndexError, struct.error):
        # A short table still gives the strings read so far.
        pass
    return strings


def rk_number(value):
    if value & 0x02:
        number = value >> 2
        number = number - (1 << 30) if number & (1 << 29) else number
    else:
        number = struct.unpack("<d", struct.pack("<Q", (value & 0xFFFFFFFC) << 32))[0]
    return number / 100 if value & 0x01 else number


class Workbook:
    def __init__(self, data, cancellable):
        self.data = data
        self.sheets, self.formats, self.xfs, self.strings = [], dict(BUILTIN_FORMATS), [], []
        self.date1904 = False
        sst = None
        records = biff_records(data)
        kind, body = next(records, (None, b""))
        if kind != BOF or len(body) < 2 or u16(body, 0) != 0x0600:
            raise CompoundError("versão do Excel sem suporte")
        for kind, body in records:
            if sst is not None and kind != CONTINUE:
                self.strings, sst = shared_table(sst, cancellable), None
            if kind == EOF:
                break
            if kind == 0x002F:
                raise CompoundError(ENCRYPTED)
            if kind == 0x0085 and body[5] == 0:
                self.sheets.append((unicode_string(body, 6, 1), u32(body, 0)))
            elif kind == 0x041E:
                self.formats[u16(body, 0)] = unicode_string(body, 2)
            elif kind == 0x00E0:
                self.xfs.append(u16(body, 2))
            elif kind == 0x0022:
                self.date1904 = u16(body, 0) == 1
            elif kind == 0x00FC:
                sst = [body]
            elif kind == CONTINUE and sst is not None:
                sst.append(body)
        self.styles = {}

    def style(self, xf):
        if xf not in self.styles:
            code = self.xfs[xf] if xf < len(self.xfs) else 0
            self.styles[xf] = DATE if 14 <= code <= 22 or 45 <= code <= 47 else number_style(self.formats.get(code, ""))
        return self.styles[xf]

    def number(self, value, xf):
        style = self.style(xf)
        if style and style[0] and self.date1904:
            value += 1462
        return format_number(value, style)

    def sheet(self, offset, cancellable):
        rows, truncated, pending = {}, False, None

        def put(row, column, text):
            nonlocal truncated
            if row >= MAX_ROWS or column >= MAX_COLS:
                truncated = truncated or bool(text)
            elif text:
                rows.setdefault(row, {})[column] = text

        for count, (kind, body) in enumerate(biff_records(self.data, offset)):
            if count % 5000 == 0:
                worker.check(cancellable)
            if kind == EOF:
                break
            if kind == 0x00FD and len(body) >= 10:
                row, column, _, index = struct.unpack_from("<HHHI", body)
                put(row, column, self.strings[index] if index < len(self.strings) else "")
            elif kind in (0x0204, 0x00D6) and len(body) >= 9:
                put(u16(body, 0), u16(body, 2), unicode_string(body, 6))
            elif kind == 0x0203 and len(body) >= 14:
                row, column, xf, value = struct.unpack_from("<HHHd", body)
                put(row, column, self.number(value, xf))
            elif kind == 0x027E and len(body) >= 10:
                row, column, xf, value = struct.unpack_from("<HHHI", body)
                put(row, column, self.number(rk_number(value), xf))
            elif kind == 0x00BD and len(body) >= 12:
                row, first = struct.unpack_from("<HH", body)
                for index in range((len(body) - 6) // 6):
                    xf, value = struct.unpack_from("<HI", body, 4 + 6 * index)
                    put(row, first + index, self.number(rk_number(value), xf))
            elif kind == 0x0205 and len(body) >= 8:
                row, column, _, value, error = struct.unpack_from("<HHHBB", body)
                put(row, column, ERRORS.get(value, "#ERRO") if error else ("VERDADEIRO" if value else "FALSO"))
            elif kind == 0x0006 and len(body) >= 14:
                row, column, xf = struct.unpack_from("<HHH", body)
                if body[12:14] != b"\xff\xff":
                    put(row, column, self.number(struct.unpack_from("<d", body, 6)[0], xf))
                elif body[6] == 0:
                    pending = (row, column)
                elif body[6] == 1:
                    put(row, column, "VERDADEIRO" if body[8] else "FALSO")
                elif body[6] == 2:
                    put(row, column, ERRORS.get(body[8], "#ERRO"))
            elif kind == 0x0207 and pending and len(body) >= 3:
                put(*pending, unicode_string(body, 0))
                pending = None
        grid = [[rows.get(row, {}).get(column, "") for column in range(max(rows.get(row, {0: 0})) + 1)]
                for row in range(max(rows, default=-1) + 1)]
        return trim(grid), truncated


def read_excel(compound, cancellable):
    if "Workbook" not in compound.namelist():
        # Excel 95 and older keep a "Book" stream in a format this reader does not parse.
        return None
    workbook = Workbook(compound.read("Workbook"), cancellable)
    sheets, truncated = [], False
    deadline = time.monotonic() + TIME_LIMIT
    for name, offset in workbook.sheets:
        if len(sheets) == MAX_SHEETS or time.monotonic() > deadline:
            truncated = True
            break
        grid, cut = workbook.sheet(offset, cancellable)
        sheets.append((name, grid))
        truncated = truncated or cut
    if not any(grid for _, grid in sheets):
        return None
    return SheetsPreview(tuple(sheets), truncated)


# PowerPoint 97-2003 (.ppt)

DOCUMENT, SLIDE, SLIDE_LIST, SLIDE_PERSIST = 0x03E8, 0x03EE, 0x0FF0, 0x03F3
TEXT_HEADER, TEXT_CHARS, TEXT_BYTES, PERSIST_DIRECTORY = 0x0F9F, 0x0FA0, 0x0FA8, 0x1772
TITLE_TYPES, NOTES_TYPE = (0, 6), 2


def ppt_records(data, start, end):
    position = start
    while position + 8 <= end:
        head, kind, size = struct.unpack_from("<HHI", data, position)
        body = position + 8
        if body + size > end:
            return
        yield kind, head >> 4, head & 0x0F == 0x0F, body, body + size
        position = body + size


def text_atoms(data, start, end):
    """(text type, text) for every text atom under a record, depth first."""
    stack, kind_of_text = [(start, end)], 4
    while stack:
        first, last = stack.pop()
        nested = []
        for kind, _, container, body, stop in ppt_records(data, first, last):
            if container:
                nested.append((body, stop))
            elif kind == TEXT_HEADER and stop - body >= 4:
                kind_of_text = u32(data, body)
            elif kind == TEXT_CHARS:
                yield kind_of_text, data[body:stop].decode("utf-16-le", "replace")
            elif kind == TEXT_BYTES:
                yield kind_of_text, data[body:stop].decode("latin-1")
        stack.extend(reversed(nested))


def add_text(slide, kind, text):
    if kind == NOTES_TYPE:
        return
    for line in text.replace("\x0b", "\r").split("\r"):
        line = line.strip()
        if line and line not in slide[0] and line not in slide[1]:
            (slide[0] if kind in TITLE_TYPES else slide[1]).append(line)


def read_powerpoint(compound, cancellable):
    if "EncryptedSummary" in compound.namelist():
        raise CompoundError(ENCRYPTED)
    data = compound.read("PowerPoint Document")
    end = len(data)
    # Saves append edits to the end, so later persist entries replace earlier ones.
    offsets, document = {}, None
    for kind, _, _, body, stop in ppt_records(data, 0, end):
        if kind == DOCUMENT:
            document = (body, stop)
        elif kind == PERSIST_DIRECTORY:
            position = body
            while position + 4 <= stop:
                entry = u32(data, position)
                first, count = entry & 0xFFFFF, entry >> 20
                for index in range(count):
                    if position + 8 + 4 * index <= stop:
                        offsets[first + index] = u32(data, position + 4 + 4 * index)
                position += 4 + 4 * count
    worker.check(cancellable)
    slides = []
    if document:
        for kind, instance, _, body, stop in ppt_records(data, *document):
            if kind != SLIDE_LIST or instance != 0:
                continue
            kind_of_text = 4
            for atom, _, _, start, finish in ppt_records(data, body, stop):
                if atom == SLIDE_PERSIST and finish - start >= 4:
                    slides.append(([], [], offsets.get(u32(data, start))))
                elif not slides:
                    continue
                elif atom == TEXT_HEADER and finish - start >= 4:
                    kind_of_text = u32(data, start)
                elif atom in (TEXT_CHARS, TEXT_BYTES):
                    codec = "utf-16-le" if atom == TEXT_CHARS else "latin-1"
                    add_text(slides[-1], kind_of_text, data[start:finish].decode(codec, "replace"))
    if not slides:
        slides = [([], [], body - 8) for kind, _, _, body, _ in ppt_records(data, 0, end) if kind == SLIDE]
    result = []
    for title, lines, offset in slides[:MAX_SLIDES]:
        worker.check(cancellable)
        if offset is not None and offset + 8 <= end and u16(data, offset + 2) == SLIDE:
            size = u32(data, offset + 4)
            for kind, text in text_atoms(data, offset + 8, min(offset + 8 + size, end)):
                add_text((title, lines), kind, text)
        result.append((" ".join(title), tuple(lines)))
    if not any(title or lines for title, lines in result):
        return None
    return SlidesPreview(tuple(result), len(slides) > MAX_SLIDES)
