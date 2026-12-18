import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkWayland", "4.0")
from gi.repository import Adw, Gdk, GdkWayland, GLib, Gtk

from unveil.core.controller import Controller
from unveil.providers.image import ImagePreview

ARROWS = {
    Gdk.KEY_Left: Gtk.DirectionType.LEFT,
    Gdk.KEY_Right: Gtk.DirectionType.RIGHT,
    Gdk.KEY_Up: Gtk.DirectionType.UP,
    Gdk.KEY_Down: Gtk.DirectionType.DOWN,
}
BACKWARD = (Gtk.DirectionType.LEFT, Gtk.DirectionType.UP)


class Window(Adw.ApplicationWindow):
    def __init__(self, app, providers):
        super().__init__(application=app, default_width=960, default_height=680,
                         title="Unveil")
        self._info = None
        self._spinner = 0
        self._navigate = self._step
        self._controller = Controller(providers, self)

        self._title = Adw.WindowTitle()
        self._previous = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Anterior")
        self._next = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Próximo")
        self._counter = Gtk.Label(css_classes=["dim-label", "numeric"])
        self._previous.connect("clicked", lambda _: self._controller.step(-1))
        self._next.connect("clicked", lambda _: self._controller.step(1))
        self._open = Gtk.Button(label="Abrir", tooltip_text="Abrir no aplicativo padrão (Enter)",
                                sensitive=False)
        self._open.connect("clicked", lambda _: self._launch())

        header = Adw.HeaderBar(title_widget=self._title)
        navigation = Gtk.Box(css_classes=["linked"])
        navigation.append(self._previous)
        navigation.append(self._next)
        header.pack_start(navigation)
        header.pack_start(self._counter)
        header.pack_end(self._open)

        self._picture = Gtk.Picture(content_fit=Gtk.ContentFit.SCALE_DOWN,
                                    can_shrink=True, margin_top=12, margin_bottom=12,
                                    margin_start=12, margin_end=12)
        self._status = Adw.StatusPage()
        self._stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                                transition_duration=120)
        self._stack.add_named(Gtk.Box(), "blank")
        self._stack.add_named(Adw.Spinner(width_request=32, height_request=32,
                                          halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER),
                              "loading")
        self._stack.add_named(self._picture, "image")
        self._stack.add_named(self._status, "status")

        view = Adw.ToolbarView(content=self._stack)
        view.add_top_bar(header)
        self.set_content(view)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key_pressed)
        self.add_controller(keys)
        self.connect("close-request", self._close_request)

    def show_files(self, files, navigate=None):
        """navigate(direction) replaces local navigation, e.g. to move the selection in Nautilus."""
        self._navigate = navigate or self._step
        self._controller.show(files)

    def attach_to(self, parent_handle):
        """Keeps the preview above the Nautilus window that asked for it."""
        kind, _, handle = parent_handle.partition(":")
        if kind != "wayland" or not handle:
            return
        self.realize()
        surface = self.get_surface()
        if isinstance(surface, GdkWayland.WaylandToplevel):
            surface.set_transient_for_exported(handle)

    def _step(self, direction):
        self._controller.step(-1 if direction in BACKWARD else 1)

    def loading(self, file, index, count):
        self._info = None
        self._open.set_sensitive(False)
        self._title.set_title(file.get_basename() or file.get_uri())
        self._title.set_subtitle("")
        many = count > 1
        self._previous.set_visible(many)
        self._next.set_visible(many)
        self._counter.set_visible(many)
        self._counter.set_label(f"{index + 1} de {count}")
        self._previous.set_sensitive(index > 0)
        self._next.set_sensitive(index < count - 1)
        self._picture.set_paintable(None)
        self._cancel_spinner()
        self._stack.set_visible_child_name("blank")
        # Only show the spinner when loading is slow enough to be noticed.
        self._spinner = GLib.timeout_add(150, self._show_spinner)

    def _show_spinner(self):
        self._spinner = 0
        self._stack.set_visible_child_name("loading")
        return GLib.SOURCE_REMOVE

    def _cancel_spinner(self):
        if self._spinner:
            GLib.source_remove(self._spinner)
            self._spinner = 0

    def described(self, info):
        self._info = info
        self._title.set_title(info.name)
        self._title.set_subtitle(info.summary())
        self._open.set_sensitive(True)

    def loaded(self, info, content):
        self._cancel_spinner()
        if isinstance(content, ImagePreview):
            self._title.set_subtitle(f"{info.summary()} · {content.width} × {content.height}")
            self._picture.set_paintable(content.texture)
            self._stack.set_visible_child_name("image")
        else:
            self._show_status(info, "Sem prévia para este tipo de arquivo.")

    def failed(self, info, error):
        self._cancel_spinner()
        self._show_status(info, str(error))

    def _show_status(self, info, message):
        if info:
            self._status.set_title(info.name)
            lines = [info.summary()]
            if info.modified:
                lines.append("Modificado em " + info.modified.to_local().format("%x %H:%M"))
            lines.append(message)
            self._status.set_description(GLib.markup_escape_text("\n".join(lines)))
            self._status.set_paintable(self._icon(info.icon))
        else:
            self._status.set_title("Não foi possível abrir")
            self._status.set_description(GLib.markup_escape_text(message))
            self._status.set_icon_name("dialog-warning-symbolic")
        self._stack.set_visible_child_name("status")

    def _icon(self, gicon):
        if gicon is None:
            return None
        theme = Gtk.IconTheme.get_for_display(self.get_display())
        return theme.lookup_by_gicon(gicon, 128, self.get_scale_factor(),
                                     Gtk.TextDirection.NONE, Gtk.IconLookupFlags.NONE)

    def _launch(self):
        if self._info is None:
            return
        Gtk.FileLauncher.new(self._info.file).launch(self, None, self._launched)

    def _launched(self, launcher, result):
        try:
            launcher.launch_finish(result)
        except GLib.Error as error:
            if not error.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self._show_status(self._info, "Não foi possível abrir: " + error.message)
            return
        self.close()

    def _key_pressed(self, _controller, keyval, _keycode, state):
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        if keyval in (Gdk.KEY_Escape, Gdk.KEY_space):
            self.close()
        elif keyval in ARROWS:
            self._navigate(ARROWS[keyval])
        elif keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._launch()
        else:
            return False
        return True

    def _close_request(self, _window):
        self._controller.stop()
        self._cancel_spinner()
        return False
