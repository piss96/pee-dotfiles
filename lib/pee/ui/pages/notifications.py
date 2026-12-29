"""Notifications settings page: Visual 7-position placement picker, Quiet Mode pills, Updates & tucked Alerts."""

from __future__ import annotations

import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ..widgets import add_row_icon, make_position_grid, make_segmented_control, make_slider_row

_NOTIF_GRID_CELLS: list[tuple[str, str, int, int]] = [
    ("top-left", "Top Left", 0, 0),
    ("top-center", "Top", 1, 0),
    ("top-right", "Top Right", 2, 0),
    ("center", "Center", 1, 1),
    ("bottom-left", "Bottom Left", 0, 2),
    ("bottom-center", "Bottom", 1, 2),
    ("bottom-right", "Bottom Right", 2, 2),
]


def build_notifications_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = window
    page = Adw.PreferencesPage(title="Notifications", icon_name="preferences-system-notifications-symbolic")
    notif = settings["notifications"]
    alerts = notif["alerts"]
    updates = notif["updates"]

    # ── 1. Visual 7-Point Placement Picker ────────────────────────────────────
    pos_group = Adw.PreferencesGroup(
        title="Popup Placement",
        description="Click where notification banners appear on screen.",
    )
    test_btn = Gtk.Button(label="Send Test")
    test_btn.add_css_class("flat")
    test_btn.connect(
        "clicked",
        lambda *_: subprocess.Popen(
            ["notify-send", "-a", "pee-dotfiles", "Preview Notification", "This is how pee-dotfiles notifications look."]
        ),
    )
    pos_group.set_header_suffix(test_btn)

    pos_grid = make_position_grid(
        _NOTIF_GRID_CELLS,
        str(notif.get("position", "top-center")),
        lambda pid: (notif.__setitem__("position", pid), mark_dirty()),
    )
    pos_group.add(pos_grid)
    page.add(pos_group)

    # ── 2. Timing & Quiet Mode ────────────────────────────────────────────────
    timing_group = Adw.PreferencesGroup(title="Timing &amp; Quiet Mode")

    timing_group.add(
        make_slider_row(
            "Display Duration",
            "How long each banner stays visible",
            1,
            30,
            1,
            int(notif.get("timeout_seconds", 5)),
            lambda v: (notif.__setitem__("timeout_seconds", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} s",
            icon_name="alarm-symbolic",
        )
    )

    cur_dnd = str(notif.get("dnd_mode", "off"))
    dnd_row = Adw.ActionRow(title="Quiet Mode", subtitle="Silence popups manually or during sleep hours")
    add_row_icon(dnd_row, "notifications-disabled-symbolic", accent=True)

    sleep_rev = Gtk.Revealer()
    sleep_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    sleep_rev.set_transition_duration(160)
    sleep_rev.set_reveal_child(cur_dnd == "sleep")

    dnd_seg = make_segmented_control(
        [("off", "Off"), ("dnd", "DND"), ("sleep", "Sleep"), ("disabled", "Disable")],
        cur_dnd,
        lambda val: (
            notif.__setitem__("dnd_mode", val),
            sleep_rev.set_reveal_child(val == "sleep"),
            mark_dirty(),
        ),
        compact=True,
    )
    dnd_row.add_suffix(dnd_seg)
    timing_group.add(dnd_row)

    sleep_box = Gtk.ListBox()
    sleep_box.set_selection_mode(Gtk.SelectionMode.NONE)
    sleep_box.add_css_class("boxed-list")
    sleep_box.set_margin_top(6)

    sleep_s = Adw.EntryRow(title="Sleep Start (24h HH:MM)", text=str(notif.get("sleep_start", "23:00")))
    sleep_s.connect("changed", lambda r: (notif.__setitem__("sleep_start", r.get_text().strip()), mark_dirty()))
    sleep_box.append(sleep_s)

    sleep_e = Adw.EntryRow(title="Sleep End (24h HH:MM)", text=str(notif.get("sleep_end", "07:00")))
    sleep_e.connect("changed", lambda r: (notif.__setitem__("sleep_end", r.get_text().strip()), mark_dirty()))
    sleep_box.append(sleep_e)

    sleep_rev.set_child(sleep_box)
    timing_group.add(sleep_rev)
    page.add(timing_group)

    # ── 3. Dotfiles Updates & Tucked Alert Categories ─────────────────────────
    extra_group = Adw.PreferencesGroup(title="Updates &amp; Alert Filters")

    upd_row = Adw.ActionRow(
        title="GitHub Dotfiles Updates",
        subtitle="Notifies you whenever piss96/pee-dotfiles gets new updates",
    )
    add_row_icon(upd_row, "software-update-available-symbolic")

    check_btn = Gtk.Button(label="Check Now")
    check_btn.set_valign(Gtk.Align.CENTER)
    check_btn.connect(
        "clicked",
        lambda *_: (subprocess.Popen(["pee-updater", "gui"]), notify_toast("Opening pee-dotfiles Updater...")),
    )
    upd_sw = Gtk.Switch(active=bool(updates.get("auto_check", True)))
    upd_sw.set_valign(Gtk.Align.CENTER)
    upd_sw.connect("notify::active", lambda s, *_: (updates.__setitem__("auto_check", s.get_active()), mark_dirty()))
    upd_row.add_suffix(check_btn)
    upd_row.add_suffix(upd_sw)
    extra_group.add(upd_row)

    alert_items = [
        ("dotfiles_updates", "Dotfiles Update Popups", "Show Update / Later prompt on new GitHub commits"),
        ("battery", "Battery &amp; Power Alerts", "Low battery warnings and CPU profile notifications"),
        ("capture", "Screenshots &amp; Recordings", "Confirmation banner after capture"),
        ("devices", "USB &amp; Bluetooth Devices", "Connect / disconnect alerts"),
        ("windows_apps", "Windows (.exe) Runner", "Dependency setup and app-ready alerts"),
        ("system", "General System Alerts", "Miscellaneous desktop notices"),
    ]

    def _alerts_summary() -> str:
        on_cnt = sum(1 for k, _, _ in alert_items if alerts.get(k, True))
        return f"{on_cnt} of {len(alert_items)} alert categories enabled"

    alerts_exp = Adw.ExpanderRow(title="Alert Categories &amp; Update Interval", subtitle=_alerts_summary())
    add_row_icon(alerts_exp, "preferences-system-notifications-symbolic")
    for key, title, sub in alert_items:
        sw = Adw.SwitchRow(title=title, subtitle=sub, active=bool(alerts.get(key, True)))
        sw.connect(
            "notify::active",
            lambda r, _p, k=key: (alerts.__setitem__(k, r.get_active()), alerts_exp.set_subtitle(_alerts_summary()), mark_dirty()),
        )
        alerts_exp.add_row(sw)

    alerts_exp.add_row(
        make_slider_row(
            "Update Check Interval",
            "",
            15,
            240,
            15,
            min(240, int(updates.get("check_interval_minutes", 60))),
            lambda v: (updates.__setitem__("check_interval_minutes", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} min",
        )
    )
    extra_group.add(alerts_exp)

    muted_list = list(notif.get("muted_apps", []))
    muted_exp = Adw.ExpanderRow(
        title="Muted Applications",
        subtitle=f"{len(muted_list)} muted" if muted_list else "No apps muted",
    )
    add_row_icon(muted_exp, "audio-volume-muted-symbolic")
    muted_entry = Adw.EntryRow(title="App names (comma-separated, e.g. discord, steam)", text=", ".join(muted_list))

    def _on_muted_changed(r: Adw.EntryRow) -> None:
        arr = [a.strip() for a in r.get_text().split(",") if a.strip()]
        notif["muted_apps"] = arr
        muted_exp.set_subtitle(f"{len(arr)} muted" if arr else "No apps muted")
        mark_dirty()

    muted_entry.connect("changed", _on_muted_changed)
    muted_exp.add_row(muted_entry)
    extra_group.add(muted_exp)

    page.add(extra_group)
    return page
