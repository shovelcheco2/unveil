import shutil
import tarfile
import zipfile

import cairo
import pytest
from gi.repository import Gio, GLib

from compactados import rar, seven_zip
from imagens import png
from unveil.core import fileinfo
from unveil.core.model import Card
from unveil.providers import default_providers, folder, pick
from unveil.providers.archive import ArchivePreview
from unveil.providers.font import FontPreview
from unveil.providers.image import ImagePreview, VECTOR_SIDE
from unveil.providers.media import MediaPreview
from unveil.providers.office import OfficeProvider
from unveil.providers.pdf import PdfPreview, render
from unveil.providers.text import MAX_BYTES, TextPreview

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32"><rect width="64" height="32" fill="red"/></svg>'


def describe(path, wait):
    results = []
    fileinfo.query(Gio.File.new_for_path(str(path)), None, lambda info, error: results.append(info))
    wait(lambda: results)
    return results[0]


def preview(path, wait):
    info = describe(path, wait)
    provider = pick(default_providers(), info)
    assert provider is not None, f"sem provider para {info.content_type}"
    results = []
    provider.load(info, None, lambda content, error: results.append((content, error)))
    wait(lambda: results, timeout=15)
    return results[0]


def pdf(path, pages):
    surface = cairo.PDFSurface(str(path), 595, 842)
    context = cairo.Context(surface)
    for number in range(pages):
        context.move_to(72, 72)
        context.show_text(f"Página {number + 1}")
        context.show_page()
    surface.finish()


def test_pdf(tmp_path, wait):
    pdf(tmp_path / "doc.pdf", 3)
    content, error = preview(tmp_path / "doc.pdf", wait)
    assert error is None
    assert isinstance(content, PdfPreview)
    assert content.pages == 3
    width, height = content.size
    assert height > width
    page = content.document.get_page(0)
    texture = render(page, *page.get_size())
    assert texture.get_width() > 0 and texture.get_height() > texture.get_width()


def test_corrupted_pdf(tmp_path, wait):
    (tmp_path / "ruim.pdf").write_bytes(b"%PDF-1.4\nlixo")
    content, error = preview(tmp_path / "ruim.pdf", wait)
    assert content is None
    assert "PDF" in str(error)


def test_code_is_text(tmp_path, wait):
    (tmp_path / "app.py").write_text("print('olá')\n")
    content, error = preview(tmp_path / "app.py", wait)
    assert isinstance(content, TextPreview)
    assert content.text == "print('olá')\n"
    assert not content.truncated


def test_long_text_is_truncated_on_line_boundary(tmp_path, wait):
    (tmp_path / "log.txt").write_text("linha\n" * (MAX_BYTES // 3))
    content, _ = preview(tmp_path / "log.txt", wait)
    assert content.truncated
    assert content.text.endswith("linha")
    assert len(content.text.encode()) <= MAX_BYTES


def test_binary_disguised_as_text_falls_back(tmp_path, wait):
    (tmp_path / "dados.txt").write_bytes(b"abc\0def")
    content, error = preview(tmp_path / "dados.txt", wait)
    assert content is None and error is None


def test_svg_is_rendered_large(tmp_path, wait):
    (tmp_path / "icone.svg").write_text(SVG)
    content, error = preview(tmp_path / "icone.svg", wait)
    assert error is None
    assert isinstance(content, ImagePreview)
    assert (content.width, content.height) == (VECTOR_SIDE, VECTOR_SIDE // 2)


def test_folder(tmp_path, wait):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.bin").write_bytes(b"x" * 1000)
    (tmp_path / "b.bin").write_bytes(b"x" * 500)
    content, error = preview(tmp_path, wait)
    assert error is None
    assert content == Card(("2 itens", f"{GLib.format_size(1500)} no total"))


def test_empty_folder(tmp_path, wait):
    content, _ = preview(tmp_path, wait)
    assert content.lines[0] == "Vazia"


def test_folder_scan_stops_at_time_limit(tmp_path, wait, monkeypatch):
    monkeypatch.setattr(folder, "TIME_LIMIT", -1)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.bin").write_bytes(b"x")
    content, _ = preview(tmp_path, wait)
    assert content.lines[1].startswith("Mais de")


def test_zip(tmp_path, wait):
    with zipfile.ZipFile(tmp_path / "pacote.zip", "w") as archive:
        archive.writestr("pasta/", "")
        archive.writestr("pasta/a.txt", "a" * 100)
        archive.writestr("b.txt", "b" * 50)
    content, error = preview(tmp_path / "pacote.zip", wait)
    assert isinstance(content, ArchivePreview)
    assert (content.files, content.total, content.complete) == (2, 150, True)
    assert content.summary() == f"2 arquivos · {GLib.format_size(150)} descompactado"


def test_tar_gz(tmp_path, wait):
    source = tmp_path / "a.txt"
    source.write_text("x" * 10)
    with tarfile.open(tmp_path / "pacote.tar.gz", "w:gz") as archive:
        archive.add(source, arcname="a.txt")
    content, _ = preview(tmp_path / "pacote.tar.gz", wait)
    assert content.entries == (("a.txt", 10),)


def test_7z(tmp_path, wait):
    seven_zip(tmp_path / "pacote.7z", {".": None, "pasta": None, "pasta/a.txt": b"a" * 100, "b.txt": b"b" * 50})
    content, _ = preview(tmp_path / "pacote.7z", wait)
    assert isinstance(content, ArchivePreview)
    assert sorted(content.entries) == [("b.txt", 50), ("pasta/", 0), ("pasta/a.txt", 100)]
    assert (content.files, content.total) == (2, 150)


def test_rar(tmp_path, wait):
    rar(tmp_path / "pacote.rar", {"pasta": None, "pasta/a.txt": b"a" * 100})
    content, _ = preview(tmp_path / "pacote.rar", wait)
    assert content.entries == (("pasta/", 0), ("pasta/a.txt", 100))
    assert content.files == 1


def test_corrupted_rar(tmp_path, wait):
    (tmp_path / "ruim.rar").write_bytes(b"Rar!\x1a\x07\x00lixo")
    content, error = preview(tmp_path / "ruim.rar", wait)
    assert content is None
    assert "corrompido" in str(error)


def test_corrupted_zip(tmp_path, wait):
    (tmp_path / "ruim.zip").write_bytes(b"PK\x03\x04lixo")
    content, error = preview(tmp_path / "ruim.zip", wait)
    assert content is None
    assert "compactado" in str(error)


def test_office_files_are_not_listed_as_zip(tmp_path, wait):
    with zipfile.ZipFile(tmp_path / "texto.docx", "w") as archive:
        archive.writestr("word/document.xml", "<x/>")
    assert isinstance(pick(default_providers(), describe(tmp_path / "texto.docx", wait)), OfficeProvider)


def test_font(tmp_path, wait):
    system = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not Gio.File.new_for_path(system).query_exists(None):
        pytest.skip("DejaVu Sans não instalada")
    shutil.copy(system, tmp_path / "-fonte.ttf")
    content, error = preview(tmp_path / "-fonte.ttf", wait)
    assert error is None
    assert isinstance(content, FontPreview)
    assert content.family == "DejaVu Sans"


def test_media(tmp_path, wait):
    (tmp_path / "som.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")
    content, _ = preview(tmp_path / "som.wav", wait)
    assert isinstance(content, MediaPreview)
    assert not content.video
