import logging
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib

from unveil import APP_ID, VERSION
from unveil.previewer import Previewer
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
        self._preview = None
        self._previewer = Previewer(self)

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)

    def do_startup(self):
        Adw.Application.do_startup(self)
        if self.get_flags() & Gio.ApplicationFlags.IS_SERVICE:
            # A cold start takes over a second; staying resident makes Space instant.
            self.hold()

    def do_dbus_register(self, connection, path):
        Adw.Application.do_dbus_register(self, connection, path)
        self._previewer.export(connection)
        return True

    def do_dbus_unregister(self, connection, path):
        self._previewer.unexport()
        Adw.Application.do_dbus_unregister(self, connection, path)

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
        window = self._window()
        window.show_files(files)
        window.present_when_ready()

    def show(self, uri, parent_handle, activation_token, navigate):
        window = self._window()
        window.show_files([Gio.File.new_for_uri(uri)], navigate)
        window.attach_to(parent_handle)
        if activation_token:
            window.set_startup_id(activation_token)
        window.present_when_ready()

    def close(self):
        if self._preview:
            self._preview.close()

    def _window(self):
        if self._preview is None:
            if self._providers is None:
                self._providers = default_providers()
            self._preview = Window(self, self._providers)
            self._preview.connect("map", lambda _: self._previewer.set_visible(True))
            self._preview.connect("unmap", self._unmapped)
        return self._preview

    def _unmapped(self, window):
        if window is self._preview:
            self._preview = None
        self._previewer.set_visible(False)


def main(argv):
    if os.environ.get("UNVEIL_DEBUG"):
        logging.basicConfig(level=logging.DEBUG)
    return Application().run(argv)
