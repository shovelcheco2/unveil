import locale
import zipfile

from imagens import png
from ole import excel, powerpoint, word
from test_formats import preview
from unveil.providers.image import ImagePreview
from unveil.providers.office import ooxml, parsing
from unveil.providers.office.parsing import TABLE
from unveil.providers.office.views import DocumentPreview, SheetsPreview, SlidesPreview

REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
P = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
     'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"')
ODF = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
       'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
       'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"')


def rels(*targets):
    items = "".join(f'<Relationship Id="{rid}" Type="{REL}/{kind}" Target="{target}"/>'
                    for rid, kind, target in targets)
    return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{items}</Relationships>'


def write(path, parts):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return path


def docx(path, body, styles=None):
    parts = {"_rels/.rels": rels(("r1", "officeDocument", "word/document.xml")),
             "word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>"}
    if styles:
        parts["word/styles.xml"] = f"<w:styles {W}>{styles}</w:styles>"
    return write(path, parts)


def para(text, style=None, numbered=False, depth=0):
    props = ""
    if style or numbered:
        props = "<w:pPr>"
        props += f'<w:pStyle w:val="{style}"/>' if style else ""
        props += f'<w:numPr><w:ilvl w:val="{depth}"/><w:numId w:val="1"/></w:numPr>' if numbered else ""
        props += "</w:pPr>"
    return f"<w:p>{props}<w:r><w:t xml:space=\"preserve\">{text}</w:t></w:r></w:p>"


def odf(path, mime, body):
    return write(path, {"mimetype": mime,
                        "content.xml": f"<office:document-content {ODF}><office:body>{body}</office:body></office:document-content>"})


def test_docx(tmp_path, wait):
    styles = ('<w:style w:type="paragraph" w:styleId="Ttulo1"><w:name w:val="heading 1"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/></w:style>')
    body = (para("Relatório", "Title") + para("Introdução", "Ttulo1") + para("Primeiro parágrafo.")
            + para("") + para("Item", numbered=True) + para("Subitem", numbered=True, depth=1)
            + "<w:tbl><w:tr><w:tc>" + para("A1") + "</w:tc><w:tc>" + para("B1") + "</w:tc></w:tr>"
            + "<w:tr><w:tc>" + para("Renda") + para("Imposto") + "</w:tc><w:tc>" + para("100") + para("20")
            + "</w:tc></w:tr></w:tbl>"
            + "<w:sectPr/>")
    content, error = preview(docx(tmp_path / "texto.docx", body, styles), wait)
    assert error is None
    assert isinstance(content, DocumentPreview)
    assert content.blocks == ((1, "Relatório"), (1, "Introdução"), (0, "Primeiro parágrafo."),
                              (0, "• Item"), (0, "  • Subitem"),
                              (TABLE, (("A1", "B1"), ("Renda\nImposto", "100\n20"))))
    assert not content.truncated


def test_docx_text_box_is_not_duplicated(tmp_path, wait):
    box = ('<w:p><w:r><mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
           f'<mc:Choice><w:txbxContent>{para("Caixa")}</w:txbxContent></mc:Choice>'
           f'<mc:Fallback><w:txbxContent>{para("Caixa")}</w:txbxContent></mc:Fallback>'
           '</mc:AlternateContent></w:r></w:p>')
    content, _ = preview(docx(tmp_path / "caixa.docx", box), wait)
    assert content.blocks == ((0, "Caixa"),)


def test_long_document_is_truncated(tmp_path, wait, monkeypatch):
    monkeypatch.setattr(parsing, "MAX_CHARS", 10)
    content, _ = preview(docx(tmp_path / "longo.docx", para("abcdefgh") * 5), wait)
    assert content.truncated
    assert len(content.blocks) == 2


def test_odt(tmp_path, wait):
    body = ('<office:text><text:sequence-decls><text:sequence-decl text:name="x"/></text:sequence-decls>'
            '<text:h text:outline-level="2">Seção</text:h>'
            '<text:p>Olá <text:span>mundo</text:span>,<text:s text:c="2"/>fim<text:note><text:note-body>'
            '<text:p>nota</text:p></text:note-body></text:note>.</text:p>'
            '<text:list><text:list-item><text:p>Um</text:p>'
            '<text:list><text:list-item><text:p>Dois</text:p></text:list-item></text:list>'
            '</text:list-item></text:list>'
            '<text:section><text:p>Na seção</text:p></text:section>'
            '<table:table><table:table-header-rows><table:table-row><table:table-cell><text:p>Nome</text:p>'
            '</table:table-cell><table:table-cell><text:p>Idade</text:p></table:table-cell></table:table-row>'
            '</table:table-header-rows><table:table-row><table:table-cell><text:p>Ana</text:p></table:table-cell>'
            '<table:table-cell><text:p>30</text:p></table:table-cell></table:table-row></table:table>'
            '</office:text>')
    content, error = preview(odf(tmp_path / "texto.odt", "application/vnd.oasis.opendocument.text", body), wait)
    assert error is None
    assert content.blocks == ((2, "Seção"), (0, "Olá mundo,  fim."), (0, "• Um"), (0, "  • Dois"),
                              (0, "Na seção"), (TABLE, (("Nome", "Idade"), ("Ana", "30"))))


def xlsx(path, sheets, shared=(), styles=None):
    workbook = "".join(f'<sheet name="{name}" sheetId="{i}" r:id="s{i}"/>'
                       for i, (name, _) in enumerate(sheets, 1))
    parts = {
        "_rels/.rels": rels(("r1", "officeDocument", "xl/workbook.xml")),
        "xl/workbook.xml": f'<workbook {S} xmlns:r="{REL}"><sheets>{workbook}</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": rels(*((f"s{i}", "worksheet", f"worksheets/sheet{i}.xml")
                                             for i in range(1, len(sheets) + 1))),
        "xl/sharedStrings.xml": f"<sst {S}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>",
    }
    for i, (_, rows) in enumerate(sheets, 1):
        parts[f"xl/worksheets/sheet{i}.xml"] = f"<worksheet {S}><sheetData>{rows}</sheetData></worksheet>"
    if styles:
        parts["xl/styles.xml"] = f"<styleSheet {S}>{styles}</styleSheet>"
    return write(path, parts)


def test_xlsx(tmp_path, wait):
    styles = '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs>'
    rows = ('<row r="1"><c r="A1" t="s"><v>1</v></c><c r="C1" t="s"><v>0</v></c></row>'
            '<row r="3"><c r="A3"><v>42</v></c><c r="B3" t="b"><v>1</v></c>'
            '<c r="C3" s="1"><v>45000</v></c><c r="D3" t="inlineStr"><is><t>dentro</t></is></c>'
            '<c r="E3" t="e"><v>#DIV/0!</v></c></row>'
            '<row r="4"><c r="A4"/></row>')
    content, error = preview(xlsx(tmp_path / "planilha.xlsx", [("Vendas", rows), ("Vazia", "")],
                                  ["Total", "Nome"], styles), wait)
    assert error is None
    assert isinstance(content, SheetsPreview)
    name, grid = content.sheets[0]
    assert name == "Vendas"
    assert grid[0] == ("Nome", "", "Total")
    assert grid[1] == ()
    assert grid[2][:2] == ("42", "VERDADEIRO")
    assert grid[2][2].count("2023") == 1
    assert grid[2][3:] == ("dentro", "#DIV/0!")
    assert len(grid) == 3
    assert content.sheets[1] == ("Vazia", ())
    assert not content.truncated


def test_xlsx_rows_are_limited(tmp_path, wait, monkeypatch):
    monkeypatch.setattr(ooxml, "MAX_ROWS", 2)
    rows = "".join(f'<row r="{n}"><c r="A{n}"><v>{n}</v></c></row>' for n in range(1, 6))
    content, _ = preview(xlsx(tmp_path / "grande.xlsx", [("A", rows)]), wait)
    assert content.sheets[0][1] == (("1",), ("2",))
    assert content.truncated


def test_ods(tmp_path, wait):
    body = ('<office:spreadsheet><table:table table:name="Custos">'
            '<table:table-row><table:table-cell><text:p>Item</text:p></table:table-cell>'
            '<table:table-cell table:number-columns-repeated="2"/>'
            '<table:table-cell><text:p>R$ 10,00</text:p></table:table-cell>'
            '<table:table-cell table:number-columns-repeated="16380"/></table:table-row>'
            '<table:table-row table:number-rows-repeated="1048575"><table:table-cell/></table:table-row>'
            '</table:table><table:table table:name="Outra"><table:table-row>'
            '<table:table-cell><text:p>x</text:p></table:table-cell></table:table-row></table:table>'
            '</office:spreadsheet>')
    path = odf(tmp_path / "planilha.ods", "application/vnd.oasis.opendocument.spreadsheet", body)
    content, error = preview(path, wait)
    assert error is None
    assert content.sheets == (("Custos", (("Item", "", "", "R$ 10,00"),)), ("Outra", (("x",),)))
    assert not content.truncated


def test_pptx(tmp_path, wait):
    def shape(kind, *texts):
        ph = f'<p:nvSpPr><p:nvPr><p:ph type="{kind}"/></p:nvPr></p:nvSpPr>' if kind else ""
        paragraphs = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in texts)
        return f"<p:sp>{ph}<p:txBody>{paragraphs}</p:txBody></p:sp>"

    slide = f"<p:sld {P}><p:cSld><p:spTree>{{}}</p:spTree></p:cSld></p:sld>"
    path = write(tmp_path / "slides.pptx", {
        "_rels/.rels": rels(("r1", "officeDocument", "ppt/presentation.xml")),
        "ppt/presentation.xml": f'<p:presentation {P} xmlns:r="{REL}"><p:sldIdLst>'
                                '<p:sldId id="257" r:id="b"/><p:sldId id="256" r:id="a"/></p:sldIdLst></p:presentation>',
        "ppt/_rels/presentation.xml.rels": rels(("a", "slide", "slides/slide1.xml"),
                                                ("b", "slide", "slides/slide2.xml")),
        "ppt/slides/slide1.xml": slide.format(shape("title", "Fim")),
        "ppt/slides/slide2.xml": slide.format(shape("ctrTitle", "Abertura") + shape(None, "Tópico 1", "", "Tópico 2")
                                              + shape("sldNum", "2")),
    })
    content, error = preview(path, wait)
    assert error is None
    assert isinstance(content, SlidesPreview)
    assert content.slides == (("Abertura", ("Tópico 1", "Tópico 2")), ("Fim", ()))


def test_odp(tmp_path, wait):
    body = ('<office:presentation><draw:page draw:name="page1">'
            '<draw:frame presentation:class="title"><draw:text-box><text:p>Título</text:p></draw:text-box></draw:frame>'
            '<draw:frame presentation:class="outline"><draw:text-box><text:list><text:list-item>'
            '<text:p>Ponto</text:p></text:list-item></text:list></draw:text-box></draw:frame>'
            '<presentation:notes><draw:frame presentation:class="notes"><draw:text-box>'
            '<text:p>Anotação</text:p></draw:text-box></draw:frame></presentation:notes>'
            '</draw:page></office:presentation>')
    path = odf(tmp_path / "slides.odp", "application/vnd.oasis.opendocument.presentation", body)
    content, _ = preview(path, wait)
    assert content.slides == (("Título", ("• Ponto",)),)


def test_document_without_text_shows_thumbnail(tmp_path, wait):
    path = odf(tmp_path / "imagem.odt", "application/vnd.oasis.opendocument.text", "<office:text/>")
    png(tmp_path / "t.png", 20, 30)
    with zipfile.ZipFile(path, "a") as archive:
        archive.write(tmp_path / "t.png", "Thumbnails/thumbnail.png")
    content, error = preview(path, wait)
    assert error is None
    assert isinstance(content, ImagePreview)
    assert content.size == (20, 30)


def test_empty_document_falls_back_to_card(tmp_path, wait):
    content, error = preview(docx(tmp_path / "vazio.docx", ""), wait)
    assert content is None and error is None


def test_protected_document(tmp_path, wait):
    (tmp_path / "senha.docx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 512)
    content, error = preview(tmp_path / "senha.docx", wait)
    assert content is None
    assert "senha" in str(error)


def test_widgets_build(tmp_path, wait):
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
    Gtk.init()
    DocumentPreview(((1, "T"), (0, "p")), True).widget(None)
    SheetsPreview((("A", (("1", ""), ("", "2"))), ("B", (("x",),))), False).widget(None)
    SlidesPreview((("T", ("l",)), ("", ())), False).widget(None)


def test_xlsx_number_formats(tmp_path, wait, monkeypatch):
    brazilian = {**locale.localeconv(), "decimal_point": ",", "thousands_sep": ".", "grouping": [3, 0]}
    monkeypatch.setattr(locale, "localeconv", lambda: brazilian)
    styles = ('<numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;R$&quot;\\ #,##0.00;[Red]-#,##0.00"/></numFmts>'
              '<cellXfs><xf numFmtId="0"/><xf numFmtId="2"/><xf numFmtId="10"/><xf numFmtId="164"/>'
              '<xf numFmtId="3"/></cellXfs>')
    rows = ('<row r="1"><c r="A1"><v>2157.123456</v></c><c r="B1" s="1"><v>2157.126</v></c>'
            '<c r="C1" s="2"><v>0.1234</v></c><c r="D1" s="3"><v>1234567.891</v></c>'
            '<c r="E1" s="4"><v>-17187.5678</v></c></row>'
            '<row r="900"><c r="A900" s="1"/></row>')
    content, _ = preview(xlsx(tmp_path / "numeros.xlsx", [("A", rows)], styles=styles), wait)
    assert content.sheets[0][1] == (("2157,123456", "2157,13", "12,34%", "1.234.567,89", "-17.188"),)
    assert not content.truncated


def test_deeply_nested_word_tables(tmp_path, wait):
    cell = para("fundo")
    for _ in range(1500):
        cell = f"<w:tbl><w:tr><w:tc>{cell}</w:tc></w:tr></w:tbl>"
    content, error = preview(docx(tmp_path / "fundo.docx", para("topo") + cell), wait)
    assert error is None
    assert content.blocks == ((0, "topo"), (0, "fundo"))


def test_flat_odt(tmp_path, wait):
    path = tmp_path / "plano.fodt"
    path.write_text(f'<office:document {ODF} office:mimetype="application/vnd.oasis.opendocument.text">'
                    '<office:body><office:text><text:h text:outline-level="1">Título</text:h>'
                    '<text:p>Corpo  do\n texto</text:p></office:text></office:body></office:document>')
    content, error = preview(path, wait)
    assert content.blocks == ((1, "Título"), (0, "Corpo do texto"))


def test_doc(tmp_path, wait):
    content, error = preview(word(tmp_path / "antigo.doc", "Olá, mundo\rCélula 1\x07Célula 2\x07\x07Fim\r"), wait)
    assert error is None
    assert content.blocks == ((0, "Olá, mundo"), (0, "Célula 1\tCélula 2"), (0, "Fim"))


def test_encrypted_doc(tmp_path, wait):
    content, error = preview(word(tmp_path / "senha.doc", "segredo\r", encrypted=True), wait)
    assert content is None
    assert "senha" in str(error)


def test_xls(tmp_path, wait):
    path = excel(tmp_path / "antigo.xls", "Vendas", [(0, 0, "Mês"), (0, 1, "Total"), (1, 0, "Jan"), (1, 1, 42.0)])
    content, error = preview(path, wait)
    assert error is None
    assert content.sheets == (("Vendas", (("Mês", "Total"), ("Jan", "42"))),)


def test_ppt(tmp_path, wait):
    content, error = preview(powerpoint(tmp_path / "antigo.ppt", [("Primeiro", "Corpo um"), ("Segundo", "Corpo dois")]), wait)
    assert error is None
    assert content.slides == (("Primeiro", ("Corpo um",)), ("Segundo", ("Corpo dois",)))


def test_not_ole_file_with_doc_extension(tmp_path, wait):
    (tmp_path / "falso.doc").write_bytes(b"texto qualquer" * 100)
    content, error = preview(tmp_path / "falso.doc", wait)
    assert content is None


def test_tables_past_the_grid_limit_become_lines(tmp_path, wait, monkeypatch):
    monkeypatch.setattr(parsing, "MAX_GRID_CELLS", 4)
    table = ("<w:tbl><w:tr><w:tc>" + para("A") + "</w:tc><w:tc>" + para("B") + "</w:tc></w:tr>"
             "<w:tr><w:tc>" + para("C") + "</w:tc><w:tc>" + para("D") + "</w:tc></w:tr></w:tbl>")
    content, _ = preview(docx(tmp_path / "tabelas.docx", table * 2), wait)
    assert content.blocks == ((TABLE, (("A", "B"), ("C", "D"))), (0, "A\tB"), (0, "C\tD"))
