import os

from gi.repository import Gio

from imagens import png
from unveil.core import fileinfo


def query(path_or_file, wait):
    file = path_or_file if isinstance(path_or_file, Gio.File) else Gio.File.new_for_path(str(path_or_file))
    results = []
    fileinfo.query(file, None, lambda info, error: results.append((info, error)))
    wait(lambda: results)
    return results[0]


def test_reads_metadata_of_name_with_shell_characters(tmp_path, wait):
    path = tmp_path / "Férias $(rm -rf ~) 'x'.png"
    png(path, 4, 3)
    info, error = query(path, wait)
    assert error is None
    assert info.name == path.name
    assert info.content_type == "image/png"
    assert info.kind == Gio.FileType.REGULAR
    assert info.size == path.stat().st_size
    assert info.readable


def test_missing_file_has_friendly_message(tmp_path, wait):
    info, error = query(tmp_path / "sumiu.png", wait)
    assert info is None
    assert str(error) == "O arquivo não existe mais ou foi movido."


def test_unreadable_file_is_reported(tmp_path, wait):
    path = tmp_path / "trancado.png"
    png(path, 2, 2)
    os.chmod(path, 0)
    info, error = query(path, wait)
    assert error is None
    assert not info.readable


def test_remote_uri_is_refused(wait):
    info, error = query(Gio.File.new_for_uri("https://example.com/a.png"), wait)
    assert info is None
    assert "locais" in str(error)


def test_summary_skips_size_for_folders(tmp_path, wait):
    info, _ = query(tmp_path, wait)
    assert info.summary() == info.description
