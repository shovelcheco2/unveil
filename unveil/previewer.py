import logging

from gi.repository import Gio, GLib

NAME = "org.gnome.NautilusPreviewer"
PATH = "/org/gnome/NautilusPreviewer"
INTERFACE = "org.gnome.NautilusPreviewer2"
LEGACY_INTERFACE = "org.gnome.NautilusPreviewer"

# Same contract as GNOME Sushi; Nautilus has these names hardcoded.
# Desktop Icons NG, the Ubuntu desktop, still calls the legacy interface.
XML = f"""
<node>
  <interface name="{INTERFACE}">
    <method name="ShowFile">
      <arg type="s" direction="in" name="uri"/>
      <arg type="s" direction="in" name="windowHandle"/>
      <arg type="b" direction="in" name="closeIfAlreadyShown"/>
      <arg type="s" direction="in" name="activationToken"/>
    </method>
    <method name="Close"/>
    <property name="ParentHandle" type="s" access="read"/>
    <property name="Visible" type="b" access="read"/>
    <signal name="SelectionEvent">
      <arg type="u" name="direction"/>
    </signal>
  </interface>
  <interface name="{LEGACY_INTERFACE}">
    <method name="ShowFile">
      <arg type="s" direction="in" name="uri"/>
      <arg type="i" direction="in" name="parentXid"/>
      <arg type="b" direction="in" name="closeIfAlreadyShown"/>
    </method>
  </interface>
</node>
"""

log = logging.getLogger(__name__)


class Previewer:
    """Answers the Space key in Nautilus and on the desktop.

    The interface is driven by an object with show(uri, handle, token, navigate),
    close() and visible, so it can be tested without a window.
    """

    def __init__(self, target):
        self._target = target
        self._connection = None
        self._registrations = []
        self._owner = 0
        self._parent = ""
        self._visible = False

    def export(self, connection):
        self._connection = connection
        self._registrations = [
            connection.register_object_with_closures2(PATH, info, self._call, self._get, None)
            for info in Gio.DBusNodeInfo.new_for_xml(XML).interfaces]
        self._owner = Gio.bus_own_name_on_connection(
            connection, NAME, Gio.BusNameOwnerFlags.NONE,
            None, lambda *_: log.info("outro previewer já usa %s", NAME))

    def unexport(self):
        if self._owner:
            Gio.bus_unown_name(self._owner)
            self._owner = 0
        for registration in self._registrations:
            self._connection.unregister_object(registration)
        self._registrations = []
        self._connection = None

    def set_visible(self, visible):
        if visible == self._visible:
            return
        self._visible = visible
        self._changed({"Visible": GLib.Variant("b", visible)})

    def _call(self, _connection, _sender, _path, interface, method, params, invocation):
        if method == "ShowFile":
            if interface == LEGACY_INTERFACE:
                uri, _xid, close_if_shown = params.unpack()
                handle, token, navigate = "", "", None
            else:
                uri, handle, close_if_shown, token = params.unpack()
                navigate = self._selection_event
            if close_if_shown and self._visible:
                self._target.close()
            else:
                if handle != self._parent:
                    self._parent = handle
                    self._changed({"ParentHandle": GLib.Variant("s", handle)})
                self._target.show(uri, handle, token, navigate)
        elif method == "Close":
            self._target.close()
        invocation.return_value(None)

    def _get(self, _connection, _sender, _path, _interface, name):
        if name == "Visible":
            return GLib.Variant("b", self._visible)
        if name == "ParentHandle":
            return GLib.Variant("s", self._parent)
        return None

    def _selection_event(self, direction):
        self._emit("SelectionEvent", GLib.Variant("(u)", (int(direction),)))

    def _changed(self, properties):
        changed = GLib.Variant("(sa{sv}as)", (INTERFACE, properties, []))
        self._emit("PropertiesChanged", changed, "org.freedesktop.DBus.Properties")

    def _emit(self, signal, params, interface=INTERFACE):
        if self._connection:
            self._connection.emit_signal(None, PATH, interface, signal, params)
