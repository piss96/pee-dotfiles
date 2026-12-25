"""Launcher settings page (Super + D): Applications, History, and Clipboard tabs."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore


from ...settings import LAUNCHER_POSITIONS


def build_launcher_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Launcher", icon_name="system-search-symbolic")
    ln = settings["launcher"]

    tabs_group = Adw.PreferencesGroup(
        title="Launcher Modes (Super + D)",
        description="Unified 3-tab launcher containing Applications, File History (opened/modified/new), and Clipboard History.",
    )

    tab_ids = ["applications", "history", "clipboard"]
    tab_labels = ["Applications", "History (Files)", "Clipboard"]
    def_row = Adw.ComboRow(title="Default Opening Tab", model=Gtk.StringList.new(tab_labels))
    cur = str(ln.get("default_tab", "applications"))
    def_row.set_selected(tab_ids.index(cur) if cur in tab_ids else 0)
    def_row.connect("notify::selected", lambda r, *_: (ln.__setitem__("default_tab", tab_ids[r.get_selected()]), mark_dirty()))
    tabs_group.add(def_row)

    for key, title in (
        ("show_applications", "Show Applications Tab"),
        ("show_history", "Show History Tab (Opened / Modified / New Files)"),
        ("show_clipboard", "Show Clipboard Tab (cliphist)"),
    ):
        sw = Adw.SwitchRow(title=title, active=bool(ln.get(key, True)))
        sw.connect("notify::active", lambda r, _p, k=key: (ln.__setitem__(k, r.get_active()), mark_dirty()))
        tabs_group.add(sw)
    page.add(tabs_group)

    hist_group = Adw.PreferencesGroup(title="History & Clipboard Limits")

    max_h = Gtk.Adjustment(value=int(ln.get("max_history_items", 40)), lower=10, upper=200, step_increment=5)
    max_h_row = Adw.SpinRow(title="Max File History Items", adjustment=max_h)
    max_h_row.connect("notify::value", lambda r, *_: (ln.__setitem__("max_history_items", int(r.get_value())), mark_dirty()))
    hist_group.add(max_h_row)

    dirs_row = Adw.EntryRow(
        title="Tracked Folders (comma-separated)",
        text=", ".join(ln.get("history_dirs", [])),
    )
    dirs_row.connect(
        "changed",
        lambda r: (
            ln.__setitem__("history_dirs", [p.strip() for p in r.get_text().split(",") if p.strip()]),
            mark_dirty(),
        ),
    )
    hist_group.add(dirs_row)

    max_c = Gtk.Adjustment(value=int(ln.get("max_clipboard_items", 60)), lower=10, upper=300, step_increment=10)
    max_c_row = Adw.SpinRow(title="Max Clipboard Entries", adjustment=max_c)
    max_c_row.connect("notify::value", lambda r, *_: (ln.__setitem__("max_clipboard_items", int(r.get_value())), mark_dirty()))
    hist_group.add(max_c_row)

    clear_row = Adw.ActionRow(title="Clipboard History Data", subtitle="Wipe stored text and image entries from cliphist")
    clear_btn = Gtk.Button(label="Clear Clipboard")
    clear_btn.add_css_class("destructive-action")
    clear_btn.set_valign(Gtk.Align.CENTER)

    def on_clear(_b: Gtk.Button) -> None:
        if shutil.which("cliphist"):
            subprocess.run(["cliphist", "wipe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            notify_toast("Clipboard history cleared")
        else:
            notify_toast("cliphist is not installed")

    clear_btn.connect("clicked", on_clear)
    clear_row.add_suffix(clear_btn)
    hist_group.add(clear_row)
    page.add(hist_group)

    size_group = Adw.PreferencesGroup(title="Launcher Position & Window Size")

    pos_ids = [p[0] for p in LAUNCHER_POSITIONS]
    pos_labels = [p[1] for p in LAUNCHER_POSITIONS]
    pos_row = Adw.ComboRow(
        title="Screen Position",
        subtitle="Anchor the launcher in the center or along any edge",
        model=Gtk.StringList.new(pos_labels),
    )
    cur_pos = str(ln.get("position", "center"))
    pos_row.set_selected(pos_ids.index(cur_pos) if cur_pos in pos_ids else 0)
    pos_row.connect(
        "notify::selected",
        lambda r, *_: (ln.__setitem__("position", pos_ids[r.get_selected()]), mark_dirty()),
    )
    size_group.add(pos_row)

    w_adj = Gtk.Adjustment(value=int(ln.get("width", 520)), lower=380, upper=960, step_increment=20)
    w_row = Adw.SpinRow(title="Width (px)", subtitle="Compact default: 520 px", adjustment=w_adj)
    w_row.connect("notify::value", lambda r, *_: (ln.__setitem__("width", int(r.get_value())), mark_dirty()))
    size_group.add(w_row)

    h_adj = Gtk.Adjustment(value=int(ln.get("height", 380)), lower=280, upper=760, step_increment=20)
    h_row = Adw.SpinRow(title="Height (px)", subtitle="Compact default: 380 px", adjustment=h_adj)
    h_row.connect("notify::value", lambda r, *_: (ln.__setitem__("height", int(r.get_value())), mark_dirty()))
    size_group.add(h_row)

    ln_alpha_row = Adw.ActionRow(title="Launcher Background Opacity", subtitle="Adjust launcher obsidian transparency")
    ln_alpha_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.55, 1.0, 0.05)
    ln_alpha_scale.set_size_request(150, -1)
    ln_alpha_scale.set_digits(2)
    ln_alpha_scale.set_draw_value(True)
    ln_alpha_scale.set_valign(Gtk.Align.CENTER)
    ln_alpha_scale.set_value(float(ln.get("transparency", 0.92)))
    ln_alpha_scale.connect("value-changed", lambda s: (ln.__setitem__("transparency", round(s.get_value(), 2)), mark_dirty()))
    ln_alpha_row.add_suffix(ln_alpha_scale)
    size_group.add(ln_alpha_row)
    page.add(size_group)

    return page
