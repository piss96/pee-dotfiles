"""Notifications settings page: 7 positions, duration, DND/Sleep Mode, per-alert toggles, and GitHub updater."""

from __future__ import annotations

import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ...settings import NOTIFICATION_POSITIONS


def build_notifications_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Notifications", icon_name="preferences-system-notifications-symbolic")
    notif = settings["notifications"]
    alerts = notif["alerts"]
    updates = notif["updates"]

    # ── 1. Position, Duration & Do Not Disturb / Sleep Mode ───────────────────
    pos_group = Adw.PreferencesGroup(title="Popup Placement & Timing")

    pos_ids = [p[0] for p in NOTIFICATION_POSITIONS]
    pos_labels = [p[1] for p in NOTIFICATION_POSITIONS]
    pos_row = Adw.ComboRow(title="Notification Position", model=Gtk.StringList.new(pos_labels))
    cur_pos = str(notif.get("position", "top-right"))
    pos_row.set_selected(pos_ids.index(cur_pos) if cur_pos in pos_ids else 2)
    pos_row.connect("notify::selected", lambda r, *_: (notif.__setitem__("position", pos_ids[r.get_selected()]), mark_dirty()))
    pos_group.add(pos_row)

    dur_adj = Gtk.Adjustment(value=int(notif.get("timeout_seconds", 5)), lower=1, upper=30, step_increment=1)
    dur_row = Adw.SpinRow(title="Display Duration (seconds)", adjustment=dur_adj)
    dur_row.connect("notify::value", lambda r, *_: (notif.__setitem__("timeout_seconds", int(r.get_value())), mark_dirty()))
    pos_group.add(dur_row)

    test_row = Adw.ActionRow(title="Preview Notification", subtitle="Send a test popup using your current settings")
    test_btn = Gtk.Button(label="Send Test")
    test_btn.set_valign(Gtk.Align.CENTER)
    test_btn.connect(
        "clicked",
        lambda *_: subprocess.Popen(
            ["notify-send", "-a", "pee-dotfiles", "Preview Notification", "This is how pee-dotfiles notifications look."]
        ),
    )
    test_row.add_suffix(test_btn)
    pos_group.add(test_row)
    page.add(pos_group)

    # Do Not Disturb / Sleep Mode
    dnd_group = Adw.PreferencesGroup(title="Do Not Disturb & Sleep Mode")
    dnd_ids = ["off", "dnd", "sleep", "disabled"]
    dnd_labels = [
        "Off (Allow All Notifications)",
        "Do Not Disturb (Silence Popups)",
        "Sleep Mode (Quiet During Scheduled Hours)",
        "Disable DND / Sleep Mode Features",
    ]
    dnd_row = Adw.ComboRow(title="Quiet Mode", model=Gtk.StringList.new(dnd_labels))
    cur_dnd = str(notif.get("dnd_mode", "off"))
    dnd_row.set_selected(dnd_ids.index(cur_dnd) if cur_dnd in dnd_ids else 0)
    dnd_row.connect("notify::selected", lambda r, *_: (notif.__setitem__("dnd_mode", dnd_ids[r.get_selected()]), mark_dirty()))
    dnd_group.add(dnd_row)

    sleep_s = Adw.EntryRow(title="Sleep Mode Start (HH:MM)", text=str(notif.get("sleep_start", "23:00")))
    sleep_s.connect("changed", lambda r: (notif.__setitem__("sleep_start", r.get_text().strip()), mark_dirty()))
    dnd_group.add(sleep_s)

    sleep_e = Adw.EntryRow(title="Sleep Mode End (HH:MM)", text=str(notif.get("sleep_end", "07:00")))
    sleep_e.connect("changed", lambda r: (notif.__setitem__("sleep_end", r.get_text().strip()), mark_dirty()))
    dnd_group.add(sleep_e)
    page.add(dnd_group)

    # ── 2. System Alert Toggles & GitHub Auto-Update Popup ────────────────────
    alerts_group = Adw.PreferencesGroup(
        title="System Alerts & GitHub Updates",
        description="Toggle specific system notifications on or off individually.",
    )

    alert_items = [
        ("dotfiles_updates", "GitHub Dotfiles Update Popups", "Shows an 'Update' / 'Later' popup whenever piss96/pee-dotfiles updates"),
        ("battery", "Battery & Power Alerts", "Low battery warnings and power profile switch popups"),
        ("capture", "Screenshots & Screen Recording", "Confirmation popups when capturing or recording"),
        ("devices", "USB & Bluetooth Device Alerts", "Device connect/disconnect notifications"),
        ("windows_apps", "Windows (.exe) Runner Alerts", "Setup progress and app-ready alerts"),
        ("system", "General System Alerts", "Miscellaneous desktop notifications"),
    ]
    for key, title, sub in alert_items:
        sw = Adw.SwitchRow(title=title, subtitle=sub, active=bool(alerts.get(key, True)))
        sw.connect("notify::active", lambda r, _p, k=key: (alerts.__setitem__(k, r.get_active()), mark_dirty()))
        alerts_group.add(sw)

    upd_sw = Adw.SwitchRow(
        title="Automatic Background Update Checks",
        active=bool(updates.get("auto_check", True)),
    )
    upd_sw.connect("notify::active", lambda r, *_: (updates.__setitem__("auto_check", r.get_active()), mark_dirty()))
    alerts_group.add(upd_sw)

    int_adj = Gtk.Adjustment(value=int(updates.get("check_interval_minutes", 60)), lower=15, upper=1440, step_increment=15)
    int_row = Adw.SpinRow(title="Check Interval (minutes)", adjustment=int_adj)
    int_row.connect("notify::value", lambda r, *_: (updates.__setitem__("check_interval_minutes", int(r.get_value())), mark_dirty()))
    alerts_group.add(int_row)

    check_row = Adw.ActionRow(title="Check GitHub Now", subtitle="Checks piss96/pee-dotfiles for new commits immediately")
    check_btn = Gtk.Button(label="Check Now")
    check_btn.add_css_class("suggested-action")
    check_btn.set_valign(Gtk.Align.CENTER)
    check_btn.connect(
        "clicked",
        lambda *_: (subprocess.Popen(["pee-updater", "check", "--force"]), notify_toast("Checking GitHub for updates...")),
    )
    check_row.add_suffix(check_btn)
    alerts_group.add(check_row)
    page.add(alerts_group)

    # ── 3. Per-App Muted List ─────────────────────────────────────────────────
    muted_group = Adw.PreferencesGroup(
        title="Muted Applications",
        description="Applications listed here will never trigger notification popups.",
    )
    muted_entry = Adw.EntryRow(
        title="Muted App Names (comma-separated, e.g. discord, steam)",
        text=", ".join(notif.get("muted_apps", [])),
    )
    muted_entry.connect(
        "changed",
        lambda r: (
            notif.__setitem__("muted_apps", [a.strip() for a in r.get_text().split(",") if a.strip()]),
            mark_dirty(),
        ),
    )
    muted_group.add(muted_entry)
    page.add(muted_group)

    return page
