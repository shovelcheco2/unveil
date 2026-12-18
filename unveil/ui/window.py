import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkWayland", "4.0")
from gi.repository import Adw, Gdk, GdkWayland, Gio, GLib, Gtk

from unveil.core.controller import Controller
from unveil.core.model import Card

ARROWS = {
    Gdk.KEY_Left: Gtk.DirectionType.LEFT,
    Gdk.KEY_Right: Gtk.DirectionType.RIGHT,
    Gdk.KEY_Up: Gtk.DirectionType.UP,
    Gdk.KEY_Down: Gtk.DirectionType.DOWN,
}
BACKWARD = (Gtk.DirectionType.LEFT, Gtk.DirectionType.UP)

SCREEN_SHARE = 0.8
MIN_WIDTH, MIN_HEIGHT = 420, 280
CARD_SIZE = (560, 260)

CSS = """
.unveil-name { font-size: 1.4em; font-weight: bold; }
.unveil-sheet > label { padding: 3px 10px; border-right: 1px solid alpha(currentColor, 0.1);
                        border-bottom: 1px solid alpha(currentColor, 0.1); }
.unveil-page { background: none; }
.unveil-table { border-top: 1px solid alpha(currentColor, 0.15); border-left: 1px solid alpha(currentColor, 0.15); }
.unveil-table > label { padding: 4px 10px; border-right: 1px solid alpha(currentColor, 0.15);
                        border-bottom: 1px solid alpha(currentColor, 0.15); }
"""


class Window(Adw.ApplicationWindow):
    def __init__(self, app, providers):
        super().__init__(application=app, default_width=CARD_SIZE[0],
                         default_height=CARD_SIZE[1], title="Unveil")
        self._info = None
        self._spinner = 0
        self._pending_present = False
        self._navigate = self._step
        self._controller = Controller(providers, self)

        self._title = Adw.WindowTitle()
        self._previous = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Anterior")
        self._next = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Próximo")
        self._counter = Gtk.Label(css_classes=["dim-label", "numeric"])
        self._previous.connect("clicked", lambda _: self._controller.step(-1))
        self._next.connect("clicked", lambda _: self._controller.step(1))
        self._open_icon = Gtk.Image(icon_name="document-open-symbolic")
        self._open = Gtk.Button(child=self._open_icon, tooltip_text="Abrir (Enter)",
                                sensitive=False)
        self._open.connect("clicked", lambda _: self._launch())
        fullscreen = Gtk.Button(icon_name="view-fullscreen-symbolic", tooltip_text="Tela cheia (F)")
        fullscreen.connect("clicked", lambda _: self._toggle_fullscreen())

        header = Adw.HeaderBar(title_widget=self._title, decoration_layout=":close")
        navigation = Gtk.Box(css_classes=["linked"])
        navigation.append(self._previous)
        navigation.append(self._next)
        header.pack_start(navigation)
        header.pack_start(self._counter)
        header.pack_end(fullscreen)
        header.pack_end(self._open)

        self._content = Adw.Bin()
        self._status = Adw.StatusPage()
        self._stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                                transition_duration=120)
        self._stack.add_named(Gtk.Box(), "blank")
        self._stack.add_named(Adw.Spinner(width_request=32, height_request=32,
                                          halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER),
                              "loading")
        self._stack.add_named(self._content, "content")
        self._stack.add_named(self._card(), "card")
        self._stack.add_named(self._status, "status")

        for button in (self._previous, self._next, self._open, fullscreen):
            button.set_focusable(False)

        view = Adw.ToolbarView(content=self._stack, top_bar_style=Adw.ToolbarStyle.FLAT)
        view.add_top_bar(header)
        self._header = header
        self.set_content(view)

        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # Capture phase: a focused header button would otherwise take Space and Enter.
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._key_pressed)
        self.add_controller(keys)
        self.connect("close-request", self._close_request)
        self.connect("unmap", lambda _: self._clear_content())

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

    def _card(self):
        self._card_icon = Gtk.Image(pixel_size=128)
        self._card_name = Gtk.Label(xalign=0, wrap=True, wrap_mode=2, max_width_chars=28,
                                    css_classes=["unveil-name"])
        self._card_details = Gtk.Label(xalign=0, wrap=True, max_width_chars=34,
                                       css_classes=["dim-label"])
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                       valign=Gtk.Align.CENTER)
        text.append(self._card_name)
        text.append(self._card_details)
        card = Gtk.Box(spacing=24, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                       margin_start=32, margin_end=32, margin_top=24, margin_bottom=32)
        card.append(self._card_icon)
        card.append(text)
        return card

    def _fit(self, width, height):
        """Sizes the window to the content, like Quick Look, within most of the screen."""
        if self.is_fullscreen() or self.is_maximized():
            return
        monitor = self._monitor()
        header = self._header.get_height() or 47
        if monitor:
            area = monitor.get_geometry()
            max_w = area.width * SCREEN_SHARE
            max_h = area.height * SCREEN_SHARE - header
            scale = min(1.0, max_w / width, max_h / height)
            width, height = width * scale, height * scale
        self.set_default_size(max(MIN_WIDTH, round(width)), max(MIN_HEIGHT, round(height + header)))

    def _monitor(self):
        display = self.get_display()
        surface = self.get_surface()
        if surface:
            monitor = display.get_monitor_at_surface(surface)
            if monitor:
                return monitor
        monitors = display.get_monitors()
        return monitors.get_item(0) if monitors.get_n_items() else None

    def present_when_ready(self):
        """Waits briefly for the first content so the window opens at its final size."""
        if self.get_visible():
            self.present()
            return
        self._pending_present = True
        GLib.timeout_add(300, self._present_pending)

    def _present_pending(self):
        if self._pending_present:
            self._pending_present = False
            self.present()
        return GLib.SOURCE_REMOVE

    def _toggle_fullscreen(self):
        if self.is_fullscreen():
            self.unfullscreen()
        else:
            self.fullscreen()

    def _step(self, direction):
        self._controller.step(-1 if direction in BACKWARD else 1)

    def loading(self, file, index, count):
        self._info = None
        self._open.set_sensitive(False)
        self._title.set_title(file.get_basename() or file.get_uri())
        many = count > 1
        self._previous.set_visible(many)
        self._next.set_visible(many)
        self._counter.set_visible(many)
        self._counter.set_label(f"{index + 1} de {count}")
        self._previous.set_sensitive(index > 0)
        self._next.set_sensitive(index < count - 1)
        self._cancel_spinner()
        self._stack.set_visible_child_name("blank")
        self._clear_content()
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
        app = Gio.AppInfo.get_default_for_type(info.content_type, False)
        if app and app.get_icon():
            self._open_icon.set_from_gicon(app.get_icon())
        else:
            self._open_icon.set_from_icon_name("document-open-symbolic")
        self._open.set_tooltip_text(f"Abrir com {app.get_name()} (Enter)" if app else "Abrir (Enter)")
        self._open.set_sensitive(True)

    def loaded(self, info, content):
        self._cancel_spinner()
        if content is None:
            self._show_card(info, None)
        elif isinstance(content, Card):
            self._show_card(info, None, content.lines)
        else:
            self._content.set_child(content.widget(self._fit))
            self._stack.set_visible_child_name("content")
            self._fit(*content.size)
            self._present_pending()

    def _clear_content(self):
        child = self._content.get_child()
        # Media keeps playing while its stream is referenced; stop it before dropping.
        stream = getattr(child, "stream", None)
        if stream:
            stream.pause()
        self._content.set_child(None)

    def failed(self, info, error):
        self._cancel_spinner()
        if info:
            self._show_card(info, str(error))
            return
        self._status.set_title("Não foi possível abrir")
        self._status.set_description(GLib.markup_escape_text(str(error)))
        self._status.set_icon_name("dialog-warning-symbolic")
        self._stack.set_visible_child_name("status")
        self._fit(*CARD_SIZE)
        self._present_pending()

    def _show_card(self, info, message, extra=()):
        lines = [info.summary(), *extra]
        if info.modified:
            lines.append("Modificado em " + info.modified.to_local().format("%x %H:%M"))
        if message:
            lines.append(message)
        self._card_name.set_label(info.name)
        self._card_details.set_label("\n".join(lines))
        self._card_icon.set_from_paintable(self._icon(info.icon))
        self._stack.set_visible_child_name("card")
        self._fit(*CARD_SIZE)
        self._present_pending()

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
                self._show_card(self._info, "Não foi possível abrir: " + error.message)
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
        elif keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self._toggle_fullscreen()
        else:
            return False
        return True

    def _close_request(self, _window):
        self._controller.stop()
        self._cancel_spinner()
        return False
