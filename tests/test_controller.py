from gi.repository import Gio

from imagens import png
from unveil.core.controller import Controller


class View:
    def __init__(self):
        self.events = []

    def loading(self, file, index, count):
        self.events.append(("loading", file.get_basename(), index, count))

    def described(self, info):
        self.events.append(("described", info.name))

    def loaded(self, info, content):
        self.events.append(("loaded", info.name, content))

    def failed(self, info, error):
        self.events.append(("failed", info.name if info else None, str(error)))

    def last(self, kind):
        return [e for e in self.events if e[0] == kind]


class ManualProvider:
    """Holds every load until the test releases it."""

    def __init__(self):
        self.pending = []

    def can_handle(self, info):
        return info.name.endswith(".png")

    def load(self, info, cancellable, callback):
        self.pending.append((info, cancellable, callback))


def files(tmp_path, *names):
    result = []
    for name in names:
        png(tmp_path / name, 2, 2)
        result.append(Gio.File.new_for_path(str(tmp_path / name)))
    return result


def test_stale_result_never_reaches_view(tmp_path, wait):
    view, provider = View(), ManualProvider()
    controller = Controller([provider], view)
    controller.show(files(tmp_path, "a.png", "b.png"))
    wait(lambda: len(provider.pending) == 1)

    assert controller.step(1)
    wait(lambda: len(provider.pending) == 2)
    (_, first_cancellable, first_callback), (b_info, _, b_callback) = provider.pending
    assert first_cancellable.is_cancelled()

    first_callback("conteúdo de a", None)
    b_callback("conteúdo de b", None)
    assert view.last("loaded") == [("loaded", "b.png", "conteúdo de b")]


def test_stop_cancels_and_silences(tmp_path, wait):
    view, provider = View(), ManualProvider()
    controller = Controller([provider], view)
    controller.show(files(tmp_path, "a.png"))
    wait(lambda: provider.pending)
    controller.stop()
    _, cancellable, callback = provider.pending[0]
    assert cancellable.is_cancelled()
    callback("tarde demais", None)
    assert view.last("loaded") == []


def test_navigation_stays_in_bounds(tmp_path, wait):
    view = View()
    controller = Controller([], view)
    controller.show(files(tmp_path, "a.png", "b.png"))
    assert not controller.step(-1)
    assert controller.step(1)
    assert not controller.step(1)
    assert controller.index == 1
    assert [e[1:] for e in view.last("loading")] == [("a.png", 0, 2), ("b.png", 1, 2)]


def test_unsupported_type_falls_back_to_metadata(tmp_path, wait):
    (tmp_path / "x.bin").write_bytes(b"\0\1")
    view = View()
    Controller([ManualProvider()], view).show([Gio.File.new_for_path(str(tmp_path / "x.bin"))])
    wait(lambda: view.last("loaded"))
    assert view.last("loaded") == [("loaded", "x.bin", None)]


def test_missing_file_fails_without_info(tmp_path, wait):
    view = View()
    Controller([], view).show([Gio.File.new_for_path(str(tmp_path / "nada.png"))])
    wait(lambda: view.last("failed"))
    assert view.last("failed")[0][1] is None


def test_provider_error_is_shown(tmp_path, wait):
    view, provider = View(), ManualProvider()
    Controller([provider], view).show(files(tmp_path, "a.png"))
    wait(lambda: provider.pending)
    provider.pending[0][2](None, Exception("quebrou"))
    assert view.last("failed") == [("failed", "a.png", "quebrou")]
