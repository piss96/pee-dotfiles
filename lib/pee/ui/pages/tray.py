"""System Tray settings page."""

from __future__ import annotations

from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore


def build_tray_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="System Tray", icon_name="preferences-desktop-apps-symbolic")
    tray = settings["tray"]

    layout_group = Adw.PreferencesGroup(
        title="System Tray Layout",
        description="Controls how background tray icons render inside Waybar.",
    )
    size_adj = Gtk.Adjustment(value=int(tray.get("icon_size", 16)), lower=12, upper=28, step_increment=1)
    size_row = Adw.SpinRow(title="Tray Icon Size (px)", adjustment=size_adj)
    size_row.connect("notify::value", lambda r, *_: (tray.__setitem__("icon_size", int(r.get_value())), mark_dirty()))
    layout_group.add(size_row)

    sp_adj = Gtk.Adjustment(value=int(tray.get("spacing", 8)), lower=2, upper=20, step_increment=1)
    sp_row = Adw.SpinRow(title="Icon Spacing (px)", adjustment=sp_adj)
    sp_row.connect("notify::value", lambda r, *_: (tray.__setitem__("spacing", int(r.get_value())), mark_dirty()))
    layout_group.add(sp_row)

    rev_sw = Adw.SwitchRow(title="Reverse Icon Direction", active=bool(tray.get("reverse_direction", False)))
    rev_sw.connect("notify::active", lambda r, *_: (tray.__setitem__("reverse_direction", r.get_active()), mark_dirty()))
    layout_group.add(rev_sw)
    page.add(layout_group)

    applets_group = Adw.PreferencesGroup(
        title="Optional Tray Applets",
        description="Keep these off for lowest RAM usage — Waybar's native Network, Bluetooth, and Battery/Power modules already work without extra tray daemons.",
    )
    for key, title, sub in (
        ("show_fcitx_tray", "Fcitx5 Input Method Indicator", "Shows Vietnamese Telex / English layout state in tray"),
        ("show_network_applet", "NetworkManager Tray Applet (nm-applet)", "Optional legacy tray icon"),
        ("show_bluetooth_applet", "Blueman Tray Applet", "Optional Bluetooth tray icon"),
        ("show_udiskie", "Removable Drive Automount (udiskie)", "Auto-mounts USB drives with tray eject button"),
    ):
        sw = Adw.SwitchRow(title=title, subtitle=sub, active=bool(tray.get(key, False)))
        sw.connect("notify::active", lambda r, _p, k=key: (tray.__setitem__(k, r.get_active()), mark_dirty()))
        applets_group.add(sw)
    page.add(applets_group)

    return page
