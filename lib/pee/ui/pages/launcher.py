"""Launcher settings page (Super + D): Visual 5-point screen placement picker, tabs, size & tucked history limits."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ..widgets import add_row_icon, make_position_grid, make_segmented_control, make_slider_row

_LAUNCHER_GRID_CELLS: list[tuple[str, str, int, int]] = [
    ("top-center", "Top", 1, 0),
    ("left-center", "Left", 0, 1),
    ("center", "Center", 1, 1),
    ("right-center", "Right", 2, 1),
    ("bottom-center", "Bottom", 1, 2),
]


def build_launcher_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = window
    page = Adw.PreferencesPage(title="Launcher", icon_name="system-search-symbolic")
    ln = settings["launcher"]

    # ── 1. Visual Position Picker ─────────────────────────────────────────────
    pos_group = Adw.PreferencesGroup(
        title="Screen Position",
        description="Click where Super + D should open on your screen.",
    )
    pos_grid = make_position_grid(
        _LAUNCHER_GRID_CELLS,
        str(ln.get("position", "top-center")),
        lambda pid: (ln.__setitem__("position", pid), mark_dirty()),
    )
    pos_group.add(pos_grid)
    page.add(pos_group)

    # ── 2. Tabs & Window Size ─────────────────────────────────────────────────
    main_group = Adw.PreferencesGroup(title="Tabs &amp; Window")

    def_row = Adw.ActionRow(title="Opening Tab", subtitle="Default tab shown when pressing Super + D")
    add_row_icon(def_row, "system-search-symbolic", accent=True)
    def_seg = make_segmented_control(
        [("applications", "Apps"), ("history", "History"), ("clipboard", "Clipboard")],
        str(ln.get("default_tab", "applications")),
        lambda val: (ln.__setitem__("default_tab", val), mark_dirty()),
        compact=True,
    )
    def_row.add_suffix(def_seg)
    main_group.add(def_row)

    main_group.add(
        make_slider_row(
            "Width",
            "Compact default: 460 px",
            340,
            960,
            20,
            int(ln.get("width", 460)),
            lambda v: (ln.__setitem__("width", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="view-fullscreen-symbolic",
        )
    )

    main_group.add(
        make_slider_row(
            "Height",
            "Compact default: 340 px",
            260,
            760,
            20,
            int(ln.get("height", 340)),
            lambda v: (ln.__setitem__("height", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="zoom-fit-best-symbolic",
        )
    )

    main_group.add(
        make_slider_row(
            "Background Opacity",
            "",
            0.55,
            1.0,
            0.05,
            float(ln.get("transparency", 0.92)),
            lambda v: (ln.__setitem__("transparency", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{int(round(v * 100))}%",
            icon_name="preferences-color-symbolic",
        )
    )
    page.add(main_group)

    # ── 3. Collapsible History, Clipboard & Visible Tabs ──────────────────────
    adv_group = Adw.PreferencesGroup()

    tabs_exp = Adw.ExpanderRow(title="Visible Tabs", subtitle="Choose which tabs appear in the launcher")
    add_row_icon(tabs_exp, "view-paged-symbolic")
    for key, title in (
        ("show_applications", "Applications"),
        ("show_history", "Recent &amp; Modified Files"),
        ("show_clipboard", "Clipboard History"),
    ):
        sw = Adw.SwitchRow(title=title, active=bool(ln.get(key, True)))
        sw.connect("notify::active", lambda r, _p, k=key: (ln.__setitem__(k, r.get_active()), mark_dirty()))
        tabs_exp.add_row(sw)
    adv_group.add(tabs_exp)

    hist_exp = Adw.ExpanderRow(
        title="History &amp; Clipboard Limits",
        subtitle=f"{int(ln.get('max_history_items', 40))} files  •  {int(ln.get('max_clipboard_items', 60))} clipboard entries",
    )
    add_row_icon(hist_exp, "edit-paste-symbolic")

    def _sync_hist_sub() -> None:
        hist_exp.set_subtitle(
            f"{int(ln.get('max_history_items', 40))} files  •  {int(ln.get('max_clipboard_items', 60))} clipboard entries"
        )

    hist_exp.add_row(
        make_slider_row(
            "Max File History",
            "",
            10,
            200,
            10,
            int(ln.get("max_history_items", 40)),
            lambda v: (ln.__setitem__("max_history_items", int(round(v))), _sync_hist_sub(), mark_dirty()),
            fmt=lambda v: f"{int(round(v))}",
        )
    )

    hist_exp.add_row(
        make_slider_row(
            "Max Clipboard Entries",
            "",
            10,
            300,
            10,
            int(ln.get("max_clipboard_items", 60)),
            lambda v: (ln.__setitem__("max_clipboard_items", int(round(v))), _sync_hist_sub(), mark_dirty()),
            fmt=lambda v: f"{int(round(v))}",
        )
    )

    dirs_row = Adw.EntryRow(title="Tracked Folders (comma-separated)", text=", ".join(ln.get("history_dirs", [])))
    dirs_row.connect(
        "changed",
        lambda r: (
            ln.__setitem__("history_dirs", [p.strip() for p in r.get_text().split(",") if p.strip()]),
            mark_dirty(),
        ),
    )
    hist_exp.add_row(dirs_row)

    clear_row = Adw.ActionRow(title="Clear Clipboard History", subtitle="Wipe saved text and image clips from cliphist")
    clear_btn = Gtk.Button(label="Clear")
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
    hist_exp.add_row(clear_row)

    adv_group.add(hist_exp)
    page.add(adv_group)
    return page
