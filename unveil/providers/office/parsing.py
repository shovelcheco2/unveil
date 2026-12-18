import xml.etree.ElementTree as ET

# Enough to recognize a document; beyond this the preview only costs memory and time.
MAX_CHARS = 200_000
MAX_ROWS = 200
MAX_COLS = 40
MAX_SHEETS = 20
MAX_SLIDES = 200
# Spreadsheets are streamed to the end looking for more sheets; stop early on huge ones.
TIME_LIMIT = 2.0


def local(tag):
    return tag.rpartition("}")[2]


def attr(element, name, default=None):
    """Attribute by local name: OOXML strict and transitional use different namespaces."""
    for key, value in element.attrib.items():
        if local(key) == name:
            return value
    return default


def relationship_id(element):
    """The r:id attribute; slide entries also carry a plain id that must not match."""
    for key, value in element.attrib.items():
        if key.startswith("{") and local(key) == "id":
            return value
    return None


def children(element, name):
    return [child for child in element if local(child.tag) == name]


def descendants(element, name):
    return [node for node in element.iter() if local(node.tag) == name]


def parse(archive, name):
    with archive.open(name) as source:
        return ET.parse(source).getroot()


def stream(archive, name, container):
    """Yield each child of the first `container` element and free it afterwards."""
    depth, inside = 0, None
    with archive.open(name) as source:
        for event, element in ET.iterparse(source, events=("start", "end")):
            if event == "start":
                depth += 1
                if inside is None and local(element.tag) == container:
                    inside = depth
                continue
            if inside is not None and depth == inside + 1:
                yield element
                element.clear()
            depth -= 1


TABLE = -1
# Each grid cell is a widget; past this, tables are shown as tab-separated lines.
MAX_GRID_CELLS = 1500


class Collector:
    """Paragraphs as (heading level, text), level 0 being body text, and tables as (TABLE, rows)."""

    def __init__(self):
        self.blocks = []
        self.chars = 0
        self.cells = 0

    @property
    def full(self):
        return self.chars >= MAX_CHARS

    def add(self, level, text, prefix=""):
        text = text.strip()
        if text and not self.full:
            self.blocks.append((level, prefix + text))
            self.chars += len(text)

    def add_table(self, rows):
        rows = trim(tuple(cell.strip() for cell in row) for row in rows)
        if not rows or self.full:
            return
        rows = rows[:MAX_ROWS]
        # A table with a single cell is a framed paragraph.
        if len(rows) == 1 and len(rows[0]) == 1:
            for line in rows[0][0].split("\n"):
                self.add(0, line)
            return
        width = max(len(row) for row in rows)
        if self.cells + width * len(rows) > MAX_GRID_CELLS:
            for row in rows:
                self.add(0, "\t".join(cell.replace("\n", " ") for cell in row))
            return
        self.cells += width * len(rows)
        self.blocks.append((TABLE, rows))
        self.chars += sum(len(cell) for row in rows for cell in row)


def trim(rows):
    rows = [list(row) for row in rows]
    while rows and not any(rows[-1]):
        rows.pop()
    for row in rows:
        while row and not row[-1]:
            row.pop()
    return tuple(tuple(row) for row in rows)
