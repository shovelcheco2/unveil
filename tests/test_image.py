from gi.repository import Gio

from imagens import png
from unveil.core import fileinfo
from unveil.providers import image
from unveil.providers.image import ImagePreview, ImageProvider


def describe(path, wait):
    results = []
    fileinfo.query(Gio.File.new_for_path(str(path)), None, lambda info, error: results.append(info))
    wait(lambda: results)
    return results[0]


def load(provider, info, wait, cancellable=None):
    results = []
    provider.load(info, cancellable, lambda content, error: results.append((content, error)))
    wait(lambda: results, timeout=15)
    return results[0]


def test_handles_images_only(tmp_path, wait):
    png(tmp_path / "a.png", 2, 2)
    (tmp_path / "a.txt").write_text("oi")
    provider = ImageProvider()
    assert provider.can_handle(describe(tmp_path / "a.png", wait))
    assert not provider.can_handle(describe(tmp_path / "a.txt", wait))
    assert not provider.can_handle(describe(tmp_path, wait))


def test_loads_rgb_and_rgba(tmp_path, wait):
    provider = ImageProvider()
    for name, alpha in (("rgb.png", False), ("rgba.png", True)):
        png(tmp_path / name, 7, 5, alpha=alpha)
        content, error = load(provider, describe(tmp_path / name, wait), wait)
        assert error is None
        assert isinstance(content, ImagePreview)
        assert (content.width, content.height) == (7, 5)


def test_corrupted_image_fails_with_message(tmp_path, wait):
    path = tmp_path / "ruim.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"lixo" * 20)
    content, error = load(ImageProvider(), describe(path, wait), wait)
    assert content is None
    assert "decodificar" in str(error)


def test_refuses_huge_images(tmp_path, wait, monkeypatch):
    monkeypatch.setattr(image, "MAX_PIXELS", 10)
    png(tmp_path / "grande.png", 4, 4)
    content, error = load(ImageProvider(), describe(tmp_path / "grande.png", wait), wait)
    assert content is None
    assert "grande demais" in str(error)


def test_cancelled_load_reports_error(tmp_path, wait):
    png(tmp_path / "a.png", 64, 64)
    cancellable = Gio.Cancellable()
    cancellable.cancel()
    content, error = load(ImageProvider(), describe(tmp_path / "a.png", wait), wait, cancellable)
    assert content is None
    assert error is not None
