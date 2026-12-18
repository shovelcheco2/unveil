import logging
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib

from unveil import APP_ID, VERSION
from unveil.providers import default_providers
from unveil.ui.window import Window


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.set_option_context_parameter_string("ARQUIVO…")
        self.set_option_context_summary("Mostra uma prévia rápida dos arquivos, sem abri-los.")
        self.add_main_option("close", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Fecha a prévia aberta", None)
        self.add_main_option("version", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Mostra a versão", None)
        self._providers = None

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)

    def do_handle_local_options(self, options):
        if options.contains("version"):
            print(VERSION)
            return 0
        if options.contains("close"):
            self.register(None)
            if self.get_is_remote():
                self.activate_action("quit", None)
            return 0
        return -1

    def do_activate(self):
        print("Uso: unveil ARQUIVO…", file=sys.stderr)

    def do_open(self, files, _count, _hint):
        window = self.get_active_window()
        if window is None:
            if self._providers is None:
                self._providers = default_providers()
            window = Window(self, self._providers)
        window.show_files(files)
        window.present()


def main(argv):
    if os.environ.get("UNVEIL_DEBUG"):
        logging.basicConfig(level=logging.DEBUG)
    return Application().run(argv)
