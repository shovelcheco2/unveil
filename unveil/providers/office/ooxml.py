import locale
import posixpath
import re
import time
from datetime import datetime, timedelta

from unveil.core import worker
from unveil.providers.office.parsing import (MAX_COLS, MAX_ROWS, MAX_SHEETS, MAX_SLIDES,
                                             TIME_LIMIT, Collector, attr, children, descendants, local,
                                             parse, relationship_id, stream, trim)
from unveil.providers.office.views import DocumentPreview, SheetsPreview, SlidesPreview

# Fallback holds a legacy copy of text boxes; reading it would duplicate their text.
SKIPPED = {"Fallback", "pPr", "rPr", "del", "instrText", "delText", "rPh"}
# Built-in date formats of SpreadsheetML (ECMA-376 18.8.30).
DATE = (True, 0, False, False)
BUILTIN_FORMATS = {1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%",
                   37: "#,##0", 38: "#,##0", 39: "#,##0.00", 40: "#,##0.00", 44: "#,##0.00"}
# Excel's day zero, already shifted for its fictitious 1900-02-29.
EPOCH = datetime(1899, 12, 30)
HIDDEN_PLACEHOLDERS = {"sldNum", "dt", "ftr", "hdr"}


def relationships(archive, part):
    folder, name = posixpath.split(part)
    rels = f"{folder}/_rels/{name}.rels" if folder else f"_rels/{name}.rels"
    if rels not in archive.namelist():
        return {}
    targets = {}
    for rel in parse(archive, rels):
        target = attr(rel, "Target", "")
        if attr(rel, "TargetMode") == "External":
            continue
        path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
        targets[attr(rel, "Id")] = (path, attr(rel, "Type", ""))
    return targets


def main_part(archive):
    for path, kind in relationships(archive, "").values():
        if kind.endswith("/officeDocument"):
            return path
    raise KeyError("officeDocument")


def thumbnail_part(archive):
    for path, kind in relationships(archive, "").values():
        if kind.endswith("/thumbnail"):
            return path
    return None


def run_text(element):
    # Iterative: nested tables can go deeper than Python's recursion limit.
    parts, stack = [], [element]
    while stack:
        node = stack.pop()
        tag = local(node.tag)
        if tag in SKIPPED:
            continue
        if tag == "t":
            parts.append(node.text or "")
        elif tag == "tab":
            parts.append("\t")
        elif tag in ("br", "cr"):
            parts.append("\n")
        elif tag == "p" and parts:
            parts.append("\n")
        stack.extend(reversed(node))
    return "".join(parts)


def heading_levels(archive, part):
    styles = posixpath.join(posixpath.dirname(part), "styles.xml")
    if styles not in archive.namelist():
        return {}
    levels = {}
    for style in descendants(parse(archive, styles), "style"):
        name = next((attr(n, "val", "") for n in children(style, "name")), "").lower()
        outline = descendants(style, "outlineLvl")
        if name == "title":
            levels[attr(style, "styleId")] = 1
        elif match := re.fullmatch(r"heading (\d)", name):
            levels[attr(style, "styleId")] = int(match[1])
        elif outline:
            levels[attr(style, "styleId")] = int(attr(outline[0], "val", "8")) + 1
    return levels


def paragraph_level(paragraph, levels):
    for props in children(paragraph, "pPr"):
        for outline in children(props, "outlineLvl"):
            return int(attr(outline, "val", "8")) + 1
        for style in children(props, "pStyle"):
            return levels.get(attr(style, "val"), 0)
    return 0


def list_prefix(paragraph):
    for props in children(paragraph, "pPr"):
        for numbering in children(props, "numPr"):
            depth = next((int(attr(level, "val", "0")) for level in children(numbering, "ilvl")), 0)
            return "  " * min(depth, 8) + "• "
    return ""


def word_blocks(element, levels, out):
    tag = local(element.tag)
    if tag == "p":
        text = run_text(element)
        level = paragraph_level(element, levels)
        out.add(level, text, list_prefix(element) if level == 0 else "")
    elif tag == "tbl":
        for row in children(element, "tr"):
            # Tables often lay out a column as one cell with a paragraph per line; line N of
            # the row joins paragraph N of each cell.
            cells = [run_text(cell).split("\n") for cell in children(row, "tc")]
            for line in range(max(map(len, cells), default=0)):
                out.add(0, "\t".join(cell[line] if line < len(cell) else "" for cell in cells))
    elif tag in ("sdt", "sdtContent", "customXml", "ins", "smartTag"):
        for child in element:
            word_blocks(child, levels, out)


def read_word(archive, cancellable):
    part = main_part(archive)
    levels = heading_levels(archive, part)
    out = Collector()
    for element in stream(archive, part, "body"):
        worker.check(cancellable)
        word_blocks(element, levels, out)
        if out.full:
            break
    return DocumentPreview(tuple(out.blocks), out.full) if out.blocks else None


def column_index(reference):
    letters = re.match(r"[A-Z]+", reference or "")
    if not letters:
        return None
    index = 0
    for letter in letters[0]:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def number_style(code):
    """(is_date, decimals, grouping, percent) from the first section of a number format code."""
    # Quoted literals, escapes and [colors] may contain letters that are not format codes.
    code = re.sub(r'"[^"]*"|\\.|\[[^]]*\]|_.|\*.', "", code.split(";")[0]).lower()
    if code in ("", "general", "@"):
        return None
    if re.search(r"[dmyhs]", code.replace("e+", "").replace("e-", "")):
        return DATE
    digits = code.split(".")
    decimals = len(re.findall(r"[0#?]", digits[1])) if len(digits) > 1 else 0
    return False, decimals, "," in digits[0], "%" in code


def number_styles(archive, folder):
    styles = posixpath.join(folder, "styles.xml")
    if styles not in archive.namelist():
        return {}
    root = parse(archive, styles)
    codes = dict(BUILTIN_FORMATS)
    for fmt in descendants(root, "numFmt"):
        codes[int(attr(fmt, "numFmtId", "0"))] = attr(fmt, "formatCode", "")
    result = {}
    for group in descendants(root, "cellXfs"):
        for index, xf in enumerate(children(group, "xf")):
            fmt = int(attr(xf, "numFmtId", "0"))
            style = DATE if 14 <= fmt <= 22 or 45 <= fmt <= 47 else number_style(codes.get(fmt, ""))
            if style:
                result[index] = style
    return result


def format_number(value, style):
    number = float(value)
    if style is None:
        if number.is_integer() and abs(number) < 1e15:
            return str(int(number))
        return f"{number:.10g}".replace(".", locale.localeconv()["decimal_point"])
    is_date, decimals, grouping, percent = style
    if is_date and 0 <= number < 2958466:
        moment = EPOCH + timedelta(days=number)
        if number < 1:
            return moment.strftime("%H:%M")
        if moment.hour or moment.minute:
            return moment.strftime("%x %H:%M")
        return moment.strftime("%x")
    if is_date:
        return format_number(value, None)
    if percent:
        number *= 100
    text = locale.format_string(f"%.{decimals}f", number, grouping=grouping)
    return text + "%" if percent else text


def cell_value(cell, styles):
    kind = attr(cell, "t", "n")
    if kind == "inlineStr":
        return run_text(cell)
    values = children(cell, "v")
    value = values[0].text if values and values[0].text is not None else ""
    if kind == "s":
        return int(value) if value.isdigit() else ""
    if kind == "b":
        return "VERDADEIRO" if value == "1" else "FALSO"
    if kind == "n" and value:
        try:
            return format_number(value, styles.get(int(attr(cell, "s", "0"))))
        except ValueError:
            return value
    return value


def has_value(cell):
    return any(local(child.tag) in ("v", "is") for child in cell)


def read_sheet(archive, part, styles, cancellable):
    rows, truncated = {}, False
    for row in stream(archive, part, "sheetData"):
        worker.check(cancellable)
        number = int(attr(row, "r", str(len(rows) + 1))) - 1
        if number >= MAX_ROWS:
            # Sheets often format thousands of empty rows; only real values count as cut.
            if any(has_value(cell) for cell in children(row, "c")):
                truncated = True
                break
            continue
        cells, column = [], 0
        for cell in children(row, "c"):
            column = column_index(attr(cell, "r")) if attr(cell, "r") else column
            if column is None or column >= MAX_COLS:
                truncated = truncated or (column is not None and has_value(cell))
                continue
            cells.extend([""] * (column - len(cells)))
            cells.append(cell_value(cell, styles))
            column += 1
        rows[number] = cells
    grid = [rows.get(index, []) for index in range(max(rows, default=-1) + 1)]
    return grid, truncated


def shared_strings(archive, folder, wanted, cancellable):
    part = posixpath.join(folder, "sharedStrings.xml")
    if not wanted or part not in archive.namelist():
        return {}
    found, last = {}, max(wanted)
    for index, item in enumerate(stream(archive, part, "sst")):
        if index in wanted:
            found[index] = run_text(item)
        if index >= last:
            break
        if index % 1000 == 0:
            worker.check(cancellable)
    return found


def read_spreadsheet(archive, cancellable):
    part = main_part(archive)
    folder = posixpath.dirname(part)
    targets = relationships(archive, part)
    styles = number_styles(archive, folder)
    sheets, truncated = [], False
    deadline = time.monotonic() + TIME_LIMIT
    for sheet in descendants(parse(archive, part), "sheet"):
        if len(sheets) == MAX_SHEETS or time.monotonic() > deadline:
            truncated = True
            break
        target = targets.get(relationship_id(sheet))
        if not target or target[0] not in archive.namelist():
            continue
        grid, cut = read_sheet(archive, target[0], styles, cancellable)
        sheets.append((attr(sheet, "name", ""), grid))
        truncated = truncated or cut
    wanted = {value for _, grid in sheets for row in grid for value in row if isinstance(value, int)}
    strings = shared_strings(archive, folder, wanted, cancellable)
    resolved = tuple((name, trim([[strings.get(v, "") if isinstance(v, int) else v for v in row]
                                  for row in grid]))
                     for name, grid in sheets)
    if not any(grid for _, grid in resolved):
        return None
    return SheetsPreview(resolved, truncated)


def placeholder(shape):
    for ph in descendants(shape, "ph"):
        return attr(ph, "type", "body")
    return None


def read_slide(archive, part):
    root = parse(archive, part)
    title_bodies, hidden = set(), set()
    for shape in descendants(root, "sp"):
        kind = placeholder(shape)
        bodies = {id(body) for body in descendants(shape, "txBody")}
        if kind in ("title", "ctrTitle"):
            title_bodies |= bodies
        elif kind in HIDDEN_PLACEHOLDERS:
            hidden |= bodies
    title, lines = [], []
    for body in descendants(root, "txBody"):
        if id(body) in hidden:
            continue
        texts = [run_text(p).strip() for p in children(body, "p")]
        (title if id(body) in title_bodies else lines).extend(t for t in texts if t)
    return " ".join(title), tuple(lines)


def read_presentation(archive, cancellable):
    part = main_part(archive)
    targets = relationships(archive, part)
    slides, truncated = [], False
    for slide in descendants(parse(archive, part), "sldId"):
        if len(slides) == MAX_SLIDES:
            truncated = True
            break
        worker.check(cancellable)
        target = targets.get(relationship_id(slide))
        if target and target[0] in archive.namelist():
            slides.append(read_slide(archive, target[0]))
    if not any(title or lines for title, lines in slides):
        return None
    return SlidesPreview(tuple(slides), truncated)
