import subprocess

import pytest
from gi.repository import Gio, GLib

from unveil import previewer
from unveil.previewer import Previewer


class Target:
    def __init__(self):
        self.calls = []
        self.navigate = None
        self.previewer = None

    def show(self, uri, handle, token, navigate):
        self.calls.append(("show", uri, handle, token))
        self.navigate = navigate
        self.previewer.set_visible(True)

    def close(self):
        self.calls.append(("close",))
        self.previewer.set_visible(False)


@pytest.fixture
def bus(wait):
    daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                              stdout=subprocess.PIPE, text=True)
    address = daemon.stdout.readline().strip()
    flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
             | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
    service = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
    client = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)

    target = Target()
    target.previewer = Previewer(target)
    target.previewer.export(service)

    def owned():
        reply = client.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                 "org.freedesktop.DBus", "NameHasOwner",
                                 GLib.Variant("(s)", (previewer.NAME,)), None,
                                 Gio.DBusCallFlags.NONE, -1, None)
        return reply.unpack()[0]

    wait(owned)
    yield client, target
    target.previewer.unexport()
    service.close_sync(None)
    client.close_sync(None)
    daemon.terminate()
    daemon.wait()


def call(client, wait, method, params=None, interface=previewer.INTERFACE):
    results = []
    client.call(previewer.NAME, previewer.PATH, interface, method, params, None,
                Gio.DBusCallFlags.NONE, -1, None,
                lambda c, r: results.append(c.call_finish(r)))
    wait(lambda: results)


def visible(client, wait):
    results = []
    client.call(previewer.NAME, previewer.PATH, "org.freedesktop.DBus.Properties", "Get",
                GLib.Variant("(ss)", (previewer.INTERFACE, "Visible")), None,
                Gio.DBusCallFlags.NONE, -1, None,
                lambda c, r: results.append(c.call_finish(r)))
    wait(lambda: results)
    return results[0].unpack()[0]


def show(client, wait, uri, close_if_shown):
    call(client, wait, "ShowFile",
         GLib.Variant("(ssbs)", (uri, "wayland:abc", close_if_shown, "token")))


def test_space_opens_then_closes(bus, wait):
    client, target = bus
    show(client, wait, "file:///tmp/a.png", True)
    assert target.calls == [("show", "file:///tmp/a.png", "wayland:abc", "token")]
    assert visible(client, wait)

    show(client, wait, "file:///tmp/a.png", True)
    assert target.calls[-1] == ("close",)
    assert not visible(client, wait)


def test_selection_change_updates_open_preview(bus, wait):
    client, target = bus
    show(client, wait, "file:///tmp/a.png", True)
    show(client, wait, "file:///tmp/b.png", False)
    assert target.calls[-1][1] == "file:///tmp/b.png"
    assert visible(client, wait)


def test_close_method(bus, wait):
    client, target = bus
    show(client, wait, "file:///tmp/a.png", True)
    call(client, wait, "Close")
    assert not visible(client, wait)


def test_arrow_emits_selection_event_as_nautilus_reads_it(bus, wait):
    client, target = bus
    received = []
    client.signal_subscribe(None, previewer.INTERFACE, "SelectionEvent", previewer.PATH, None,
                            Gio.DBusSignalFlags.NONE,
                            lambda *args: received.append(args[5]))
    show(client, wait, "file:///tmp/a.png", True)
    target.navigate(5)
    wait(lambda: received)
    assert received[0].get_type_string() == "(u)"
    assert received[0].unpack() == (5,)


def test_desktop_icons_open_and_close_through_legacy_interface(bus, wait):
    client, target = bus
    params = GLib.Variant("(sib)", ("file:///tmp/a.png", 0, True))
    call(client, wait, "ShowFile", params, previewer.LEGACY_INTERFACE)
    assert target.calls == [("show", "file:///tmp/a.png", "", "")]
    assert target.navigate is None
    assert visible(client, wait)

    call(client, wait, "ShowFile", params, previewer.LEGACY_INTERFACE)
    assert target.calls[-1] == ("close",)
