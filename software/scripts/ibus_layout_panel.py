#!/usr/bin/env python3
"""Optional IBus panel: synchronize Squeekboard labels with Hangul input mode.

Run only in the explicitly configured Korean touchscreen session. Handles
input-mode properties only; preedit/candidate UI calls are ignored. No input
contents or property objects are logged or persisted.
Requires the distribution's python3-gi and gir1.2-ibus-1.0 packages.
"""
import signal


def layout_for_property(key, state):
    if key != 'InputMode':
        return None
    return {0: 'us', 1: 'kr'}.get(state)


def main():
    import gi
    gi.require_version('IBus', '1.0')
    from gi.repository import Gio, GLib, IBus
    IBus.init()
    bus = IBus.Bus.new()
    if not bus.is_connected():
        raise RuntimeError('IBus session is unavailable')
    # DO_NOT_QUEUE: do not replace an existing desktop panel.
    if bus.request_name(IBus.SERVICE_PANEL, 4) != 1:
        raise RuntimeError('An IBus panel is already registered')
    settings = Gio.Settings.new('org.gnome.desktop.input-sources')
    loop = GLib.MainLoop()

    class LayoutPanel(IBus.PanelService):
        def __init__(self):
            super().__init__(connection=bus.get_connection(), object_path=IBus.PATH_PANEL)
            self.pending = None

        def apply_property(self, prop):
            layout = layout_for_property(prop.get_key(), int(prop.get_state()))
            if layout is None:
                return
            if self.pending is not None:
                GLib.source_remove(self.pending)

            def update():
                self.pending = None
                sources = [('xkb', layout)]
                if settings.get_value('sources').unpack() != sources:
                    settings.set_value('sources', GLib.Variant('a(ss)', sources))
                return GLib.SOURCE_REMOVE

            self.pending = GLib.idle_add(update)

        def do_register_properties(self, props):
            index = 0
            while True:
                prop = props.get(index)
                if prop is None:
                    break
                self.apply_property(prop)
                index += 1

        def do_update_property(self, prop):
            self.apply_property(prop)

    panel = LayoutPanel()
    bus.connect('disconnected', lambda *_: loop.quit())
    for signum in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signum, lambda: (loop.quit(), False)[1])
    try:
        loop.run()
    finally:
        if panel.pending is not None:
            GLib.source_remove(panel.pending)
        panel.destroy()


if __name__ == '__main__':
    main()
