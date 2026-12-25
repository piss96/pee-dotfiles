"""System Tray settings page: Clean icon sizing sliders and tucked optional applets."""

from __future__ import annotations

from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ..widgets import add_row_icon, make_slider_row


def build_tray_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = (notify_toast, window)
    page = Adw.PreferencesPage(title="System Tray", icon_name="preferences-desktop-apps-symbolic")
    tray = settings["tray"]

    layout_group = Adw.PreferencesGroup(
        title="Tray Appearance",
        description="Controls how background app icons render inside Waybar.",
    )

    layout_group.add(
        make_slider_row(
            "Icon Size",
            "",
            12,
            24,
            1,
            int(tray.get("icon_size", 15)),
            lambda v: (tray.__setitem__("icon_size", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="preferences-desktop-apps-symbolic",
        )
    )

    layout_group.add(
        make_slider_row(
            "Icon Spacing",
            "",
            2,
            16,
            1,
            int(tray.get("spacing", 6)),
            lambda v: (tray.__setitem__("spacing", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="view-grid-symbolic",
        )
    )

    rev_sw = Adw.SwitchRow(title="Reverse Icon Order", active=bool(tray.get("reverse_direction", False)))
    add_row_icon(rev_sw, "object-flip-horizontal-symbolic")
    rev_sw.connect("notify::active", lambda r, *_: (tray.__setitem__("reverse_direction", r.get_active()), mark_dirty()))
    layout_group.add(rev_sw)
    page.add(layout_group)

    # Collapsible Optional Applets (keep off for lowest RAM)
    applet_defs = [
        ("show_fcitx_tray", "Fcitx5 Input Method", "Shows keyboard / Vietnamese Telex icon in tray"),
        ("show_network_applet", "NetworkManager Applet (nm-applet)", "Optional legacy network tray icon"),
        ("show_bluetooth_applet", "Blueman Applet", "Optional Bluetooth tray icon"),
        ("show_udiskie", "USB Automount (udiskie)", "Auto-mounts removable drives with eject menu"),
    ]

    def _active_applets_summary() -> str:
        cnt = sum(1 for k, _, _ in applet_defs if tray.get(k, False))
        return f"{cnt} active • Keep unused applets off for lowest RAM"

    applets_group = Adw.PreferencesGroup()
    app_exp = Adw.ExpanderRow(title="Optional Tray Applets", subtitle=_active_applets_summary())
    add_row_icon(app_exp, "application-x-addon-symbolic")

    for key, title, sub in applet_defs:
        sw = Adw.SwitchRow(title=title, subtitle=sub, active=bool(tray.get(key, False)))
        sw.connect(
            "notify::active",
            lambda r, _p, k=key: (tray.__setitem__(k, r.get_active()), app_exp.set_subtitle(_active_applets_summary()), mark_dirty()),
        )
        app_exp.add_row(sw)

    applets_group.add(app_exp)
    page.add(applets_group)
    return page
