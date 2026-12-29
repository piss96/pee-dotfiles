"""Reusable, calm GTK4 + Libadwaita UI primitives for pee-dotfiles Settings."""

from __future__ import annotations

from typing import Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # type: ignore


def esc(text: str) -> str:
    """Escape plain text for Libadwaita PreferencesGroup / PreferencesRow Pango markup."""
    return GLib.markup_escape_text(str(text))


def make_icon_badge(icon_name: str, accent: bool = False, size: int = 15) -> Gtk.Widget:
    """Create a fixed 28x28 rounded icon container that never expands horizontally inside rows."""
    box = Gtk.CenterBox()
    box.set_size_request(28, 28)
    box.set_hexpand(False)
    box.set_vexpand(False)
    box.set_halign(Gtk.Align.START)
    box.set_valign(Gtk.Align.CENTER)
    box.add_css_class("pee-icon-badge-accent" if accent else "pee-icon-badge")
    ico = Gtk.Image.new_from_icon_name(icon_name)
    ico.set_pixel_size(size)
    ico.set_halign(Gtk.Align.CENTER)
    ico.set_valign(Gtk.Align.CENTER)
    box.set_center_widget(ico)
    return box


def add_row_icon(row: Adw.PreferencesRow, icon_name: str, accent: bool = False) -> None:
    """Attach a crisp icon badge to any Adw.ActionRow / SwitchRow / ComboRow / SpinRow / ExpanderRow."""
    if hasattr(row, "add_prefix"):
        row.add_prefix(make_icon_badge(icon_name, accent=accent))


def make_segmented_control(
    options: list[tuple[str, str]],
    current: str,
    on_change: Callable[[str], None],
    compact: bool = False,
) -> Gtk.Box:
    """Build a Serpantinum-style linked pill segmented toggle strip (1-click choice)."""
    group_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
    group_box.add_css_class("pee-seg-group")
    group_box.set_valign(Gtk.Align.CENTER)

    first_btn: Gtk.ToggleButton | None = None
    active_key = current if any(k == current for k, _ in options) else (options[0][0] if options else "")
    initializing = [True]

    for key, label in options:
        btn = Gtk.ToggleButton(label=label)
        btn.add_css_class("flat")
        btn.add_css_class("pee-seg-btn-compact" if compact else "pee-seg-btn")
        if first_btn is None:
            first_btn = btn
        else:
            btn.set_group(first_btn)
        if key == active_key:
            btn.set_active(True)

        def _on_toggled(tb: Gtk.ToggleButton, val: str = key) -> None:
            if initializing[0]:
                return
            if tb.get_active():
                on_change(val)

        btn.connect("toggled", _on_toggled)
        group_box.append(btn)

    initializing[0] = False
    return group_box


def make_page_tabs(
    tabs: list[tuple[str, str, str, Gtk.Widget]],
    initial_tab: str | None = None,
) -> Gtk.Box:
    """Build a clean centered pill tab switcher anchored above a cross-fading Gtk.Stack."""
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    root.set_vexpand(True)
    root.set_hexpand(True)

    bar_wrap = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    bar_wrap.add_css_class("pee-tab-bar-wrap")
    bar_wrap.set_halign(Gtk.Align.CENTER)

    tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    tab_bar.add_css_class("pee-tab-bar")

    stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
    stack.set_transition_duration(150)
    stack.set_vexpand(True)
    stack.set_hexpand(True)

    first_btn: Gtk.ToggleButton | None = None
    start_id = initial_tab if any(t[0] == initial_tab for t in tabs) else (tabs[0][0] if tabs else "")

    for tab_id, label, icon_name, child_widget in tabs:
        stack.add_named(child_widget, tab_id)

        btn = Gtk.ToggleButton()
        btn.add_css_class("flat")
        btn.add_css_class("pee-tab-btn")
        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if icon_name:
            ico = Gtk.Image.new_from_icon_name(icon_name)
            ico.set_pixel_size(14)
            inner.append(ico)
        lbl = Gtk.Label(label=label)
        inner.append(lbl)
        btn.set_child(inner)

        if first_btn is None:
            first_btn = btn
        else:
            btn.set_group(first_btn)
        if tab_id == start_id:
            btn.set_active(True)

        btn.connect("toggled", lambda tb, tid=tab_id: stack.set_visible_child_name(tid) if tb.get_active() else None)
        tab_bar.append(btn)

    bar_wrap.append(tab_bar)
    root.append(bar_wrap)
    root.append(stack)
    if start_id:
        stack.set_visible_child_name(start_id)
    return root


def make_slider_row(
    title: str,
    subtitle: str,
    low: float,
    high: float,
    step: float,
    value: float,
    on_change: Callable[[float], None],
    fmt: Callable[[float], str] | None = None,
    icon_name: str = "",
) -> Adw.ActionRow:
    """Create a clean ActionRow with a smooth horizontal slider and crisp live value pill."""
    row = Adw.ActionRow(title=esc(title))
    if subtitle:
        row.set_subtitle(esc(subtitle))
    if icon_name:
        add_row_icon(row, icon_name)

    ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    ctrl.set_valign(Gtk.Align.CENTER)

    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
    scale.set_size_request(136, -1)
    scale.set_draw_value(False)
    scale.set_valign(Gtk.Align.CENTER)
    scale.set_value(value)

    formatter = fmt or (lambda v: f"{v:.2f}")
    val_lbl = Gtk.Label(label=formatter(value))
    val_lbl.add_css_class("pee-value-pill")
    val_lbl.set_valign(Gtk.Align.CENTER)

    def _on_val(s: Gtk.Scale) -> None:
        v = s.get_value()
        val_lbl.set_label(formatter(v))
        on_change(v)

    scale.connect("value-changed", _on_val)
    ctrl.append(scale)
    ctrl.append(val_lbl)
    row.add_suffix(ctrl)
    return row


def make_position_grid(
    positions: list[tuple[str, str, int, int]],
    current: str,
    on_change: Callable[[str], None],
    caption: str = "",
) -> Gtk.Box:
    """Build an interactive mini-monitor visual placement picker (e.g. Launcher 5-way / Notifications 7-way)."""
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.add_css_class("pee-pos-canvas")

    grid = Gtk.Grid()
    grid.set_row_spacing(6)
    grid.set_column_spacing(6)
    grid.set_row_homogeneous(True)
    grid.set_column_homogeneous(True)
    grid.set_hexpand(True)

    first_btn: Gtk.ToggleButton | None = None
    active_key = current if any(p[0] == current for p in positions) else (positions[0][0] if positions else "")
    initializing = [True]

    # Pre-fill empty 3x3 cells softly so layout stays centered like a real display
    occupied = {(col, row) for _, _, col, row in positions}
    for r in range(3):
        for c in range(3):
            if (c, r) not in occupied:
                spacer = Gtk.Box()
                spacer.set_size_request(64, 30)
                grid.attach(spacer, c, r, 1, 1)

    for pos_id, short_label, col, row in positions:
        btn = Gtk.ToggleButton(label=short_label)
        btn.add_css_class("flat")
        btn.add_css_class("pee-pos-tile")
        btn.set_hexpand(True)
        if first_btn is None:
            first_btn = btn
        else:
            btn.set_group(first_btn)
        if pos_id == active_key:
            btn.set_active(True)

        def _on_pick(tb: Gtk.ToggleButton, pid: str = pos_id) -> None:
            if initializing[0]:
                return
            if tb.get_active():
                on_change(pid)

        btn.connect("toggled", _on_pick)
        grid.attach(btn, col, row, 1, 1)

    initializing[0] = False
    outer.append(grid)

    if caption:
        cap = Gtk.Label(label=caption, xalign=0.5)
        cap.add_css_class("dim-label")
        outer.append(cap)

    return outer


def make_empty_state(icon_name: str, title: str, subtitle: str) -> Gtk.Box:
    """Create a calm, minimal placeholder card when a module is disabled or empty."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    box.add_css_class("pee-empty-card")
    box.set_halign(Gtk.Align.FILL)
    box.set_valign(Gtk.Align.CENTER)

    ico_badge = make_icon_badge(icon_name, accent=False, size=24)
    ico_badge.set_size_request(48, 48)
    box.append(ico_badge)

    t_lbl = Gtk.Label(label=title, xalign=0.5)
    t_lbl.add_css_class("heading")
    box.append(t_lbl)

    s_lbl = Gtk.Label(label=subtitle, xalign=0.5)
    s_lbl.add_css_class("dim-label")
    s_lbl.set_wrap(True)
    s_lbl.set_justify(Gtk.Justification.CENTER)
    box.append(s_lbl)
    return box
