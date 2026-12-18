import re
import time
import xml.etree.ElementTree as ET

from unveil.core import worker
from unveil.providers.office.parsing import (MAX_COLS, MAX_ROWS, MAX_SHEETS, MAX_SLIDES,
                                             TIME_LIMIT, Collector, attr, children,
                                             descendants, local, stream, trim)
from unveil.providers.office.views import DocumentPreview, SheetsPreview, SlidesPreview

CONTENT = "content.xml"
THUMBNAIL = "Thumbnails/thumbnail.png"
SKIPPED = {"note", "annotation", "tracked-changes"}
DECLARATIONS = {"tracked-changes", "sequence-decls", "variable-decls", "user-field-decls",
                "forms"}
HIDDEN_CLASSES = {"notes", "page-number", "footer", "header", "date-time"}


def collapse(text):
    # ODF treats runs of whitespace as one space; real spaces come as <text:s>.
    return re.sub(r"[ \t\r\n]+", " ", text) if text else ""


def text_of(element):
    # Iterative: nested frames and tables can go deeper than Python's recursion limit.
    parts, stack = [], [(element, False)]
    while stack:
        node, tail = stack.pop()
        if tail:
            parts.append(collapse(node.tail))
            continue
        tag = local(node.tag)
        if tag == "s":
            parts.append(" " * int(attr(node, "c", "1")))
        elif tag == "tab":
            parts.append("\t")
        elif tag == "line-break":
            parts.append("\n")
        elif tag not in SKIPPED:
            parts.append(collapse(node.text))
            for child in reversed(node):
                stack.append((child, True))
                stack.append((child, False))
    return "".join(parts)


def cell_text(cell):
    return "\n".join(text_of(p) for p in descendants(cell, "p"))


def text_blocks(element, out, depth=0):
    tag = local(element.tag)
    if tag == "h":
        out.add(int(attr(element, "outline-level", "1")), text_of(element))
    elif tag == "p":
        out.add(0, text_of(element), "  " * (depth - 1) + "• " if depth else "")
    elif tag == "list":
        for item in element:
            for child in item:
                text_blocks(child, out, depth + 1)
    elif tag == "table":
        for row in table_rows(element):
            out.add(0, "\t".join(cell_text(cell).replace("\n", " ")
                                 for cell in children(row, "table-cell")))
    elif tag not in DECLARATIONS:
        for child in element:
            text_blocks(child, out, depth)


def table_rows(table):
    """Rows of this table, also inside header-rows and row-groups, but not of nested tables."""
    for child in table:
        tag = local(child.tag)
        if tag == "table-row":
            yield child
        elif tag in ("table-header-rows", "table-rows", "table-row-group"):
            yield from table_rows(child)


def read_text(archive, cancellable):
    out = Collector()
    for element in stream(archive, CONTENT, "text"):
        worker.check(cancellable)
        text_blocks(element, out)
        if out.full:
            break
    return DocumentPreview(tuple(out.blocks), out.full) if out.blocks else None


def read_row(row):
    cells, cut = [], False
    for cell in row:
        if local(cell.tag) not in ("table-cell", "covered-table-cell"):
            continue
        text = cell_text(cell)
        room = MAX_COLS - len(cells)
        repeat = int(attr(cell, "number-columns-repeated", "1"))
        cells.extend([text] * min(repeat, room))
        if repeat > room and text:
            cut = True
    return cells, cut


def read_spreadsheet(archive, cancellable):
    sheets, truncated = [], False
    deadline = time.monotonic() + TIME_LIMIT
    depth, rows = 0, None
    with archive.open(CONTENT) as source:
        for event, element in ET.iterparse(source, events=("start", "end")):
            tag = local(element.tag)
            if tag == "table" and event == "start":
                depth += 1
                if depth == 1:
                    if len(sheets) == MAX_SHEETS:
                        truncated = True
                        break
                    rows = []
                    sheets.append((attr(element, "name", ""), rows))
            elif tag == "table" and event == "end":
                depth -= 1
                element.clear()
            elif tag == "table-row" and event == "end" and depth == 1:
                worker.check(cancellable)
                cells, cut = read_row(element)
                repeat = int(attr(element, "number-rows-repeated", "1"))
                room = MAX_ROWS - len(rows)
                rows.extend([cells] * min(repeat, room))
                truncated = truncated or cut or (repeat > room and any(cells))
                element.clear()
                if time.monotonic() > deadline:
                    truncated = True
                    break
    resolved = tuple((name, trim(rows)) for name, rows in sheets)
    if not any(grid for _, grid in resolved):
        return None
    return SheetsPreview(resolved, truncated)


def shape_text(node, title, lines, kind=None):
    tag = local(node.tag)
    if tag == "notes":
        return
    if tag == "frame":
        kind = attr(node, "class")
    for child in node:
        if local(child.tag) in ("p", "h", "list"):
            if kind not in HIDDEN_CLASSES:
                text_blocks(child, title if kind == "title" else lines)
        else:
            shape_text(child, title, lines, kind)


def read_presentation(archive, cancellable):
    slides, truncated = [], False
    for page in stream(archive, CONTENT, "presentation"):
        if local(page.tag) != "page":
            continue
        if len(slides) == MAX_SLIDES:
            truncated = True
            break
        worker.check(cancellable)
        title, lines = Collector(), Collector()
        shape_text(page, title, lines)
        slides.append((" ".join(text for _, text in title.blocks),
                       tuple(text for _, text in lines.blocks)))
    if not any(title or lines for title, lines in slides):
        return None
    return SlidesPreview(tuple(slides), truncated)
