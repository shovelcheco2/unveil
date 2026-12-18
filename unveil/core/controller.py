from gi.repository import Gio

from unveil.core import fileinfo
from unveil.providers import pick


class Controller:
    """Shows one file of a list at a time.

    Every navigation bumps the generation and cancels the previous load, so a
    slow result for a file the user already left never reaches the view.
    """

    def __init__(self, providers, view):
        self._providers = providers
        self._view = view
        self._files = []
        self._index = 0
        self._generation = 0
        self._cancellable = None

    @property
    def index(self):
        return self._index

    @property
    def count(self):
        return len(self._files)

    def show(self, files):
        self._files = list(files)
        if self._files:
            self._go(0)

    def step(self, delta):
        target = self._index + delta
        if self._files and 0 <= target < len(self._files):
            self._go(target)
            return True
        return False

    def stop(self):
        self._generation += 1
        if self._cancellable:
            self._cancellable.cancel()
            self._cancellable = None

    def _go(self, index):
        self.stop()
        self._index = index
        generation = self._generation
        cancellable = self._cancellable = Gio.Cancellable()
        current = lambda: generation == self._generation

        self._view.loading(self._files[index], index, len(self._files))

        def content_ready(info, content, error):
            if not current():
                return
            if error:
                self._view.failed(info, error)
            else:
                self._view.loaded(info, content)

        def info_ready(info, error):
            if not current():
                return
            if error:
                self._view.failed(None, error)
                return
            self._view.described(info)
            if not info.readable:
                self._view.failed(info, fileinfo.PreviewError("Sem permissão para ler este arquivo."))
                return
            provider = pick(self._providers, info)
            if provider is None:
                self._view.loaded(info, None)
                return
            provider.load(info, cancellable, lambda content, error: content_ready(info, content, error))

        fileinfo.query(self._files[index], cancellable, info_ready)
